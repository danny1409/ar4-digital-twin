"""Forward and inverse kinematics of the twin's arm, from the kDB's DH rows (twin_tools.dh), in metres and radians.

The grasp frame is the one twin/build.py's gripper has: z points out of the gripper along link 6's z axis, at the
midpoint of the jaws. IK is damped least squares on the pose error, with the joint limits as clips.
"""

from __future__ import annotations

import numpy as np

from twin_tools import dh, kdb
from twin_tools.kdb import si

GRIPPER = "grippers/gripper.md"


def _log(R: np.ndarray) -> np.ndarray:
    """The rotation vector (axis * angle) of R; unlike the skew part alone it does not vanish as the angle nears 180 degrees."""
    cos = np.clip((np.trace(R) - 1.0) / 2.0, -1.0, 1.0)
    angle = np.arccos(cos)
    skew = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    if angle < 1e-6:
        return 0.5 * skew
    if np.pi - angle < 1e-4:                      # about 180 degrees: the axis from the symmetric part
        M = (R + np.eye(3)) / 2.0
        axis = M[:, np.argmax(np.diag(M))]
        return angle * axis / np.linalg.norm(axis)
    return angle * skew / (2.0 * np.sin(angle))


class Arm:
    def __init__(self):
        self.rows = [dh.row(f"joints/j{n}.md") for n in range(1, 7)]
        self.lower = np.array([si(f"joints/j{n}.md", "lower_limit") for n in range(1, 7)])
        self.upper = np.array([si(f"joints/j{n}.md", "upper_limit") for n in range(1, 7)])
        self.velocity = np.array([si(f"joints/j{n}.md", "velocity_limit") for n in range(1, 7)])
        # the grasp frame in link 6's frame: the gripper base's height plus half a jaw's length, along z
        self.grasp_z = si(GRIPPER, "base_size_z") + si(GRIPPER, "jaw1_size_z") / 2

    def fk(self, q) -> np.ndarray:
        """The grasp frame in the world, 4x4."""
        T = dh.frames(self.rows, list(q))[6]
        g = np.eye(4)
        g[2, 3] = self.grasp_z
        return T @ g

    def pose_error(self, q, target: np.ndarray) -> np.ndarray:
        cur = self.fk(q)
        pos = target[:3, 3] - cur[:3, 3]
        R = target[:3, :3] @ cur[:3, :3].T
        return np.concatenate([pos, _log(R)])

    def jacobian(self, q, eps: float = 1e-6) -> np.ndarray:
        base = self.fk(q)
        J = np.zeros((6, 6))
        for i in range(6):
            dq = np.array(q, dtype=float)
            dq[i] += eps
            cur = self.fk(dq)
            J[:3, i] = (cur[:3, 3] - base[:3, 3]) / eps
            J[3:, i] = _log(cur[:3, :3] @ base[:3, :3].T) / eps
        return J

    def ik(self, target: np.ndarray, q0, iterations: int = 200, damping: float = 0.02, tol: float = 1e-4):
        """(q, converged) near q0, clipped to the joint limits. The orientation error is weighted like the position's."""
        q = np.clip(np.array(q0, dtype=float), self.lower, self.upper)
        err = self.pose_error(q, target)
        lam = damping**2
        for _ in range(iterations):
            if np.linalg.norm(err[:3]) < tol and np.linalg.norm(err[3:]) < 1e-3:
                return q, True
            J = self.jacobian(q)
            step = J.T @ np.linalg.solve(J @ J.T + lam * np.eye(6), err)
            cand = np.clip(q + np.clip(step, -0.3, 0.3), self.lower, self.upper)
            cand_err = self.pose_error(cand, target)
            if np.linalg.norm(cand_err) < np.linalg.norm(err):   # a step that helps: accept it and trust the model more
                q, err = cand, cand_err
                lam = max(lam * 0.5, 1e-6)
            else:                                                 # one that does not: damp harder and retry
                lam = min(lam * 4.0, 10.0)
        return q, self.reached(q, target)

    def reached(self, q, target: np.ndarray) -> bool:
        """The pose is at the target: under 1 mm and under 0.5 degrees of true rotation, measured from the trace of
        R_target R_fk^T, which (unlike a sine of the angle) is not fooled by a half turn."""
        cur = self.fk(q)
        R = target[:3, :3] @ cur[:3, :3].T
        angle = np.degrees(np.arccos(np.clip((np.trace(R) - 1.0) / 2.0, -1.0, 1.0)))
        return bool(np.linalg.norm(target[:3, 3] - cur[:3, 3]) < 1e-3 and angle < 0.5)

    def tilt(self, q) -> float:
        """Degrees between the grasp frame's z axis and straight down."""
        return float(np.degrees(np.arccos(np.clip(-self.fk(q)[2, 2], -1.0, 1.0))))


def home_pose(arm: Arm) -> np.ndarray:
    """The pick start: the grasp frame pointing straight down, 0.20 m above the table at (0.30, 0), solved once.
    Of the solutions found, the one nearest a reference elbow-up configuration, and it must be under 1 degree from vertical."""
    reference = np.radians([0, 17, 50, 0, -25, 0])
    rng = np.random.default_rng(0)
    found = []
    for attempt in range(400):
        seed = reference if attempt == 0 else np.clip(reference + rng.normal(0, 0.8, 6), arm.lower, arm.upper)
        # the jaws are symmetric under a half turn about the tool axis, and J6 reaches one of the two yaws, not both
        target = down_pose(0.30, 0.0, 0.20, yaw=0.0 if attempt % 2 == 0 else np.pi)
        q, ok = arm.ik(target, seed, iterations=200)
        if ok:
            found.append(q)
            if len(found) == 8:
                break
    if not found:
        raise RuntimeError("no IK solution for the pick start pose")
    q = min(found, key=lambda s: float(np.abs(s - reference).sum()))
    assert arm.tilt(q) < 1.0, f"the pick start is {arm.tilt(q):.1f} degrees from straight down"
    return q


def down_pose(x: float, y: float, z: float, yaw: float = 0.0) -> np.ndarray:
    """A grasp frame at (x, y, z) with its z axis pointing down and its x axis at yaw about the vertical."""
    c, s = np.cos(yaw), np.sin(yaw)
    T = np.eye(4)
    T[:3, :3] = np.array([[c, s, 0.0], [s, -c, 0.0], [0.0, 0.0, -1.0]])  # x = (c, s, 0), z = (0, 0, -1), y = z cross x
    T[:3, 3] = (x, y, z)
    return T
