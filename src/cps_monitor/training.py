"""Training objective and minibatch optimization for nominal sensor data."""

import math

import torch
from torch import Tensor

from .model import WindowVAE


def _validate_weights(slope_weight: float, beta: float) -> None:
    if not all(math.isfinite(w) and w >= 0 for w in (slope_weight, beta)):
        raise ValueError("Loss weights must be finite and nonnegative")


def window_loss(
    target: Tensor,
    reconstruction: Tensor,
    mean: Tensor,
    log_var: Tensor,
    *,
    slope_weight: float = 0.25,
    beta: float = 0.01,
) -> Tensor:
    """Penalize level and first-difference errors plus KL per latent coordinate."""
    _validate_weights(slope_weight, beta)
    if (
        not target.numel()
        or target.shape != reconstruction.shape
        or target.ndim != 3
        or target.shape[1] < 2
    ):
        raise ValueError("Expected equal (batch, steps >= 2, channels) shapes")
    if (
        not mean.numel()
        or mean.shape != log_var.shape
        or mean.ndim != 2
        or mean.shape[0] != target.shape[0]
    ):
        raise ValueError("Expected matching (batch, latent) posterior parameters")
    error = reconstruction - target
    level = error.square().mean()
    slope = error.diff(dim=1).square().mean()
    kl = 0.5 * (mean.square() + log_var.exp() - 1 - log_var).mean()
    return level + slope_weight * slope + beta * kl


def fit(
    model: WindowVAE,
    nominal: Tensor,
    *,
    epochs: int = 30,
    batch_size: int = 64,
    lr: float = 0.003,
    slope_weight: float = 0.25,
    beta: float = 0.01,
) -> list[float]:
    """Fit in place, clear prior calibration and return a mean loss per epoch."""
    model._validate(nominal)
    if (
        not all(isinstance(n, int) and n > 0 for n in (epochs, batch_size))
        or not math.isfinite(lr)
        or lr <= 0
    ):
        raise ValueError("epochs, batch_size and lr must be positive and finite")
    _validate_weights(slope_weight, beta)
    data = nominal.detach()
    scale, center = torch.std_mean(data, dim=(0, 1), correction=0)
    # Leave constant channels in their native units after centering.
    model.center.copy_(center)
    model.scale.copy_(torch.where(scale > 0, scale, 1.0))
    model.threshold.fill_(float("nan"))
    model.fitted.fill_(False)
    x = (data - model.center) / model.scale
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    history = []
    model.train()
    for _ in range(epochs):
        total = 0.0
        for indices in torch.randperm(len(x), device=x.device).split(batch_size):
            batch = x[indices]
            optimizer.zero_grad(set_to_none=True)
            loss = window_loss(
                batch, *model(batch), slope_weight=slope_weight, beta=beta
            )
            if not torch.isfinite(loss):
                raise FloatingPointError("Training produced a non-finite loss")
            loss.backward()
            optimizer.step()
            total += loss.item() * len(batch)
        history.append(total / len(x))
    model.eval()
    model.fitted.fill_(True)
    return history
