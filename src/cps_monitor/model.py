"""A small variational autoencoder for fixed-length multichannel windows."""

import torch
from torch import Tensor, nn


class WindowVAE(nn.Module):
    """Learn nominal dynamics in windows shaped (batch, steps, channels).

    The network operates in standardized units. score(), calibrate(), predict()
    and sample() use physical units. Fitted statistics persist in state_dict().
    """

    def __init__(self, steps: int, channels: int, *, hidden: int = 64, latent: int = 4):
        super().__init__()
        if steps < 2 or min(channels, hidden, latent) < 1:
            raise ValueError(
                "Require steps >= 2 and positive channels, hidden and latent"
            )
        self.steps = steps
        self.channels = channels
        self.latent = latent
        size = steps * channels
        self.encoder = nn.Sequential(
            nn.Flatten(),
            nn.Linear(size, hidden),
            nn.SiLU(),
            nn.Linear(hidden, 2 * latent),
        )
        self.decoder = nn.Sequential(
            nn.Linear(latent, hidden),
            nn.SiLU(),
            nn.Linear(hidden, size),
            nn.Unflatten(1, (steps, channels)),
        )
        self.register_buffer("center", torch.zeros(channels))
        self.register_buffer("scale", torch.ones(channels))
        self.register_buffer("threshold", torch.tensor(float("nan")))
        self.register_buffer("fitted", torch.tensor(False))

    def _validate(self, x: Tensor) -> None:
        if x.ndim != 3 or x.shape[0] == 0 or x.shape[1:] != (self.steps, self.channels):
            raise ValueError(
                f"Expected nonempty windows of shape (N, {self.steps}, {self.channels})"
            )
        if x.dtype != self.center.dtype or x.device != self.center.device:
            raise ValueError("Input dtype and device must match the model")
        if not torch.isfinite(x).all():
            raise ValueError("Windows must contain only finite readings")

    def _require_fit(self) -> None:
        if not self.fitted:
            raise RuntimeError("Call fit() on nominal training windows first")

    def _encode(self, x: Tensor) -> tuple[Tensor, Tensor]:
        mean, log_var = self.encoder(x).chunk(2, dim=1)
        return mean, log_var.clamp(-12, 12)

    def forward(self, x: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """Return reconstruction, latent mean and log variance for standardized x."""
        mean, log_var = self._encode(x)
        z = mean
        if self.training:
            z = mean + torch.randn_like(mean) * (0.5 * log_var).exp()
        return self.decoder(z), mean, log_var

    @torch.no_grad()
    def sample(self, count: int) -> Tensor:
        """Decode standard normal draws into windows in the original sensor units."""
        self._require_fit()
        if count < 1:
            raise ValueError("count must be positive")
        z = torch.randn(
            count, self.latent, device=self.center.device, dtype=self.center.dtype
        )
        return self.decoder(z) * self.scale + self.center

    @torch.no_grad()
    def score(self, windows: Tensor) -> Tensor:
        """Return one deterministic standardized reconstruction MSE per window."""
        self._require_fit()
        self._validate(windows)
        x = (windows - self.center) / self.scale
        mean, _ = self._encode(x)
        scores = (x - self.decoder(mean)).square().mean(dim=(1, 2))
        if not torch.isfinite(scores).all():
            raise FloatingPointError("Non-finite anomaly scores")
        return scores

    @torch.no_grad()
    def calibrate(self, nominal: Tensor, quantile: float = 0.99) -> float:
        """Set the alarm threshold from independent, healthy calibration windows."""
        if not 0 < quantile < 1:
            raise ValueError("quantile must lie strictly between 0 and 1")
        self.threshold.copy_(torch.quantile(self.score(nominal), quantile))
        return self.threshold.item()

    def predict(self, windows: Tensor) -> Tensor:
        """Flag windows whose scores exceed the calibrated threshold."""
        if not torch.isfinite(self.threshold):
            raise RuntimeError("Call calibrate() after fitting and before prediction")
        return self.score(windows) > self.threshold
