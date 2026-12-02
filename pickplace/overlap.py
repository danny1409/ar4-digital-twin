"""Overlap test for a fresh start: does the arm, the cube or the box start inside another, or the arm below the table?

The cube and the box are boxes, the arm is points sampled on its meshes and on the gripper's boxes, all with a 1 mm margin
(the pipeline guide's test). A start that fails is redrawn, up to MAX_DRAWS times, and the worlds that run out of draws are
counted, because a start inside another body gives the solver a violent first step.
"""

from __future__ import annotations

import numpy as np
import torch

from twin_tools.task import BOX_INNER, BOX_WALL_HEIGHT, BOX_WALL_THICKNESS, CUBE_EDGE, TABLE_Z

from .kin import Arm
from .sim import GRIPPER, _load_twin, jaw_half_extents

MARGIN = 0.001      # m
MAX_DRAWS = 100
POINTS_PER_LINK = 80


def fk_batch(arm: Arm, q: torch.Tensor) -> torch.Tensor:
    """Frames 0..6 for a batch of joint vectors (k, 6): (k, 7, 4, 4), standard DH as twin_tools.dh."""
    k = q.shape[0]
    T = torch.eye(4, device=q.device).expand(k, 4, 4).clone()
    frames = [T]
    for n, row in enumerate(arm.rows):
        th = q[:, n] + row.theta_offset
        ct, st = torch.cos(th), torch.sin(th)
        ca, sa = float(np.cos(row.alpha)), float(np.sin(row.alpha))
        A = torch.zeros(k, 4, 4, device=q.device)
        A[:, 0, 0], A[:, 0, 1], A[:, 0, 2], A[:, 0, 3] = ct, -st * ca, st * sa, row.a * ct
        A[:, 1, 0], A[:, 1, 1], A[:, 1, 2], A[:, 1, 3] = st, ct * ca, -ct * sa, row.a * st
        A[:, 2, 1], A[:, 2, 2], A[:, 2, 3] = sa, ca, row.d
        A[:, 3, 3] = 1.0
        T = T @ A
        frames.append(T)
    return torch.stack(frames, dim=1)


class Overlap:
    def __init__(self, arm: Arm, device: str):
        self.arm, self.device = arm, device
        twin = _load_twin()
        rng = np.random.default_rng(0)
        pts = []
        for n, label in enumerate(twin.LINKS):
            vertices, _ = twin._stl(twin.CAD / f"{label}.stl")
            pick = rng.choice(len(vertices), size=min(POINTS_PER_LINK, len(vertices)), replace=False)
            pts.append(torch.tensor(vertices[pick], dtype=torch.float32, device=device))
        self.link_points = pts                                  # per link, in its own DH frame (metres)
        from twin_tools.kdb import si
        base_h = [si(GRIPPER, f"base_size_{a}") / 2 for a in "xyz"]
        jaw_h = jaw_half_extents()
        stroke = si(GRIPPER, "jaw_stroke")
        grid = np.stack(np.meshgrid(*[np.linspace(-1, 1, 4)] * 3, indexing="ij"), -1).reshape(-1, 3)
        boxes = [((0, 0, base_h[2]), base_h)]
        for side in (1, -1):
            boxes.append(((side * (twin.CLOSED_GAP / 2 + jaw_h[0] + stroke), 0, base_h[2] * 2 + jaw_h[2]), jaw_h))   # jaws open
        self.gripper_points = torch.tensor(np.concatenate([np.array(c) + grid * np.array(h) for c, h in boxes]),
                                           dtype=torch.float32, device=device)     # in link 6's frame
        self.outer = BOX_INNER / 2 + BOX_WALL_THICKNESS

    def __call__(self, arm_q: torch.Tensor, cube: torch.Tensor, box: torch.Tensor, arm_cube: bool = True) -> torch.Tensor:
        """True for each start that fails the test. arm_q (k, 6), cube (k, 3) x y yaw, box (k, 2) x y. A place start holds
        the cube between the jaws on purpose, so it passes arm_cube=False and the arm is tested against the table and box."""
        k = arm_q.shape[0]
        T = fk_batch(self.arm, arm_q)
        world = []
        for n in range(2, 7):                                    # link 0 sits on the table by design; link 1 is clear of it
            P = self.link_points[n]
            world.append(torch.einsum("kij,pj->kpi", T[:, n, :3, :3], P) + T[:, n, :3, 3].unsqueeze(1))
        world.append(torch.einsum("kij,pj->kpi", T[:, 6, :3, :3], self.gripper_points) + T[:, 6, :3, 3].unsqueeze(1))
        pts = torch.cat(world, dim=1)                            # (k, points, 3)
        bad = (pts[:, :, 2] < TABLE_Z + MARGIN).any(-1)          # the arm below (or on) the table
        h = CUBE_EDGE / 2 + MARGIN
        c, s = torch.cos(cube[:, 2]), torch.sin(cube[:, 2])
        rel = pts[:, :, :2] - cube[:, None, :2]
        lx, ly = c[:, None] * rel[..., 0] + s[:, None] * rel[..., 1], -s[:, None] * rel[..., 0] + c[:, None] * rel[..., 1]
        if arm_cube:
            bad |= ((lx.abs() < h) & (ly.abs() < h) & (pts[:, :, 2] < TABLE_Z + CUBE_EDGE + MARGIN)).any(-1)     # the arm in the cube
        inbox = ((pts[:, :, 0] - box[:, None, 0]).abs() < self.outer + MARGIN) & ((pts[:, :, 1] - box[:, None, 1]).abs() < self.outer + MARGIN) \
            & (pts[:, :, 2] < TABLE_Z + BOX_WALL_HEIGHT + MARGIN)
        bad |= inbox.any(-1)                                     # the arm in the box
        ext = (CUBE_EDGE / 2) * (c.abs() + s.abs()) + MARGIN     # the cube's footprint half-width along x and y
        bad |= ((cube[:, 0] - box[:, 0]).abs() < self.outer + ext) & ((cube[:, 1] - box[:, 1]).abs() < self.outer + ext)  # cube in box
        return bad
