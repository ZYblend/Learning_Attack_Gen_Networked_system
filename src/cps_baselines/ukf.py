"""Additive unscented Kalman filter matching the archived Simulink block settings."""

import torch
from torch import Tensor


class UnscentedKalmanFilter:
    """Discrete UKF with alpha=1e-3, beta=2, kappa=0 and additive noise."""

    def __init__(
        self,
        initial_state: Tensor,
        process_noise: Tensor,
        measurement_noise: Tensor,
        *,
        alpha: float = 1e-3,
        beta: float = 2.0,
        kappa: float = 0.0,
    ):
        self.x = initial_state.clone()
        n = self.x.numel()
        self.p = torch.eye(n, dtype=self.x.dtype)
        self.q = process_noise
        self.r = measurement_noise
        self.n = n
        self.lam = alpha**2 * (n + kappa) - n
        scale = n + self.lam
        self.wm = torch.full((2 * n + 1,), 0.5 / scale, dtype=self.x.dtype)
        self.wc = self.wm.clone()
        self.wm[0] = self.lam / scale
        self.wc[0] = self.lam / scale + (1 - alpha**2 + beta)
        self.scale = scale

    def _sigma(self, state: Tensor, cov: Tensor) -> Tensor:
        jitter = 0.0
        eye = torch.eye(self.n, dtype=state.dtype)
        for _ in range(8):
            try:
                root = torch.linalg.cholesky(self.scale * cov + jitter * eye)
                break
            except RuntimeError:
                jitter = 1e-12 if jitter == 0.0 else jitter * 10
        else:
            root = torch.linalg.cholesky(self.scale * cov + 1e-6 * eye)
        points = [state]
        for i in range(self.n):
            points.append(state + root[:, i])
            points.append(state - root[:, i])
        return torch.stack(points)

    def predict(self, transition, control: Tensor) -> None:
        sigma = self._sigma(self.x, self.p)
        propagated = torch.stack([transition(point, control) for point in sigma])
        self.x = (self.wm[:, None] * propagated).sum(0)
        delta = propagated - self.x
        self.p = (self.wc[:, None, None] * delta[:, :, None] * delta[:, None, :]).sum(0)
        self.p = self.p + self.q

    def correct(self, measurement: Tensor, observe) -> None:
        sigma = self._sigma(self.x, self.p)
        observed = torch.stack([observe(point) for point in sigma])
        mean = (self.wm[:, None] * observed).sum(0)
        dx = sigma - self.x
        dy = observed - mean
        pyy = (self.wc[:, None, None] * dy[:, :, None] * dy[:, None, :]).sum(0) + self.r
        pxy = (self.wc[:, None, None] * dx[:, :, None] * dy[:, None, :]).sum(0)
        gain = torch.linalg.solve(pyy.T, pxy.T).T
        self.x = self.x + gain @ (measurement - mean)
        self.p = self.p - gain @ pyy @ gain.T
        self.p = 0.5 * (self.p + self.p.T)
