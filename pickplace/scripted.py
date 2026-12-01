"""A scripted IK controller for pick and place, run through the same environment, predicates and judge as the learned
skills. If it cannot pick the cube, no learned policy will: the cause would be the environment, the predicates or the
gains. It commands the same relative joint targets a skill does (each step moves a target by at most v_max / 50).

A world's plan is a list of segments: (grasp frame pose, jaws open or closed, control steps). Each segment is a straight
line in Cartesian space, solved as a chain of IK solutions that start from the previous one, so the joints move smoothly.
"""

from __future__ import annotations

import numpy as np
import torch

from twin_tools.skill import CONTROL_HZ
from twin_tools.task import BOX_WALL_HEIGHT, CUBE_EDGE, TABLE_Z

from .kin import Arm, down_pose

HOVER = 0.10            # m, the grasp frame's height when moving over the table
GRASP_Z = 0.0175        # m, the grasp frame's height at the cube: a jaw's tip is 15.7 mm below it, so 1.8 mm above the table.
# 20 mm gave 69.5% pick-and-place on 256 episodes, 17.5 mm and 16.5 mm both 84.4%: the cube sits nearer the jaw's middle.
PLACE_Z = 0.075         # m, the grasp frame's height when releasing over the box (the cube's bottom is then below the rim)
SETTLE_STEPS = 30       # control steps a closing or opening takes to finish, 0.6 s


def _wrap(a: float) -> float:
    return (a + np.pi) % (2 * np.pi) - np.pi


class Plan:
    """Joint waypoints for a list of Cartesian segments, solved once per world."""

    def __init__(self, arm: Arm):
        self.arm = arm
        self.rng = np.random.default_rng(0)

    def solve(self, pose, q0):
        q, ok = self.arm.ik(pose, q0, iterations=150)
        if ok:
            return q
        for _ in range(8):
            q, ok = self.arm.ik(pose, self.rng.uniform(self.arm.lower, self.arm.upper), iterations=150)
            if ok:
                return q
        return None

    def line(self, q0, start: np.ndarray, goal: np.ndarray, yaw: float, pieces: int = 4):
        """Joint waypoints along the straight line from start to goal (xyz) with the grasp frame down at yaw."""
        out, q = [], np.array(q0, dtype=float)
        for k in range(1, pieces + 1):
            p = start + (goal - start) * k / pieces
            q = self.solve(down_pose(p[0], p[1], p[2], yaw), q)
            if q is None:
                return None
            out.append(q)
        return out

    def steps(self, q_prev, q, minimum: int = 6) -> int:
        """Control steps to move between two joint vectors at the joints' velocity limits, with a margin for tracking lag."""
        travel = np.abs(np.asarray(q) - np.asarray(q_prev)) / (self.arm.velocity / CONTROL_HZ)
        return max(minimum, int(np.ceil(2.0 * travel.max())) + 6)  # a min-jerk move peaks at 1.875x its average speed

    def best_yaw(self, q0, xy, cube_yaw: float):
        """Of the four yaws that straddle the cube, the one reachable with the least wrist travel."""
        best = None
        for k in range(4):
            yaw = cube_yaw + k * np.pi / 2
            q = self.solve(down_pose(xy[0], xy[1], HOVER, yaw), q0)
            if q is not None:
                cost = abs(q[5] - q0[5]) + abs(q[0] - q0[0])
                if best is None or cost < best[0]:
                    best = (cost, yaw, q)
        return None if best is None else (best[1], best[2])


def pick_plan(plan: Plan, q0, cube_xyz_yaw):
    """[(q waypoint, jaws open?, steps)] for hover, descend, close, lift; None if unreachable."""
    cx, cy, cyaw = cube_xyz_yaw
    found = plan.best_yaw(q0, (cx, cy), cyaw)
    if found is None:
        return None
    yaw, q_hover = found
    down = plan.line(q_hover, np.array([cx, cy, HOVER]), np.array([cx, cy, GRASP_Z]), yaw)
    up = plan.line(down[-1], np.array([cx, cy, GRASP_Z]), np.array([cx, cy, HOVER]), yaw) if down else None
    if down is None or up is None:
        return None
    segments, prev = [], np.asarray(q0)
    for q, opening in [(q_hover, 1)] + [(q, 1) for q in down]:
        segments.append((q, opening, plan.steps(prev, q)))
        prev = q
    segments.append((down[-1], 0, SETTLE_STEPS))
    for q in up:
        segments.append((q, 0, plan.steps(prev, q, 10)))
        prev = q
    return segments, yaw


def place_plan(plan: Plan, q_start, grasp_xy, box_xy, hold_yaw: float):
    """[(q waypoint, jaws open?, steps)] for carry over the box, lower, release, retreat."""
    bx, by = box_xy
    over = plan.line(q_start, np.array([grasp_xy[0], grasp_xy[1], HOVER]), np.array([bx, by, HOVER]), hold_yaw, pieces=6)
    lower = plan.line(over[-1], np.array([bx, by, HOVER]), np.array([bx, by, PLACE_Z]), hold_yaw) if over else None
    if over is None or lower is None:
        return None
    back = plan.line(lower[-1], np.array([bx, by, PLACE_Z]), np.array([bx, by, HOVER]), hold_yaw)
    if back is None:
        return None
    segments, prev = [], np.asarray(q_start)
    for q in over + lower:
        segments.append((q, 0, plan.steps(prev, q, 12)))
        prev = q
    segments.append((lower[-1], 1, SETTLE_STEPS))
    for q in back:
        segments.append((q, 1, plan.steps(prev, q, 8)))
        prev = q
    return segments


def run_segments(sim, view, plans: list, hold_check=None):
    """Execute each world's segment list in lockstep; returns per-step predicate traces. A world with no plan holds still."""
    n = sim.n
    longest = max((sum(s for _, _, s in p) for p in plans if p), default=0)
    start = sim.target[sim.arm_idx].cpu().numpy()
    schedule = []
    for w, p in enumerate(plans):
        steps, q_prev = [], start[w]
        for q, opening, count in (p or []):
            for k in range(1, count + 1):  # a minimum-jerk move: smooth in position, velocity and acceleration
                s = k / count
                blend = 10 * s**3 - 15 * s**4 + 6 * s**5
                steps.append((q_prev + (np.asarray(q) - q_prev) * blend, opening))
            q_prev = np.asarray(q)
        steps += [(steps[-1][0], steps[-1][1])] * (longest - len(steps)) if steps else []
        schedule.append(steps)
    trace = []
    step_limit = sim.v_max / CONTROL_HZ
    for t in range(longest):
        goal = torch.stack([torch.tensor(s[t][0] if s else np.zeros(6), dtype=torch.float32, device=sim.device)
                            for s in schedule])
        sim.opening[:] = torch.tensor([float(s[t][1]) if s else 1.0 for s in schedule], device=sim.device)
        target = sim.target[sim.arm_idx]
        target = torch.maximum(torch.minimum(target + (goal - target).clamp(-step_limit, step_limit), sim.upper), sim.lower)
        sim.step(target)
        if hold_check is not None:
            trace.append(hold_check())
    return trace
