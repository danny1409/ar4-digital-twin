"""The place skill's environment: start holding the cube, end with it in the box and the gripper empty.

Starts, as the pipeline guide describes them, from two sources:

  synthetic  the cube is drawn like pick's (x, y, yaw), upright, with the grasp frame at its centre at a height drawn from the floor
             (the lowest a held cube can be) up to 0.20 m; J6 is turned so the jaws face the nearest pair of the cube's faces;
             0.05 rad of joint noise is added; the arm pose comes from an IK grid, interpolated; unreachable or overlapping starts
             are redrawn. The jaws start open, each 1.5 mm from the cube, and close during a 20-step settle phase inside the
             episode (weightless for the first 10 steps, gravity on for the next 10, the arm held, actions ignored, no reward).
  handovers  the states pick actually hands over, recorded by pickplace.handover_bank, so place sees what pick gives it. These
             start already holding the cube, with no settle phase.

Rewards are the guide's place terms: tracking_coarse 16, tracking_fine 5, release 10, placed 20, action_rate and joint_vel -1e-4,
times the control step. A success (the cube in the box, the gripper empty, for HOLD_S) is marked as a time-out.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from twin_tools.task import BOX_INNER, BOX_WALL_HEIGHT, CUBE_EDGE, TABLE_Z, sample_placements

from . import predicates as P
from .env import DT, HOLD_STEPS, MAX_CUBE_RANGE, PickEnv, SETTLE_STEPS
from .overlap import fk_batch
from .place_grid import FLOOR_HEIGHT, GridIK
from .state import reset, reset_rows

NOISE = 0.05            # rad of joint noise on a synthetic start
HEIGHT_MAX = 0.20       # m
JAW_GAP = 0.0015        # m between each jaw face and the cube at a synthetic start, before the jaws close
PLACE_WEIGHTS = {"tracking_coarse": 16.0, "tracking_fine": 5.0, "release": 10.0, "placed": 20.0,
                 "action_rate": -1e-4, "joint_vel": -1e-4}
ABOVE_BOX = 0.08        # m above the box's bottom face: the tracking target


class PlaceEnv(PickEnv):
    skill = "place"
    # jaw coordinate (from fully closed, whose faces are 1 mm from the centre) at which a jaw touches the cube, less 0.5 mm
    settle_floor = CUBE_EDGE / 2 - 0.001 - 0.0005

    def __init__(self, num_envs: int, seed: int = 0, device: str = "cuda:0", bank: Path | None = Path("runs/handover_bank.pt"),
                 bank_fraction: float = 0.5):
        self.grid = GridIK(device)
        self.bank = None
        if bank is not None and Path(bank).exists():
            self.bank = torch.load(bank)["joint_q"].to(device)
        self.bank_fraction = bank_fraction if self.bank is not None else 0.0
        super().__init__(num_envs, seed=seed, device=device)
        self.j6_sign = self._j6_sign()

    # -- starts ---------------------------------------------------------------------------------------------------------
    def _j6_sign(self) -> float:
        """+1 if turning J6 by d turns the gripper's x axis by +d about the vertical, else -1 (checked, not assumed)."""
        q = self.home.unsqueeze(0).clone()
        q2 = q.clone()
        q2[0, 5] += 0.2
        yaw = lambda T: torch.atan2(T[:, 1, 0], T[:, 0, 0])
        turn = yaw(fk_batch(self.arm, q2)[:, 6]) - yaw(fk_batch(self.arm, q)[:, 6])
        return float(torch.sign(torch.remainder(turn + np.pi, 2 * np.pi) - np.pi).item())   # wrapped: the x axis sits at yaw pi

    def _draw_synthetic(self, k: int):
        if not hasattr(self, "j6_sign"):                          # the parent constructor resets before this class finishes its own
            self.j6_sign = self._j6_sign()
        cube, box = sample_placements(self.rng, k)
        cube = torch.tensor(cube, dtype=torch.float32, device=self.device)
        box = torch.tensor(box, dtype=torch.float32, device=self.device)
        h = FLOOR_HEIGHT + torch.rand(k, device=self.device, generator=self.gen) * (HEIGHT_MAX - FLOOR_HEIGHT)
        q = self.grid(cube[:, 0], cube[:, 1], h)
        T = fk_batch(self.arm, q)[:, 6]
        yaw = torch.atan2(T[:, 1, 0], T[:, 0, 0])
        best_q6 = torch.full((k,), float("inf"), device=self.device)
        q6 = q[:, 5].clone()
        for j in range(4):                                       # the jaws can face either pair of the cube's faces, either way up
            d = torch.remainder(cube[:, 2] + j * np.pi / 2 - yaw + np.pi, 2 * np.pi) - np.pi
            cand = q[:, 5] + self.j6_sign * d
            ok = (cand.abs() <= self.sim.upper[5] - 0.05) & (cand.abs() < best_q6)
            q6 = torch.where(ok, cand, q6)
            best_q6 = torch.where(ok, cand.abs(), best_q6)
        q[:, 5] = q6
        noise = (torch.rand(k, 6, device=self.device, generator=self.gen) * 2 - 1) * NOISE
        q = torch.maximum(torch.minimum(q + noise, self.sim.upper), self.sim.lower)
        return q, cube, box, h

    def _bad_synthetic(self, q, cube, box, h):
        """True for starts to redraw: no IK at that point, the grasp frame off its target, or an overlap."""
        bad = ~torch.isfinite(q).all(-1)
        qq = torch.nan_to_num(q)
        T = fk_batch(self.arm, qq)[:, 6]
        grasp = T[:, :3, 3] + T[:, :3, 2] * self.arm.grasp_z
        want = torch.stack([cube[:, 0], cube[:, 1], h], dim=-1)
        bad |= (grasp - want).norm(dim=-1) > 0.02                # the noise moves the grasp frame by up to a centimetre
        bad |= self.overlap(qq, cube, box, arm_cube=False)
        return bad

    def _reset(self, ids: torch.Tensor) -> None:
        k = len(ids)
        from_bank = torch.rand(k, device=self.device, generator=self.gen) < self.bank_fraction
        b_ids, s_ids = ids[from_bank], ids[~from_bank]
        if len(b_ids):
            rows = self.bank[torch.randint(len(self.bank), (len(b_ids),), device=self.device, generator=self.gen)]
            reset_rows(self.sim, b_ids, rows)
            self._finish_reset(b_ids, settle=0)
        if len(s_ids):
            q, cube, box, h = self._redraw(s_ids, self._draw_synthetic, self._bad_synthetic)
            q = torch.nan_to_num(q, nan=0.0)                     # a world that ran out of draws starts anyway, counted in the log
            # the grasp frame is the cube's centre; the jaws start JAW_GAP from its faces, open, and the settle closes them
            jaw_q = torch.full((len(s_ids), 2), CUBE_EDGE / 2 + JAW_GAP - self._half_closed_gap(), device=self.device)
            T = fk_batch(self.arm, q)[:, 6]
            grasp = T[:, :3, 3] + T[:, :3, 2] * self.arm.grasp_z
            reset(self.sim, s_ids, q, torch.cat([grasp[:, :2], cube[:, 2:]], dim=-1), box, jaw_q=jaw_q, cube_z=grasp[:, 2])
            self.sim.opening[s_ids] = 0.0                       # the jaws are commanded closed from the first step
            self._finish_reset(s_ids, settle=SETTLE_STEPS)

    def _half_closed_gap(self) -> float:
        from .sim import jaw_half_extents  # noqa: F401  (the closed gap is half of twin/build.py's CLOSED_GAP)
        return 0.001

    # -- scoring --------------------------------------------------------------------------------------------------------
    def _score(self, a, v, pred, finite, settling):
        sim = self.sim
        target = v["box_pos"] + torch.tensor([0.0, 0.0, ABOVE_BOX], device=self.device)
        d = (v["cube_pos"] - target).norm(dim=-1)
        lowest = P.lowest_point(v["cube_pos"], P.quat_to_matrix(v["cube_quat"]))
        over = ((v["cube_pos"][:, :2] - v["box_pos"][:, :2]).abs() < BOX_INNER / 2).all(-1)
        placed = pred["inside"] & pred["gripper_empty"]
        terms = {
            "tracking_coarse": 1.0 - torch.tanh(d / 0.3),
            "tracking_fine": 1.0 - torch.tanh(d / 0.05),
            "release": (over & ((lowest - TABLE_Z) < BOX_WALL_HEIGHT) & pred["gripper_empty"]).float(),
            "placed": placed.float(),
            "action_rate": ((a - self.last_action) ** 2).sum(-1),
            "joint_vel": (sim.joint_qd[:, :8] ** 2).sum(-1),
        }
        self.hold_count = torch.where(placed, self.hold_count + 1, torch.zeros_like(self.hold_count))
        return terms, self.hold_count >= HOLD_STEPS, PLACE_WEIGHTS
