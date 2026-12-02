"""The arm's IK must not report a pose that is a half turn from the target (the sine of the angle is zero there)."""

from pathlib import Path

import numpy as np
import pytest

from pickplace.kin import Arm, down_pose, home_pose
from twin_tools import kdb


@pytest.fixture(scope="module")
def arm():
    kdb.use(Path(__file__).parent.parent / "kdb")      # the real bundle: these are properties of the twin's arm
    kdb.clear()
    yield Arm()
    kdb.use(None)


def test_half_turn_is_not_a_solution(arm):
    """[0, 17, 50.6, 0, -25.6, 0] reaches (0.30, 0, 0.20) but with the tool tilted 48 degrees: a half turn from straight down."""
    q = np.radians([0, 17, 50.6, 0, -25.6, 0])
    target = down_pose(0.30, 0.0, 0.20)
    assert np.linalg.norm(arm.fk(q)[:3, 3] - target[:3, 3]) < 1e-3
    assert arm.tilt(q) > 40
    assert not arm.reached(q, target)


def test_ik_reaches_straight_down(arm):
    """Yaw 0 needs J6 near -180 degrees here, outside its limit; the jaws are symmetric, so yaw pi is the same grasp and is reachable."""
    target = down_pose(0.30, 0.0, 0.20, yaw=np.pi)
    q, ok = arm.ik(target, np.radians([0, 19, 33, 0, 38, 0]), iterations=300)
    assert ok
    assert arm.tilt(q) < 0.5
    assert arm.reached(q, target)


def test_home_pose_points_down(arm):
    q = home_pose(arm)
    assert arm.tilt(q) < 1.0
    assert np.linalg.norm(arm.fk(q)[:3, 3] - np.array([0.30, 0.0, 0.20])) < 1e-3
