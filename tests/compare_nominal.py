"""Compare the IEEE closed loop with the archived nominal_index.mat trajectory."""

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
print("closed-loop vs saved max abs", np.max(np.abs(closed - saved)))
print("open-loop vs saved max abs", np.max(np.abs(opened - saved)))
print("closed-loop residual max", float(ieee14_closed_loop()["residual"].max()))
print("saved residual max", float(np.max(saved_residual)))
print(
    "The archived nominal index is a historical Simulink log. "
    "A direct closed-loop match is not claimed when the difference is large."
)
