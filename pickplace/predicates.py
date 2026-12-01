"""The task's predicates as checks on the simulation state, one boolean per world: on, holding, inside, gripper_empty.

PDDL writes `in` for the cube in the box; Python spells it `inside`. The same functions reset each world into an action's
precondition, decide success in the environment, gate the executor and let the judge decide every episode, so a
tolerance that moves moves everywhere. Tolerances are the pipeline guide's, which worked on its reference twin:

    on            cube's lowest point within 3 mm of the table and its speed under 0.05 m/s
    holding       each jaw's inner face within 2 mm of the cube (and at most 2 mm into it), the cube's center over both
                  faces, and the cube's bottom at least 0.01 m up
    inside        the cube's footprint within the box's inner walls (1 mm into a wall allowed), its bottom below the rim,
                  at rest
    gripper_empty each jaw clear of the cube by more than 2 mm along some axis of the jaw's frame
"""

from __future__ import annotations

import torch

from twin_tools.task import BOX_INNER, BOX_WALL_HEIGHT, BOX_WALL_THICKNESS, CUBE_EDGE, TABLE_Z

ON_HEIGHT = 0.003        # m above the table
AT_REST = 0.05           # m/s
CONTACT_GAP = 0.002      # m between a jaw's face and the cube
PENETRATION = 0.002      # m a jaw may sink into the cube (twin-check's GRASP_PENETRATION)
LIFTED = 0.01            # m the cube's bottom must be off the table for holding
WALL_SLACK = 0.001       # m into a wall that still counts as inside
CLEAR = 0.002            # m a jaw must be clear of the cube for gripper_empty
H = CUBE_EDGE / 2


def quat_to_matrix(q: torch.Tensor) -> torch.Tensor:
    """(..., 4) quaternions in (x, y, z, w) order to (..., 3, 3) rotation matrices."""
    x, y, z, w = q.unbind(-1)
    return torch.stack([
        1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
        2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
        2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], dim=-1).reshape(*q.shape[:-1], 3, 3)


def cube_extent(Rc: torch.Tensor, axis: torch.Tensor) -> torch.Tensor:
    """How far the cube reaches from its center along a unit vector: H (|c_x.a| + |c_y.a| + |c_z.a|)."""
    return H * (Rc.transpose(-1, -2) @ axis.unsqueeze(-1)).abs().sum(dim=(-2, -1))


def lowest_point(cube_pos: torch.Tensor, Rc: torch.Tensor) -> torch.Tensor:
    """The cube's lowest height, from its lowest corner, not its center (a tilted cube sits lower)."""
    return cube_pos[:, 2] - H * Rc[:, 2, :].abs().sum(-1)


def on(cube_pos, cube_quat, cube_vel) -> torch.Tensor:
    Rc = quat_to_matrix(cube_quat)
    return (lowest_point(cube_pos, Rc) - TABLE_Z <= ON_HEIGHT) & (cube_vel.norm(dim=-1) < AT_REST)


def _jaw_terms(cube_pos, Rc, jaw_pos, Rj, half, inward):
    """For one jaw: the signed gap between its inner face and the cube along the closing direction (positive when apart),
    and whether the cube's center lies over the face. `inward` is +1 or -1: the jaw's inner face is at -inward * hx
    in its own x axis (jaw 1 sits at +x and closes toward -x)."""
    normal = inward * Rj[:, :, 0]                                      # from the jaw toward the gripper's center
    face = jaw_pos + half[0] * normal
    gap = ((cube_pos - face) * normal).sum(-1) - cube_extent(Rc, normal)
    local = (Rj.transpose(-1, -2) @ (cube_pos - jaw_pos).unsqueeze(-1)).squeeze(-1)  # the cube's center in the jaw frame
    over = (local[:, 1].abs() <= half[1]) & (local[:, 2].abs() <= half[2])
    return gap, over


def holding(cube_pos, cube_quat, jaw1_pos, jaw1_quat, jaw2_pos, jaw2_quat, half) -> torch.Tensor:
    Rc, R1, R2 = quat_to_matrix(cube_quat), quat_to_matrix(jaw1_quat), quat_to_matrix(jaw2_quat)
    g1, over1 = _jaw_terms(cube_pos, Rc, jaw1_pos, R1, half, -1.0)    # jaw 1 is at +x and closes toward -x
    g2, over2 = _jaw_terms(cube_pos, Rc, jaw2_pos, R2, half, +1.0)
    touching = (g1 <= CONTACT_GAP) & (g1 >= -PENETRATION) & (g2 <= CONTACT_GAP) & (g2 >= -PENETRATION)
    return touching & over1 & over2 & (lowest_point(cube_pos, Rc) - TABLE_Z >= LIFTED)


def gripper_empty(cube_pos, cube_quat, jaw1_pos, jaw1_quat, jaw2_pos, jaw2_quat, half) -> torch.Tensor:
    Rc = quat_to_matrix(cube_quat)
    out = torch.ones(cube_pos.shape[0], dtype=torch.bool, device=cube_pos.device)
    for pos, quat in ((jaw1_pos, jaw1_quat), (jaw2_pos, jaw2_quat)):
        Rj = quat_to_matrix(quat)
        clear = torch.zeros_like(out)
        for axis in range(3):
            a = Rj[:, :, axis]
            apart = ((cube_pos - pos) * a).sum(-1).abs() - cube_extent(Rc, a) - half[axis]
            clear |= apart > CLEAR
        out &= clear
    return out


def inside(cube_pos, cube_quat, cube_vel, box_pos) -> torch.Tensor:
    Rc = quat_to_matrix(cube_quat)
    rel = cube_pos - box_pos
    reach = H * Rc[:, :2, :].abs().sum(-1)                              # the cube's footprint half-widths along x and y
    within = ((rel[:, :2].abs() + reach) <= BOX_INNER / 2 + WALL_SLACK).all(-1)
    below_rim = lowest_point(cube_pos, Rc) - TABLE_Z < BOX_WALL_HEIGHT
    return within & below_rim & (cube_vel.norm(dim=-1) < AT_REST)
