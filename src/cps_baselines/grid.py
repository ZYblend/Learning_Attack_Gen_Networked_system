"""IEEE 14-bus nominal dynamics from the archived PSCAD case and load schedule."""

import math

import torch
from torch import Tensor

from ._data import BRANCHES, L_OBSV

_DT = 0.01
_DTYPE = torch.float64


def _discretize(a: Tensor, b: Tensor, dt: float) -> tuple[Tensor, Tensor]:
    """Match discretize_linear_model.m, including its trapezoidal input term."""
    ad = torch.matrix_exp(a * dt)
    return ad, 0.5 * dt * (ad + torch.eye(len(a), dtype=a.dtype)) @ b


def _dynamics() -> tuple[Tensor, Tensor]:
    # Stable descending bus type order from run_bus_system.m.
    order = [1, 2, 3, 6, 8, 4, 5, 7, 9, 10, 11, 12, 13, 14]
    position = {bus: i for i, bus in enumerate(order)}
    adj = torch.zeros((14, 14), dtype=_DTYPE)
    for start, end, reactance in BRANCHES:
        i, j = position[start], position[end]
        adj[i, j] = adj[j, i] = reactance
    # The MATLAB graph uses x itself as the edge weight in this Laplacian.
    lap = torch.diag(adj.sum(dim=0)) - adj
    xd = torch.tensor([0.2995, 0.185, 0.185, 0.232, 0.232], dtype=_DTYPE)
    h = torch.tensor([5.148, 6.54, 6.54, 5.06, 5.06], dtype=_DTYPE)
    mass = 2 * h / (2 * math.pi * 60)
    gg = torch.diag(xd.reciprocal())
    gl = torch.zeros((5, 14), dtype=_DTYPE)
    gl[:, :5] = gg
    ll = -lap
    ll[:5, :5] -= gg
    # Symmetry allows one linear solve to supply both coupling terms.
    transfer = torch.linalg.solve(ll, gl.T)
    eye = torch.eye(5, dtype=_DTYPE)
    a = torch.zeros((10, 10), dtype=_DTYPE)
    a[:5, 5:] = eye
    a[5:, :5] = -(gg - gl @ transfer) / mass[:, None]
    a[5:, 5:] = -2 * eye / mass[:, None]
    b = torch.zeros((10, 19), dtype=_DTYPE)
    b[5:] = torch.cat([eye, -transfer.T], dim=1) / mass[:, None]
    return _discretize(a, b, _DT)


def _loads(time: Tensor) -> Tensor:
    # Signal Builder block 783 in bus_system.slx, without measurement noise.
    knots = time.new_tensor([0, 0.46, 1.5, 2.5, 4, 5, 6, 7, 10])
    values = time.new_tensor([1, 1.106, 1.2, 1.2, 0.8, 0.8, 1, 1, 1])
    i = torch.searchsorted(knots, time).clamp(1, len(knots) - 1)
    ratio = (time - knots[i - 1]) / (knots[i] - knots[i - 1])
    profile = torch.lerp(values[i - 1], values[i], ratio) - 1
    gains = torch.linspace(0.1, 0.9, 14, dtype=time.dtype)
    gains[:5] = 0
    return profile[:, None] * gains


@torch.no_grad()
def ieee14() -> tuple[Tensor, Tensor]:
    """Return 0 to 8 s and open-loop generator states [delta, omega].

    Hold generator input deviations at zero to isolate the deterministic
    demand response of the plant. Each state group uses buses 1, 2, 3, 6, 8.
    """
    time = torch.arange(801, dtype=_DTYPE) * _DT
    ad, bd = _dynamics()
    forcing = _loads(time[:-1]) @ bd[:, 5:].T
    states = torch.zeros((len(time), 10), dtype=_DTYPE)
    for k, offset in enumerate(forcing):
        states[k + 1] = ad @ states[k] + offset
    return time, states


def _measurement_model() -> tuple[Tensor, Tensor, Tensor, Tensor, Tensor]:
    """Discrete plant matrices and the observer measurement pair (C, D)."""
    order = [1, 2, 3, 6, 8, 4, 5, 7, 9, 10, 11, 12, 13, 14]
    position = {bus: i for i, bus in enumerate(order)}
    incidence = torch.zeros((14, len(BRANCHES)), dtype=_DTYPE)
    for column, (start, end, _) in enumerate(BRANCHES):
        incidence[position[start], column] = 1
        incidence[position[end], column] = -1
    susceptance = torch.diag(
        torch.tensor([1 / reactance for _, _, reactance in BRANCHES], dtype=_DTYPE)
    )
    power = -incidence @ susceptance @ incidence.T
    ad, bd = _dynamics()
    # Rebuild the continuous coupling used by C and D from the same ordering.
    adj = torch.zeros((14, 14), dtype=_DTYPE)
    for start, end, reactance in BRANCHES:
        i, j = position[start], position[end]
        adj[i, j] = adj[j, i] = reactance
    lap = torch.diag(adj.sum(dim=0)) - adj
    xd = torch.tensor([0.2995, 0.185, 0.185, 0.232, 0.232], dtype=_DTYPE)
    gg = torch.diag(xd.reciprocal())
    gl = torch.zeros((5, 14), dtype=_DTYPE)
    gl[:, :5] = gg
    ll = -lap
    ll[:5, :5] -= gg
    c_omega = torch.cat(
        [torch.zeros((5, 5), dtype=_DTYPE), torch.eye(5, dtype=_DTYPE)], dim=1
    )
    angle = torch.linalg.solve(ll, gl.T)
    c_pnet = torch.cat([-power @ angle, torch.zeros((14, 5), dtype=_DTYPE)], dim=1)
    c_obsv = torch.cat([c_omega, c_pnet])
    d_omega = torch.zeros((5, 19), dtype=_DTYPE)
    d_pnet = torch.cat(
        [torch.zeros((14, 5), dtype=_DTYPE), -power @ torch.linalg.inv(ll)], dim=1
    )
    d_obsv = torch.cat([d_omega, d_pnet])
    gain = torch.tensor(L_OBSV, dtype=_DTYPE)
    return ad, bd, c_obsv, d_obsv, gain


@torch.no_grad()
def ieee14_closed_loop() -> dict[str, Tensor]:
    """Noise-free IEEE 14-bus loop with the archived PI tracker and observer.

    The Simulink plant advances from the observer state. The archived observer
    gain came from MATLAB `place`; this implementation places the same poles on
    nine independent measurement rows because SciPy/MATLAB `place` is unavailable
    and C_obsv has rank 9.
    """
    time = torch.arange(801, dtype=_DTYPE) * _DT
    ad, bd, c_obsv, d_obsv, gain = _measurement_model()
    loads = _loads(time)
    state = torch.zeros(10, dtype=_DTYPE)
    estimate = torch.zeros(10, dtype=_DTYPE)
    omega_memory = torch.zeros(5, dtype=_DTYPE)
    ki_delay = torch.zeros(5, dtype=_DTYPE)
    states = torch.zeros((len(time), 10), dtype=_DTYPE)
    estimates = torch.zeros((len(time), 10), dtype=_DTYPE)
    controls = torch.zeros((len(time), 5), dtype=_DTYPE)
    residuals = torch.zeros(len(time), dtype=_DTYPE)
    measurements = torch.zeros((len(time), 19), dtype=_DTYPE)
    for k, t in enumerate(time):
        omega = (c_obsv @ estimate)[:5]
        error = -omega_memory
        power = ki_delay + 2 * error
        demand = loads[k]
        control = torch.cat([power, demand])
        output = c_obsv @ estimate + d_obsv @ control
        observed = output - d_obsv @ control
        residual = observed - c_obsv @ estimate
        states[k] = state
        estimates[k] = estimate
        controls[k] = power
        residuals[k] = residual.norm()
        measurements[k] = observed
        state = ad @ estimate + bd @ control
        estimate = ad @ estimate + bd @ control + gain @ residual
        omega_memory = omega
        ki_delay = 0.3 * error
    return {
        "time": time,
        "state": states,
        "estimate": estimates,
        "control": controls,
        "measurement": measurements,
        "residual": residuals,
    }
