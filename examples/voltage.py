"""Detect a brief under-voltage event in synthetic three-phase readings."""

import torch

from cps_monitor import WindowVAE, fit


def cycles(n: int) -> torch.Tensor:
    """Sample one cycle of three sinusoids separated by 120 degrees, in volts."""
    time = torch.arange(48) / 48
    phases = torch.arange(3) / 3
    offset = torch.rand(n, 1, 1)
    angle = 2 * torch.pi * (time[:, None] + phases + offset)
    peak = 170 + 3 * torch.randn(n, 1, 1)
    return peak * angle.sin() + 0.8 * torch.randn(n, 48, 3)


def main() -> None:
    torch.set_num_threads(1)
    torch.manual_seed(19)
    train, calibration, healthy, sag = (cycles(n) for n in (1024, 512, 256, 256))
    sag[:, 12:36, 0] *= 0.7

    model = WindowVAE(steps=48, channels=3, hidden=96, latent=2)
    history = fit(model, train, epochs=40, slope_weight=0.5, beta=0.005)
    threshold = model.calibrate(calibration, quantile=0.99)
    print(f"Loss {history[0]:.4f} -> {history[-1]:.4f}, threshold {threshold:.4f}")
    print(f"Healthy alarms: {model.predict(healthy).sum().item()}/{len(healthy)}")
    print(f"Sag detected: {model.predict(sag).sum().item()}/{len(sag)}")
    print(f"Median healthy score: {model.score(healthy).median().item():.5f}")
    print(f"Median sag score: {model.score(sag).median().item():.5f}")


if __name__ == "__main__":
    main()
