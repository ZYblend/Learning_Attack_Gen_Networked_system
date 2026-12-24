"""Recompute the fixed baselines from the archived MATLAB tables with SciPy."""

import re
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.io import loadmat
from scipy.linalg import block_diag, expm

from cps_baselines import ieee14, pipeline

source = Path(sys.argv[1])


def matrix(file, name):
    rows = re.search(
        r"^" + name + r"\s*=\s*\[([^\]]+)\]", file, flags=re.MULTILINE
    ).group(1)
    return np.array(
        [
            [float(v) for v in line.split()]
            for line in rows.strip().rstrip(";").split(";")
        ]
    )


for name in ("linear", "tree", "cyclic"):
    folder = source / "Gas_pipline_system" / "pipeline_system" / (name + "_topology")
    for version, pat in [
        ("setup", "run_pipeline_system*.m"),
        ("transition", "myStateTransition*.m"),
    ]:
        text = next(folder.glob(pat)).read_text()
        text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("%"))
        d = float(re.search(r"^D = (.*?);", text, re.MULTILINE).group(1))
        adj = matrix(re.sub(r"\bD\b", str(d), text), "D_edge")
        length = matrix(re.sub(r"\bL\b", "10", text), "L_edge")
        with np.errstate(invalid="ignore"):
            v = np.pi / 8 * np.nansum(adj**2 * length, axis=1)
        invk = np.pi**2 / (64 * 330**2) * 0.0025 * adj**5 / length
        forces = np.hstack(
            [-matrix(text.replace("-[", "["), key) for key in ("B", "B_h", "B_dem")]
        )
        w = matrix(
            next(folder.glob("run_pipeline_system*.m")).read_text(), "w_eq"
        ).flatten()
        p = loadmat(folder / f"P_eq_{name}.mat")["P_eq"].flatten()
        track = [p]
        for _ in range(100):
            q = np.sqrt(invk * np.abs(p[None, :] ** 2 - p[:, None] ** 2)) * np.sign(
                p[None, :] - p[:, None]
            )
            p = p + 1e-3 * (330**2 * q.sum(axis=1) / v + forces @ w)
            track.append(p)
        actual = pipeline(name, source=version)[1].numpy()
        np.testing.assert_allclose(actual, track, atol=1e-11, rtol=0)
        print(name, version, np.max(np.abs(actual - track)))

s = (source / "IEEE_bus_system/bus_system/bus14_PSCAD.m").read_text()
bus = matrix(s, "bus_data")
order = np.argsort(-bus[:, 1], kind="stable")
adj = np.zeros((14, 14))
for f, t, r, x, *_ in matrix(s, "branch_data"):
    i, j = int(f) - 1, int(t) - 1
    adj[i, j] = x
    adj[j, i] = x
adj = adj[order][:, order]
lap = np.diag(adj.sum(axis=0)) - adj
gg = np.diag(1 / matrix(s, "X_d").flatten())
gl = np.hstack((gg, np.zeros((5, 9))))
ll = -block_diag(gg, np.zeros((9, 9))) - lap
m = np.diag(2 * matrix(s, "H").flatten() / (2 * np.pi * 60))
dg = np.diag(matrix(s, "D").flatten())
a = np.block(
    [
        [np.zeros((5, 5)), np.eye(5)],
        [
            -np.linalg.solve(m, gg - gl @ np.linalg.solve(ll, gl.T)),
            -np.linalg.solve(m, dg),
        ],
    ]
)
b = np.vstack(
    (
        np.zeros((5, 19)),
        np.hstack((np.linalg.inv(m), -np.linalg.solve(m, gl @ np.linalg.inv(ll)))),
    )
)
ad = expm(a * 0.01)
bd = 0.005 * (ad + np.eye(10)) @ b
state = np.zeros((801, 10))
# These byte offsets are specific to the archived R2022b Signal Builder data.
with ZipFile(source / "IEEE_bus_system/bus_system/bus_system.slx") as model:
    raw = model.read("simulink/bdmxdata/SigBuilderData_783_2.mxarray")


def signal_vector(offset):
    if struct.unpack_from("<II", raw, offset) != (9, 72):
        raise ValueError(
            "Unexpected Signal Builder layout. Use the archived R2022b case."
        )
    return struct.unpack_from("<9d", raw, offset + 8)


y = np.interp(np.arange(800) * 0.01, signal_vector(3568), signal_vector(3696)) - 1
for i, value in enumerate(y):
    state[i + 1] = (
        ad @ state[i] + bd @ np.r_[np.zeros(10), value * np.linspace(0.1, 0.9, 14)[5:]]
    )
actual = ieee14()[1].numpy()
np.testing.assert_allclose(actual, state, atol=1e-11, rtol=0)
print("ieee14", np.max(np.abs(actual - state)))
