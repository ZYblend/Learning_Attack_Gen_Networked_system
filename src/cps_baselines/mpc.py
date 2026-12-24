"""Pipeline MPC from the archived run scripts and Simulink MATLAB Function."""

import torch
from torch import Tensor


def pinv_abs(matrix: Tensor, tol: float) -> Tensor:
    """Moore-Penrose inverse with MATLAB's absolute singular-value cutoff."""
    u, singular, vh = torch.linalg.svd(matrix, full_matrices=False)
    inverted = torch.where(singular < tol, torch.zeros_like(singular), singular.reciprocal())
    return (vh.mH * inverted) @ u.mH


def build_mpc(
    a: Tensor,
    b: Tensor,
    b_h: Tensor,
    b_dem: Tensor,
    sample: float,
    horizon: int = 10,
) -> dict[str, Tensor]:
    n = a.shape[0]
    ad = torch.eye(n, dtype=a.dtype) + a * sample
    bd = b * sample
    b_hd = b_h * sample
    b_demd = b_dem * sample
    a_bar = torch.zeros((n * horizon, n * (horizon + 1)), dtype=a.dtype)
    for step in range(horizon):
        rows = slice(step * n, (step + 1) * n)
        a_bar[rows, step * n : (step + 1) * n] = -ad
        a_bar[rows, (step + 1) * n : (step + 2) * n] = torch.eye(n, dtype=a.dtype)
    b_bar = torch.kron(torch.eye(horizon, dtype=a.dtype), bd)
    e0 = torch.cat(
        [torch.eye(n, dtype=a.dtype), torch.zeros((n, n * horizon), dtype=a.dtype)],
        dim=1,
    )
    e1 = torch.cat(
        [torch.zeros((n, n * horizon), dtype=a.dtype), torch.eye(n, dtype=a.dtype)],
        dim=1,
    )
    aeq = torch.cat(
        [
            torch.cat([a_bar, -b_bar], dim=1),
            torch.cat([e0, torch.zeros((n, horizon), dtype=a.dtype)], dim=1),
            torch.cat([e1, torch.zeros((n, horizon), dtype=a.dtype)], dim=1),
        ]
    )
    q_bar = torch.kron(torch.eye(horizon + 1, dtype=a.dtype), 10 * torch.eye(n, dtype=a.dtype))
    r_bar = 0.2 * torch.eye(horizon, dtype=a.dtype)
    zeros_qr = torch.zeros((q_bar.shape[0], r_bar.shape[1]), dtype=a.dtype)
    zeros_rq = torch.zeros((r_bar.shape[0], q_bar.shape[1]), dtype=a.dtype)
    mass = torch.cat(
        [torch.cat([q_bar, zeros_qr], dim=1), torch.cat([zeros_rq, r_bar], dim=1)]
    )
    return {
        "a_inv": pinv_abs(ad - torch.eye(n, dtype=a.dtype), 0.01),
        "aeq": aeq,
        "mass": mass,
        "b_hd": b_hd,
        "b_demd": b_demd,
        "n": torch.tensor(n),
        "horizon": torch.tensor(horizon),
    }


def mpc_step(
    pressure: Tensor,
    flows: Tensor,
    pressure_eq: Tensor,
    flow_eq: Tensor,
    model: dict[str, Tensor],
) -> tuple[Tensor, Tensor]:
    """Return the internal pressure error and the source-flow command."""
    n = int(model["n"])
    horizon = int(model["horizon"])
    delta_w = flows - flow_eq[1:]
    pw = model["a_inv"] @ (
        model["b_hd"] @ delta_w[:2] + model["b_demd"] @ delta_w[2:]
    )
    delta_p = pressure - pressure_eq + pw
    beq = torch.cat(
        [
            torch.zeros(n * horizon, dtype=pressure.dtype),
            delta_p,
            pw,
        ]
    )
    objective = torch.cat(
        [
            -model["mass"][: n * (horizon + 1), : n * (horizon + 1)]
            @ pw.repeat(horizon + 1),
            torch.zeros(horizon, dtype=pressure.dtype),
        ]
    )
    kkt = torch.cat(
        [
            torch.cat([model["mass"], model["aeq"].T], dim=1),
            torch.cat(
                [
                    model["aeq"],
                    torch.zeros(
                        (model["aeq"].shape[0], model["aeq"].shape[0]),
                        dtype=pressure.dtype,
                    ),
                ],
                dim=1,
            ),
        ]
    )
    solution = pinv_abs(kkt, 0.01)[: model["mass"].shape[0]] @ torch.cat(
        [-objective, beq]
    )
    command = solution[n * horizon] + flow_eq[0]
    return delta_p, command
