"""Compare the IEEE closed loop with archived nominal and simulation logs."""

import sys
from pathlib import Path

import numpy as np

from cps_baselines import ieee14, ieee14_closed_loop

source = Path(sys.argv[1])
path = source / "IEEE_bus_system" / "nominal_index.mat"
try:
    import h5py
except ImportError as exc:
    raise SystemExit("compare_nominal.py needs h5py to read the v7.3 archive file") from exc

with h5py.File(path, "r") as handle:
    saved = np.array(handle["yc_nominal"]).T
    saved_residual = np.array(handle["r_nominal"]).reshape(-1)

closed = ieee14_closed_loop()["estimate"][:, :5].numpy()
opened = ieee14()[1][:, :5].numpy()
print("saved yc shape", saved.shape)
print("closed-loop max |delta|", np.max(np.abs(closed)))
print("saved max |yc|", np.max(np.abs(saved)))
print("closed-loop vs nominal_index max abs", np.max(np.abs(closed - saved)))
print("open-loop vs nominal_index max abs", np.max(np.abs(opened - saved)))
print("closed-loop residual max", float(ieee14_closed_loop()["residual"].max()))
print("saved residual max", float(np.max(saved_residual)))

# Later result files store 5-by-801 angle logs. Compare only the first second,
# before the archived attack-start time of 2 s. The attack records are not used.
logs = {
    "ramp": ("results/Ramp_attack/time_series_test_data.mat", "#refs#/hb"),
    "pulse": ("results/Pulse_attack/time_series_test_data.mat", "#refs#/U"),
    "sin": ("results/Sin_attack/time_series_test_data.mat", "#refs#/U"),
}
for name, (relative, key) in logs.items():
    log_path = source / "IEEE_bus_system" / relative
    if not log_path.exists():
        print(name, "log missing")
        continue
    with h5py.File(log_path, "r") as handle:
        logged = np.array(handle[key]).T
    window = slice(0, 101)
    print(
        name,
        "log vs python t<=1",
        np.max(np.abs(logged[window] - closed[window])),
        "log vs nominal_index t<=1",
        np.max(np.abs(logged[window] - saved[window])),
    )

print(
    "nominal_index.mat matches the later logs at the first two samples and then diverges. "
    "The Python closed loop is not rescaled to follow nominal_index.mat."
)
