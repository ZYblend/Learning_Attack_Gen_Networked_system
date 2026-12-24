"""Detect a drifting pressure sensor in a synthetic pair of gauges."""

import torch

from cps_monitor import WindowVAE, fit


def gauges(n: int) -> torch.Tensor:
    """Generate independent windows in kPa with a shared load and a pressure drop."""
    t = torch.linspace(0, 1, 32)
    phase = 2 * torch.pi * torch.rand(n, 1)
    upstream = 300 + 4 * torch.randn(n, 1) + 6 * torch.sin(2 * torch.pi * t + phase)
    downstream = upstream - 12 + 0.5 * torch.randn(n, 1)
    return torch.stack((upstream, downstream), dim=-1) + 0.2 * torch.randn(n, 32, 2)


def main() -> None:
    torch.set_num_threads(1)
    torch.manual_seed(7)
    train, calibration, healthy, drifting = (gauges(n) for n in (1024, 512, 256, 256))
    drifting[:, :, 1] += torch.linspace(0, 8, 32)

    model = WindowVAE(steps=32, channels=2)
    history = fit(model, train)
    threshold = model.calibrate(calibration, quantile=0.99)
    print(f"Loss {history[0]:.4f} -> {history[-1]:.4f}, threshold {threshold:.4f}")
    print(f"Healthy alarms: {model.predict(healthy).sum().item()}/{len(healthy)}")
    print(f"Drift detected: {model.predict(drifting).sum().item()}/{len(drifting)}")
    samples = model.sample(64)
    drop = (samples[:, :, 0] - samples[:, :, 1]).mean().item()
    print(f"Generated mean pressure drop: {drop:.2f} kPa")


if __name__ == "__main__":
    main()
