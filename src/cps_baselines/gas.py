"""Pressure dynamics with the constant reference flows from the MATLAB cases."""

import math

import torch
from torch import Tensor

from ._data import PRESSURE

# One-based endpoints and the two well locations in the original D_edge and B_h.
_NETWORKS = {
    "four_node": ([(1, 2), (2, 3), (3, 4)], (2, 3)),
    "linear": (
        [(1, 2), (2, 3), (3, 4), (3, 5), (5, 6), (5, 7), (7, 8), (8, 9)],
        (4, 6),
    ),
    "tree": (
        [
            (1, 2),
            (2, 3),
            (3, 4),
            (3, 5),
            (5, 6),
            (6, 7),
            (7, 8),
            (5, 9),
            (9, 10),
            (9, 11),
            (10, 11),
        ],
        (4, 8),
    ),
    "cyclic": (
        [
            (1, 2),
            (1, 3),
            (2, 4),
            (3, 5),
            (4, 6),
            (4, 7),
            (5, 8),
            (7, 9),
            (8, 10),
            (9, 11),
            (10, 13),
            (11, 12),
            (11, 13),
        ],
        (6, 12),
    ),
}
_C2 = 330.0**2
_DTYPE = torch.float64


def _geometry(case: str, source: str):
    edges, wells = _NETWORKS[case]
    ends = torch.tensor(edges).T - 1
    if case == "four_node":
        diameter = torch.tensor([0.8, 0.5, 1.5], dtype=_DTYPE)
    else:
        # The linear setup and transition files disagree. Keep each verbatim.
        d = 0.8 if (case, source) == ("linear", "transition") else 1.5
        diameter = torch.full((len(edges),), d, dtype=_DTYPE)
    length = 10.0
    k_inv = math.pi**2 / (64 * _C2) * 0.0025 * diameter.pow(5) / length
    half_vol = (math.pi / 8) * diameter.square() * length
    volumes = torch.zeros(int(ends.max()) + 1, dtype=_DTYPE)
    for row in ends:
        volumes.index_add_(0, row, half_vol)
    return ends, wells, k_inv, volumes


def _four_node_reference(k_inv: Tensor, volumes: Tensor) -> tuple[Tensor, Tensor]:
    # run_pipeline_system.m constructs pressure upstream from the outlet.
    inflow = torch.tensor([20.0, 5.0, 5.0], dtype=_DTYPE)
    flow = (inflow * volumes[:3] / _C2).cumsum(0)
    drops = flow.square() / k_inv
    pressure = torch.empty(4, dtype=_DTYPE)
    pressure[-1] = 50.0
    for i in (2, 1, 0):
        pressure[i] = (pressure[i + 1].square() + drops[i]).sqrt()
    demand = _C2 * flow[-1] / volumes[-1]
    return pressure, torch.cat((-inflow, demand.view(1)))


@torch.no_grad()
def pipeline(
    case: str, *, source: str = "setup", steps: int = 100
) -> tuple[Tensor, Tensor]:
    """Return time and node pressure, including the initial reference state.

    Hold the four reference flows constant. Select the diameter source with
    'setup' (run scripts) or 'transition' (state-transition functions).
    """
    if case not in _NETWORKS:
        raise ValueError(f"Unknown case. Choose from {tuple(_NETWORKS)}")
    if source not in ("setup", "transition"):
        raise ValueError("source must be 'setup' or 'transition'")
    if not isinstance(steps, int) or steps < 1:
        raise ValueError("steps must be a positive integer")

    (i, j), wells, k_inv, volume = _geometry(case, source)
    if case == "four_node":
        dt = 0.05
        initial, flows = _four_node_reference(k_inv, volume)
    else:
        dt = 0.001
        initial = torch.tensor(PRESSURE[case], dtype=_DTYPE)
        flows = torch.tensor([-1.0, -5.0, -5.0, 20.0], dtype=_DTYPE)
    forcing = torch.zeros_like(initial)
    forcing[[0, wells[0] - 1, wells[1] - 1, -1]] = -flows
    trajectory = torch.empty((steps + 1, len(initial)), dtype=_DTYPE)
    trajectory[0] = initial
    # Each edge contributes equal and opposite flow at its two endpoints.
    # Avoid the dense n-by-n differences and absent edges with 0 * Inf.
    for k in range(steps):
        p = trajectory[k]
        squared = p.square()
        flow = (k_inv * (squared[j] - squared[i]).abs()).sqrt() * (p[j] - p[i]).sign()
        net = torch.zeros_like(p)
        net.index_add_(0, i, flow)
        net.index_add_(0, j, -flow)
        trajectory[k + 1] = p + dt * (_C2 * net / volume + forcing)
    return dt * torch.arange(steps + 1, dtype=_DTYPE), trajectory
