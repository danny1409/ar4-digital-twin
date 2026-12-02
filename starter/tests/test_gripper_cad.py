"""The gripper parts' expected boxes come from the Gripper page, with the base on the origin and the jaws closed on it."""

from pathlib import Path

import pytest

from twinagent import gripper_cad

KDB = Path(__file__).resolve().parents[2] / "kdb"


@pytest.mark.skipif(not (KDB / "grippers" / "gripper.md").is_file(), reason="needs the project's kDB")
def test_boxes_from_the_page():
    base = gripper_cad.expected_box(KDB, "base")
    jaw1 = gripper_cad.expected_box(KDB, "jaw1")
    jaw2 = gripper_cad.expected_box(KDB, "jaw2")
    assert base == ([-30.0, -18.9, 0.0], [30.0, 18.9, 26.4])
    assert jaw1[0] == pytest.approx([0.0, -17.15, 26.4]) and jaw1[1] == pytest.approx([30.86, 17.15, 57.75])
    assert jaw2[0] == pytest.approx([-30.86, -15.75, 26.4]) and jaw2[1] == pytest.approx([0.0, 15.75, 57.75])
    assert gripper_cad.rows("jaw2") == ["jaw2_size_x", "jaw2_size_y", "jaw2_size_z", "base_size_z"]
    assert "(0.000, -17.150, 26.400) to (30.860, 17.150, 57.750)" in gripper_cad.placement(KDB, "jaw1")
