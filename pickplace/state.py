"""Reading the simulation: poses of the cube, box, jaws and grasp frame, the 37 observations, and resets."""

from __future__ import annotations

import numpy as np
import torch

from twin_tools.task import CUBE_EDGE, TABLE_Z, sample_placements

from . import predicates as P
from .kin import Arm
from .sim import BODIES, BOX, CUBE, Sim, jaw_half_extents

LINK6, JAW1, JAW2 = 6, 8, 9  # a world's body indices


def yaw_quat(yaw: torch.Tensor) -> torch.Tensor:
    """Quaternions (x, y, z, w) for rotations about the vertical by yaw."""
    z = torch.zeros_like(yaw)
    return torch.stack([z, z, torch.sin(yaw / 2), torch.cos(yaw / 2)], dim=-1)


class View:
    """The simulation's state as per-world tensors. body_qd is (linear velocity, angular velocity): checked by a drop."""

    def __init__(self, sim: Sim, arm: Arm):
        self.sim, self.grasp_z = sim, arm.grasp_z
        self.half = jaw_half_extents()

    def read(self) -> dict[str, torch.Tensor]:
        s, n = self.sim, self.sim.n
        bq, bqd = s.body_q.view(n, BODIES, 7), s.body_qd.view(n, BODIES, 6)
        out = {"cube_pos": bq[:, CUBE, :3], "cube_quat": bq[:, CUBE, 3:], "cube_vel": bqd[:, CUBE, :3],
               "box_pos": bq[:, BOX, :3], "jaw1_pos": bq[:, JAW1, :3], "jaw1_quat": bq[:, JAW1, 3:],
               "jaw2_pos": bq[:, JAW2, :3], "jaw2_quat": bq[:, JAW2, 3:]}
        R6 = P.quat_to_matrix(bq[:, LINK6, 3:])
        out["grasp_pos"] = bq[:, LINK6, :3] + R6[:, :, 2] * self.grasp_z
        out["grasp_quat"] = bq[:, LINK6, 3:]
        return out

    def predicates(self, v: dict | None = None) -> dict[str, torch.Tensor]:
        v = v or self.read()
        jaws = (v["jaw1_pos"], v["jaw1_quat"], v["jaw2_pos"], v["jaw2_quat"], self.half)
        return {"on": P.on(v["cube_pos"], v["cube_quat"], v["cube_vel"]),
                "holding": P.holding(v["cube_pos"], v["cube_quat"], *jaws),
                "gripper_empty": P.gripper_empty(v["cube_pos"], v["cube_quat"], *jaws),
                "inside": P.inside(v["cube_pos"], v["cube_quat"], v["cube_vel"], v["box_pos"])}

    def observations(self, last_action: torch.Tensor) -> torch.Tensor:
        """(n, 37): joint_pos, joint_vel, jaw_opening, grasp_pos, grasp_quat, cube_pos, cube_quat, box_pos, last_action."""
        s, v = self.sim, self.read()
        return torch.cat([s.joint_q[:, :6], s.joint_qd[:, :6], s.joint_q[:, 6:7] + s.joint_q[:, 7:8], v["grasp_pos"],
                          v["grasp_quat"], v["cube_pos"], v["cube_quat"], v["box_pos"], last_action], dim=-1)


def reset(sim: Sim, ids: torch.Tensor, arm_q: torch.Tensor, cube_xy_yaw: torch.Tensor, box_xy: torch.Tensor,
          jaw_q: torch.Tensor | None = None, cube_z: torch.Tensor | None = None, cube_quat=None) -> None:
    """Put worlds `ids` in a state: arm at arm_q, jaws open (or at jaw_q), the cube on the table at (x, y, yaw) or at
    cube_z, the box at (x, y), everything at rest, and every target where its joint is."""
    q = sim.joint_q
    q[ids, :6] = arm_q
    q[ids, 6:8] = sim.stroke if jaw_q is None else jaw_q
    q[ids, 8] = cube_xy_yaw[:, 0]
    q[ids, 9] = cube_xy_yaw[:, 1]
    q[ids, 10] = TABLE_Z + CUBE_EDGE / 2 if cube_z is None else cube_z
    q[ids, 11:15] = yaw_quat(cube_xy_yaw[:, 2]) if cube_quat is None else cube_quat
    q[ids, 15] = box_xy[:, 0]
    q[ids, 16] = box_xy[:, 1]
    q[ids, 17] = TABLE_Z
    q[ids, 18:22] = torch.tensor([0.0, 0.0, 0.0, 1.0], device=q.device)
    sim.joint_qd[ids] = 0.0
    sim.sync()
    sim.target[sim.arm_idx[ids]] = arm_q
    sim.target[sim.jaw_idx[ids]] = q[ids, 6:8]
    sim.opening[ids] = 1.0


def reset_rows(sim: Sim, ids: torch.Tensor, rows: torch.Tensor, jaws_closed: bool = True) -> None:
    """Put worlds `ids` in recorded states: rows are full joint_q rows (arm, jaws, cube, box), everything at rest. The jaw
    drives are commanded closed, as they were when pick held the cube, and every target is where its joint is."""
    sim.joint_q[ids] = rows
    sim.joint_qd[ids] = 0.0
    sim.sync()
    sim.target[sim.arm_idx[ids]] = rows[:, :6]
    sim.target[sim.jaw_idx[ids]] = 0.0 if jaws_closed else rows[:, 6:8]
    sim.opening[ids] = 0.0 if jaws_closed else 1.0


def sample(sim: Sim, n: int, seed: int) -> tuple[torch.Tensor, torch.Tensor]:
    """n cube (x, y, yaw) and box (x, y) draws from the course's sampler."""
    cube, box = sample_placements(np.random.default_rng(seed), n)
    return (torch.tensor(cube, dtype=torch.float32, device=sim.device),
            torch.tensor(box, dtype=torch.float32, device=sim.device))
