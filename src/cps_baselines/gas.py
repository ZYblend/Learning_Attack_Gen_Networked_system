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


def _dense_geometry(case: str, source: str):
    ends, wells, k_inv, volume = _geometry(case, source)
    n = volume.numel()
    dense_k = torch.zeros((n, n), dtype=_DTYPE)
    dense_k[ends[0], ends[1]] = k_inv
    dense_k[ends[1], ends[0]] = k_inv
    b = torch.zeros((n, 1), dtype=_DTYPE)
    b[0] = -1
    b_h = torch.zeros((n, 2), dtype=_DTYPE)
    b_h[wells[0] - 1, 0] = -1
    b_h[wells[1] - 1, 1] = -1
    b_dem = torch.zeros((n, 1), dtype=_DTYPE)
    b_dem[-1] = -1
    return ends, wells, dense_k, volume, b, b_h, b_dem


def reference_flows(case: str, source: str = "setup") -> tuple[Tensor, Tensor]:
    """Return equilibrium pressure and the four reference flows [w, wells, demand]."""
    if case == "four_node":
        _, _, k_inv, volume = _geometry(case, source)
        return _four_node_reference(k_inv, volume)
    pressure = torch.tensor(PRESSURE[case], dtype=_DTYPE)
    flows = torch.tensor([-1.0, -5.0, -5.0, 20.0], dtype=_DTYPE)
    return pressure, flows


def plant_flows(case: str, source: str = "setup") -> Tensor:
    """Constant well and demand flows used by the archived Simulink plants."""
    if case == "four_node":
        _, flows = reference_flows(case, source)
        return torch.tensor([-5.0, -5.0, flows[3]], dtype=_DTYPE)
    return torch.tensor([-5.0, -5.0, 20.0], dtype=_DTYPE)


def pressure_derivative(
    pressure: Tensor,
    control: Tensor,
    exogenous: Tensor,
    case: str,
    source: str = "setup",
) -> Tensor:
    ends, _, k_inv, volume = _geometry(case, source)
    i, j = ends
    squared = pressure.square()
    flow = (k_inv * (squared[j] - squared[i]).abs()).sqrt() * (pressure[j] - pressure[i]).sign()
    net = torch.zeros_like(pressure)
    net.index_add_(0, i, flow)
    net.index_add_(0, j, -flow)
    _, wells, _, _, b, b_h, b_dem = _dense_geometry(case, source)
    return (
        _C2 * net / volume
        + (b_h @ exogenous[:2])
        + (b_dem[:, 0] * exogenous[2])
        + b[:, 0] * control
    )


def linearize(pressure: Tensor, case: str, source: str = "setup") -> Tensor:
    """Jacobian of the continuous pressure dynamics at one operating point."""
    _, _, dense_k, volume, *_ = _dense_geometry(case, source)
    n = pressure.numel()
    jacobian = torch.zeros((n, n), dtype=_DTYPE)
    for i in range(n):
        diagonal = pressure.new_zeros(())
        for j in range(n):
            if i == j or dense_k[i, j] == 0:
                continue
            gap = pressure[j] - pressure[i]
            square_gap = pressure[j].square() - pressure[i].square()
            root = (dense_k[i, j] * square_gap.abs()).sqrt()
            if root == 0:
                continue
            term = (
                _C2
                * root.reciprocal()
                * dense_k[i, j]
                * gap.sign()
                * square_gap.sign()
                * pressure[j]
                / volume[i]
            )
            jacobian[i, j] = term
            diagonal = diagonal - (
                _C2
                * root.reciprocal()
                * dense_k[i, j]
                * gap.sign()
                * square_gap.sign()
                * pressure[i]
                / volume[i]
            )
        jacobian[i, i] = diagonal
    return jacobian


def transition_step(
    state: Tensor, control: Tensor, case: str, source: str, dt: float
) -> Tensor:
    """Euler update used by the archived UKF state-transition functions."""
    n = {"four_node": 4, "linear": 9, "tree": 11, "cyclic": 13}[case]
    pressure = state[:n]
    exogenous = state[n:]
    nxt = pressure + dt * pressure_derivative(
        pressure, control, exogenous, case, source
    )
    return torch.cat([nxt, exogenous])


@torch.no_grad()
def pipeline_closed_loop(
    case: str,
    *,
    source: str = "setup",
    steps: int | None = None,
    observer_bias: bool = True,
) -> dict[str, Tensor]:
    """Noise-free closed loop with the archived MPC, UKF, and measurements.

    The plant uses the selected diameter source. The UKF transition uses the
    state-transition diameter, which differs only for the linear network.
    """
    from .mpc import build_mpc, mpc_step
    from .ukf import UnscentedKalmanFilter

    if case not in _NETWORKS:
        raise ValueError(f"Unknown case. Choose from {tuple(_NETWORKS)}")
    if source not in ("setup", "transition"):
        raise ValueError("source must be 'setup' or 'transition'")

    pressure_eq, flow_eq = reference_flows(case, "setup")
    n = pressure_eq.numel()
    dt = 0.05 if case == "four_node" else 0.001
    mpc_dt = 0.05 if case == "four_node" else 0.2
    if steps is None:
        steps = int(round((5.0 if case == "four_node" else 1.0) / dt))
    if not isinstance(steps, int) or steps < 1:
        raise ValueError("steps must be a positive integer")

    _, _, _, _, b, b_h, b_dem = _dense_geometry(case, source)
    model = build_mpc(linearize(pressure_eq, case, source), b, b_h, b_dem, mpc_dt)
    exogenous = plant_flows(case, source)
    n_meas = n + 3
    noise = 1e-5 * torch.eye(n_meas, dtype=_DTYPE)
    ukf = UnscentedKalmanFilter(
        torch.cat([pressure_eq, flow_eq[1:]]),
        noise,
        noise,
    )
    ukf_source = "transition" if case == "linear" else source

    pressure = pressure_eq.clone()
    command = flow_eq[0].clone()
    held_pressure = pressure_eq.clone()
    held_flows = exogenous.clone()
    mpc_stride = int(round(mpc_dt / dt))

    time = dt * torch.arange(steps + 1, dtype=_DTYPE)
    pressures = torch.empty((steps + 1, n), dtype=_DTYPE)
    controls = torch.empty(steps + 1, dtype=_DTYPE)
    estimates = torch.empty((steps + 1, n_meas), dtype=_DTYPE)
    residuals = torch.empty(steps + 1, dtype=_DTYPE)
    pressures[0] = pressure
    controls[0] = command
    estimates[0] = ukf.x
    residuals[0] = 0

    for k in range(steps):
        t = float(time[k + 1])
        measurement = torch.cat([pressure, exogenous])
        ukf.predict(
            lambda state, control: transition_step(
                state, control, case, ukf_source, dt
            ),
            command.view(1),
        )
        ukf.correct(measurement, lambda state: state)
        estimate = ukf.x.clone()
        if case == "four_node" and observer_bias and 100 <= t <= 120:
            estimate[:n] = estimate[:n] + 0.1
        if k % mpc_stride == 0:
            held_pressure = estimate[:n]
            held_flows = estimate[n:]
            _, command = mpc_step(
                held_pressure, held_flows, pressure_eq, flow_eq, model
            )
        derivative = pressure_derivative(pressure, command, exogenous, case, source)
        pressure = (pressure + dt * derivative).clamp_min(0)
        pressures[k + 1] = pressure
        controls[k + 1] = command
        estimates[k + 1] = estimate
        residuals[k + 1] = (measurement - estimate).norm()

    return {
        "time": time,
        "pressure": pressures,
        "control": controls,
        "estimate": estimates,
        "residual": residuals,
        "pressure_eq": pressure_eq,
        "flow_eq": flow_eq,
    }
