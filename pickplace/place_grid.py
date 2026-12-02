"""An inverse-kinematics grid for place's starts: the arm pose that puts the grasp frame, pointing down, at (x, y, height).

Solving IK for every world at every reset is slow, so it is solved once on a coarse grid and interpolated, as the pipeline
guide does, with a row at the floor height (the lowest a held cube's grasp frame can be) so no start is drawn below it.
The yaw is not on the grid: each point is solved with the gripper's x axis pointing radially from the base (yaw = atan2(y, x), the
arm's natural orientation, which a yaw of 0 away from the centre line is not), and J6, whose axis is the tool's (vertical) axis, is
turned afterwards, so the jaws face a pair of the cube's faces.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.place_grid
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from twin_tools import kdb

from .kin import Arm, down_pose

PATH = Path(__file__).parent / "data" / "place_grid.npz"
FLOOR_HEIGHT = 0.0345   # m: the cube's bottom 22 mm up (10 mm for `holding`, 12 mm of sag margin) plus half its edge ... see NOTES
XS = np.round(np.arange(0.24, 0.3601, 0.02), 4)
YS = np.round(np.arange(-0.18, 0.1801, 0.03), 4)
HS = np.array([FLOOR_HEIGHT, 0.05, 0.075, 0.10, 0.125, 0.15, 0.175, 0.20])


BRANCH_TOLERANCE = 0.6   # rad: a solution further than this from every solved neighbour is on another IK branch, and is rejected


def build() -> dict:
    """Solve by height from the top down, and within a height outward from the middle of the workspace, seeding each point from
    the solutions next to it (the point above it first), so the arm stays in one elbow configuration and interpolation is smooth.
    The target is moved from a neighbour's pose to the new one in small steps (path following), because a single jump from a
    neighbour's solution falls into a wrist-flip local minimum (J4 at its limit); a solution is accepted only if it is within
    BRANCH_TOLERANCE of the neighbour it came from."""
    kdb.use(Path(__file__).resolve().parent.parent / "kdb")
    arm = Arm()
    nx, ny, nh = len(XS), len(YS), len(HS)
    q = np.full((nx, ny, nh, 6), np.nan)
    home = np.radians([0, 17, 50, 0, -25, 0])
    order = sorted(((i, j) for i in range(nx) for j in range(ny)), key=lambda p: np.hypot(XS[p[0]] - 0.30, YS[p[1]]))
    rejected = 0

    def target(i, j, k):
        return np.array([XS[i], YS[j], HS[k], np.arctan2(YS[j], XS[i])])

    def follow(q_from, t_from, t_to, steps: int = 6):
        """Move the target from one grid pose to another in small steps, re-solving from the last solution each time, so the arm
        stays on the branch it is on. None if a step does not converge."""
        qq = q_from
        for s in range(1, steps + 1):
            t = t_from + (t_to - t_from) * s / steps
            qq, ok = arm.ik(down_pose(t[0], t[1], t[2], yaw=float(t[3])), qq, iterations=80)
            if not ok:
                return None
        return qq

    for k in range(nh - 1, -1, -1):
        for i, j in order:
            neighbours = []                                # (solution, its target)
            if k + 1 < nh and not np.isnan(q[i, j, k + 1, 0]):
                neighbours.append((q[i, j, k + 1], target(i, j, k + 1)))   # the point above is the best seed
            for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                a, b = i + di, j + dj
                if 0 <= a < nx and 0 <= b < ny and not np.isnan(q[a, b, k, 0]):
                    neighbours.append((q[a, b, k], target(a, b, k)))
            solution = None
            if not neighbours:                             # the first point of the sweep: from the pick home pose
                goal = down_pose(XS[i], YS[j], HS[k], yaw=float(np.arctan2(YS[j], XS[i])))
                rng = np.random.default_rng(0)
                for attempt in range(200):                 # only this one cell uses random seeds; the rest follow it
                    seed = home if attempt == 0 else np.clip(home + rng.normal(0, 0.5, 6) * np.array([0.2, 1, 1, 0.3, 1, 0.3]), arm.lower, arm.upper)
                    sol, ok = arm.ik(goal, seed, iterations=300)
                    if ok and abs(sol[3]) < 1.0:           # not a wrist flip
                        solution = sol
                        break
            for qn, tn in neighbours:
                sol = follow(qn, tn, target(i, j, k))
                if sol is None:
                    continue
                if np.abs(sol - qn).max() <= BRANCH_TOLERANCE:
                    solution = sol
                    break
                rejected += 1
            if solution is not None:
                q[i, j, k] = solution
        print(f"  h = {HS[k]:.4f} done: {int((~np.isnan(q[:, :, k, 0])).sum())}/{nx * ny} solved", flush=True)
    ok = ~np.isnan(q[..., 0])
    print(f"grid {q.shape[:3]}: {int(ok.sum())}/{ok.size} poses solved; {rejected} converged solutions rejected as another branch", flush=True)
    return {"xs": XS, "ys": YS, "hs": HS, "q": q}


class GridIK:
    """Trilinear interpolation of the grid; NaN where a corner is unsolved."""

    def __init__(self, device: str, path: Path = PATH):
        data = np.load(path)
        self.xs, self.ys, self.hs = (torch.tensor(data[k], dtype=torch.float32, device=device) for k in ("xs", "ys", "hs"))
        self.q = torch.tensor(data["q"], dtype=torch.float32, device=device)

    def _axis(self, axis: torch.Tensor, v: torch.Tensor):
        v = torch.maximum(torch.minimum(v, axis[-1] - 1e-6), axis[0])
        i = torch.searchsorted(axis, v, right=True).clamp(1, len(axis) - 1) - 1
        t = (v - axis[i]) / (axis[i + 1] - axis[i])
        return i, t

    def __call__(self, x: torch.Tensor, y: torch.Tensor, h: torch.Tensor) -> torch.Tensor:
        ix, tx = self._axis(self.xs, x)
        iy, ty = self._axis(self.ys, y)
        ih, th = self._axis(self.hs, h)
        out = torch.zeros(len(x), 6, device=x.device)
        for dx, wx in ((0, 1 - tx), (1, tx)):
            for dy, wy in ((0, 1 - ty), (1, ty)):
                for dh, wh in ((0, 1 - th), (1, th)):
                    out = out + (wx * wy * wh).unsqueeze(-1) * self.q[ix + dx, iy + dy, ih + dh]
        return out


if __name__ == "__main__":
    PATH.parent.mkdir(exist_ok=True)
    np.savez(PATH, **build())
    print("saved", PATH)
