"""The vectorized skill environments: rsl_rl VecEnvs over many worlds of the twin, a table, the cube and the box.

Observations are the 37 of twin_tools.skill, raw, in the base frame. Actions are the 7 of the skill interface, clipped to
[-1, 1]: six relative joint targets (each step moves a target by a * v_max / 50, clipped to the joint limits) and one jaw
value (>= 0 opens, < 0 closes, through the per-solver-step ramp). `advance` applies an action and steps the simulation
without scoring or resetting, so the pick and place environments and the chained evaluator all drive the world the same way.
An episode ends on success (the skill's predicates hold for HOLD_S), after 5 s of policy steps, when the cube is more than
1 m from the base, or when a world's state is not finite; a success is also marked as a time-out so rsl_rl bootstraps its
value instead of treating it as terminal. A world may start with a settle phase (place: the jaws close on the cube, weightless
for the first half): its actions are ignored, its reward is zero, and its steps do not count toward the 5 s.
"""

from __future__ import annotations

import numpy as np
import torch
from tensordict import TensorDict

from rsl_rl.env import VecEnv
from twin_tools.skill import CONTROL_HZ
from twin_tools.task import ACTION_TIMEOUT_S, HOLD_S, TABLE_Z, sample_placements

from . import predicates as P
from .kin import Arm, down_pose, home_pose  # noqa: F401  (home_pose is used here and re-exported)
from .overlap import MAX_DRAWS, Overlap
from .sim import Sim
from .state import View, reset

HOME_NOISE = 0.1          # rad of uniform noise on each arm joint at a pick reset
MAX_CUBE_RANGE = 1.0      # m from the base
LIFT_HEIGHT = 0.04        # m the cube's lowest point must be above the table for `lifted`
DT = 1.0 / CONTROL_HZ
HOLD_STEPS = int(round(HOLD_S * CONTROL_HZ))
EPISODE_STEPS = int(round(ACTION_TIMEOUT_S * CONTROL_HZ))
SETTLE_STEPS = 20         # place: 0.4 s, the jaws close weightless for the first 10 steps, then gravity is on for 10
PICK_WEIGHTS = {"reaching": 1.0, "lifted": 15.0, "holding": 20.0, "action_rate": -1e-4, "joint_vel": -1e-4}
WEIGHTS = PICK_WEIGHTS


class PickEnv(VecEnv):
    skill = "pick"
    settle_floor = 0.0      # m: the jaw target's floor while a settle is weightless (place sets it to the cube's face)

    def __init__(self, num_envs: int, seed: int = 0, device: str = "cuda:0"):
        self.num_envs, self.num_actions, self.device = num_envs, 7, device
        self.max_episode_length = EPISODE_STEPS
        self.cfg = {"skill": self.skill, "num_envs": num_envs, "seed": seed}
        self.arm = Arm()
        self.sim = Sim(num_envs, device=device)
        self.view = View(self.sim, self.arm)
        self.home = torch.tensor(home_pose(self.arm), dtype=torch.float32, device=device)
        self.overlap = Overlap(self.arm, device)
        self.reseed(seed)
        self.episode_length_buf = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.settle_left = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.last_action = torch.zeros(num_envs, 7, device=device)
        self.hold_count = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.out_of_draws, self.total_out_of_draws = 0, 0
        self.handovers = None                    # set to a list to record the joint state at every successful handover
        self.last_success = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self._weightless = torch.zeros(num_envs, dtype=torch.bool, device=device)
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

    def _redraw(self, ids: torch.Tensor, draw, test):
        """Draw k starts, redraw the ones that overlap up to MAX_DRAWS times, count the worlds that ran out of draws."""
        starts = list(draw(len(ids)))
        bad = test(*starts)
        for _ in range(MAX_DRAWS - 1):
            if not bad.any():
                break
            idx = torch.nonzero(bad).flatten()
            new = draw(len(idx))
            for s, n in zip(starts, new):
                s[idx] = n
            bad[idx] = test(*new)
        self.out_of_draws += int(bad.sum())
        self.total_out_of_draws += int(bad.sum())
        return starts

    def _reset(self, ids: torch.Tensor) -> None:
        """Reset worlds into the pick precondition. A start whose arm, cube or box overlap is redrawn."""
        arm_q, cube, box = self._redraw(ids, self._draw, self.overlap)
        reset(self.sim, ids, arm_q, cube, box)
        self._finish_reset(ids, settle=0)

    def _finish_reset(self, ids: torch.Tensor, settle: int) -> None:
        self.episode_length_buf[ids] = 0
        self.settle_left[ids] = settle
        self.last_action[ids] = 0.0
        self.hold_count[ids] = 0

    def get_observations(self) -> TensorDict:
        return TensorDict({"policy": self.view.observations(self.last_action)}, batch_size=[self.num_envs])

    # -- stepping -------------------------------------------------------------------------------------------------------
    def advance(self, actions: torch.Tensor):
        """Apply an action and step the simulation: no scoring, no reset. Returns the effective (clipped) action, the state,
        the predicates, which worlds are finite, and which were settling (their action is replaced by 'hold still, close')."""
        sim = self.sim
        a = torch.nan_to_num(actions.to(self.device).clamp(-1.0, 1.0), nan=0.0)
        settling = self.settle_left > 0
        if settling.any():
            hold = torch.zeros_like(a)
            hold[:, 6] = -1.0
            a = torch.where(settling[:, None], hold, a)
        weightless = self.settle_left > SETTLE_STEPS // 2           # the first half of the settle: gravity off in that world
        if bool(weightless.any() or self._weightless.any()):
            sim.set_world_gravity(weightless)
        self._weightless = weightless
        # weightless, the jaws are commanded only to the cube's face (so each comes to rest before its drive saturates); the full
        # closed command starts once gravity is back on
        sim.jaw_floor[:] = torch.where(weightless, torch.full_like(sim.jaw_floor, self.settle_floor), torch.zeros_like(sim.jaw_floor))
        target = sim.target[sim.arm_idx]
        target = torch.maximum(torch.minimum(target + a[:, :6] * sim.v_max / CONTROL_HZ, sim.upper), sim.lower)
        sim.opening[:] = (a[:, 6] >= 0).float()
        sim.step(target)
        self.episode_length_buf += (~settling).long()
        self.settle_left = (self.settle_left - 1).clamp(min=0)
        v = self.view.read()
        pred = self.view.predicates(v)
        finite = torch.isfinite(sim.joint_q).all(-1) & torch.isfinite(sim.joint_qd).all(-1) & torch.isfinite(v["cube_pos"]).all(-1)
        return a, v, pred, finite, settling

    def _score(self, a, v, pred, finite, settling):
        """(per-step reward terms, success) for the pick skill."""
        sim = self.sim
        d = (v["grasp_pos"] - v["cube_pos"]).norm(dim=-1)
        lowest = P.lowest_point(v["cube_pos"], P.quat_to_matrix(v["cube_quat"]))
        terms = {
            "reaching": 1.0 - torch.tanh(d / 0.1),
            "lifted": ((lowest - TABLE_Z) > LIFT_HEIGHT).float(),
            "holding": pred["holding"].float(),
            "action_rate": ((a - self.last_action) ** 2).sum(-1),
            "joint_vel": (sim.joint_qd[:, :8] ** 2).sum(-1),
        }
        self.hold_count = torch.where(pred["holding"], self.hold_count + 1, torch.zeros_like(self.hold_count))
        return terms, self.hold_count >= HOLD_STEPS, PICK_WEIGHTS

    def step(self, actions: torch.Tensor):
        sim = self.sim
        a, v, pred, finite, settling = self.advance(actions)
        terms, success, weights = self._score(a, v, pred, finite, settling)
        reward = sum(weights[k] * terms[k] for k in weights) * DT
        reward = torch.where(finite & ~settling, reward, torch.zeros_like(reward))
        success = success & ~settling
        self.last_action = a

        timeout = (self.episode_length_buf >= self.max_episode_length) & ~settling
        far = v["cube_pos"].norm(dim=-1) > MAX_CUBE_RANGE
        bad = ~finite
        done = success | timeout | far | bad
        time_outs = (success | timeout) & ~bad          # a success is bootstrapped like a time-out, not treated as terminal

        log = {"/success": success.float().mean(), "/non_finite_worlds": bad.float().sum(), "/cube_out_of_range": far.float().sum()}
        log |= {f"/{k}": terms[k][~settling].mean() if bool((~settling).any()) else terms[k].mean()
                for k in terms if k not in ("action_rate", "joint_vel")}
        ids = torch.nonzero(done).flatten()
        self.last_success = success.clone()
        if self.handovers is not None and success.any():   # the full joint state at each handover, for place's reset bank
            self.handovers.append(sim.joint_q[torch.nonzero(success).flatten()].clone().cpu())
        self.out_of_draws = 0
        if len(ids):
            self._reset(ids)
        log["/resets_out_of_draws"] = torch.tensor(float(self.out_of_draws), device=self.device)
        extras = {"time_outs": time_outs, "log": log}
        return self.get_observations(), reward, done.to(torch.long), extras
