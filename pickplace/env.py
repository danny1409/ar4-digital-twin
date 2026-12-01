"""The vectorized pick environment: an rsl_rl VecEnv over many worlds of the twin, a table, the cube and the box.

Observations are the 37 of twin_tools.skill, raw, in the base frame. Actions are the 7 of the skill interface, clipped to
[-1, 1]: six relative joint targets (each step moves a target by a * v_max / 50, clipped to the joint limits) and one jaw
value (>= 0 opens, < 0 closes, through the per-solver-step ramp). Rewards are the pipeline guide's pick terms. An episode ends
on success (the pick holds the cube for HOLD_S), after 5 s, when the cube is more than 1 m from the base, or when a world's
state is not finite; a success is also marked as a time-out so rsl_rl bootstraps its value instead of treating it as terminal.
"""

from __future__ import annotations

import numpy as np
import torch
from tensordict import TensorDict

from rsl_rl.env import VecEnv
from twin_tools.skill import CONTROL_HZ
from twin_tools.task import ACTION_TIMEOUT_S, HOLD_S, TABLE_Z, sample_placements

from . import predicates as P
from .kin import Arm, down_pose
from .overlap import MAX_DRAWS, Overlap
from .sim import Sim
from .state import View, reset

HOME_NOISE = 0.1          # rad of uniform noise on each arm joint at a pick reset
MAX_CUBE_RANGE = 1.0      # m from the base
LIFT_HEIGHT = 0.04        # m the cube's lowest point must be above the table for `lifted`
DT = 1.0 / CONTROL_HZ
HOLD_STEPS = int(round(HOLD_S * CONTROL_HZ))
EPISODE_STEPS = int(round(ACTION_TIMEOUT_S * CONTROL_HZ))
WEIGHTS = {"reaching": 1.0, "lifted": 15.0, "holding": 20.0, "action_rate": -1e-4, "joint_vel": -1e-4}


def home_pose(arm: Arm) -> np.ndarray:
    """The pick start: the grasp frame pointing down, 0.20 m above the table at (0.30, 0), solved once."""
    for q0 in (np.radians([0, 17, 50, 0, -25, 0]), np.zeros(6)):
        q, ok = arm.ik(down_pose(0.30, 0.0, 0.20), q0, iterations=300)
        if ok:
            return q
    raise RuntimeError("no IK solution for the pick start pose")


class PickEnv(VecEnv):
    def __init__(self, num_envs: int, seed: int = 0, device: str = "cuda:0"):
        self.num_envs, self.num_actions, self.device = num_envs, 7, device
        self.max_episode_length = EPISODE_STEPS
        self.cfg = {"skill": "pick", "num_envs": num_envs, "seed": seed}
        self.arm = Arm()
        self.sim = Sim(num_envs, device=device)
        self.view = View(self.sim, self.arm)
        self.home = torch.tensor(home_pose(self.arm), dtype=torch.float32, device=device)
        self.overlap = Overlap(self.arm, device)
        self.reseed(seed)
        self.episode_length_buf = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.last_action = torch.zeros(num_envs, 7, device=device)
        self.hold_count = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.out_of_draws, self.total_out_of_draws = 0, 0
        self._reset(torch.arange(num_envs, device=device))

    # -- resets ---------------------------------------------------------------------------------------------------------
    def _draw(self, k: int):
        cube, box = sample_placements(self.rng, k)
        noise = (torch.rand(k, 6, device=self.device, generator=self.gen) * 2 - 1) * HOME_NOISE
        arm_q = torch.maximum(torch.minimum(self.home + noise, self.sim.upper), self.sim.lower)
        return (arm_q, torch.tensor(cube, dtype=torch.float32, device=self.device),
                torch.tensor(box, dtype=torch.float32, device=self.device))

    def reseed(self, seed: int) -> None:
        """Restart the random draws, so that evaluations of different checkpoints see the same worlds."""
        self.rng = np.random.default_rng(seed)
        self.gen = torch.Generator(device=self.device)
        self.gen.manual_seed(seed)

    def _reset(self, ids: torch.Tensor) -> None:
        """Reset worlds into the pick precondition. A start whose arm, cube or box overlap is redrawn, up to MAX_DRAWS times."""
        k = len(ids)
        arm_q, cube, box = self._draw(k)
        bad = self.overlap(arm_q, cube, box)
        for _ in range(MAX_DRAWS - 1):
            if not bad.any():
                break
            idx = torch.nonzero(bad).flatten()
            a2, c2, b2 = self._draw(len(idx))
            arm_q[idx], cube[idx], box[idx] = a2, c2, b2
            bad[idx] = self.overlap(a2, c2, b2)
        self.out_of_draws = int(bad.sum())                         # worlds that kept an overlapping start
        self.total_out_of_draws += self.out_of_draws
        reset(self.sim, ids, arm_q, cube, box)
        self.episode_length_buf[ids] = 0
        self.last_action[ids] = 0.0
        self.hold_count[ids] = 0

    def get_observations(self) -> TensorDict:
        return TensorDict({"policy": self.view.observations(self.last_action)}, batch_size=[self.num_envs])

    # -- stepping -------------------------------------------------------------------------------------------------------
    def step(self, actions: torch.Tensor):
        sim, view = self.sim, self.view
        a = actions.to(self.device).clamp(-1.0, 1.0)
        a = torch.nan_to_num(a, nan=0.0)
        target = sim.target[sim.arm_idx]
        target = torch.maximum(torch.minimum(target + a[:, :6] * sim.v_max / CONTROL_HZ, sim.upper), sim.lower)
        sim.opening[:] = (a[:, 6] >= 0).float()
        sim.step(target)
        self.episode_length_buf += 1

        v = view.read()
        pred = view.predicates(v)
        finite = torch.isfinite(sim.joint_q).all(-1) & torch.isfinite(sim.joint_qd).all(-1) & torch.isfinite(v["cube_pos"]).all(-1)
        d = (v["grasp_pos"] - v["cube_pos"]).norm(dim=-1)
        lowest = P.lowest_point(v["cube_pos"], P.quat_to_matrix(v["cube_quat"]))
        terms = {
            "reaching": 1.0 - torch.tanh(d / 0.1),
            "lifted": ((lowest - TABLE_Z) > LIFT_HEIGHT).float(),
            "holding": pred["holding"].float(),
            "action_rate": ((a - self.last_action) ** 2).sum(-1),
            "joint_vel": (sim.joint_qd[:, :8] ** 2).sum(-1),
        }
        reward = sum(WEIGHTS[k] * terms[k] for k in WEIGHTS) * DT
        reward = torch.where(finite, reward, torch.zeros_like(reward))
        self.last_action = a

        self.hold_count = torch.where(pred["holding"], self.hold_count + 1, torch.zeros_like(self.hold_count))
        success = self.hold_count >= HOLD_STEPS
        timeout = self.episode_length_buf >= self.max_episode_length
        far = v["cube_pos"].norm(dim=-1) > MAX_CUBE_RANGE
        bad = ~finite
        done = success | timeout | far | bad
        time_outs = (success | timeout) & ~bad          # a success is bootstrapped like a time-out, not treated as terminal

        log = {"/success": success.float().mean(), "/holding": terms["holding"].mean(), "/lifted": terms["lifted"].mean(),
               "/reaching": terms["reaching"].mean(), "/non_finite_worlds": bad.float().sum(), "/cube_out_of_range": far.float().sum()}
        ids = torch.nonzero(done).flatten()
        self.last_success = success.clone()
        self.out_of_draws = 0
        if len(ids):
            self._reset(ids)
        log["/resets_out_of_draws"] = torch.tensor(float(self.out_of_draws), device=self.device)
        extras = {"time_outs": time_outs, "log": log}
        return self.get_observations(), reward, done.to(torch.long), extras
