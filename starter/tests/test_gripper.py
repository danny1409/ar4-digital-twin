import csv

import pytest
from kdb_tools.validate import validate

from twinagent import gripper, gripper_measure, ingest


def test_the_csv_has_one_row_per_quantity_with_its_provenance(tmp_path):
    rows = [gripper_measure._row("gripper_pinion_teeth", 18, "1", "AR4_SG1_gear.STEP", "gear", "count")]
    gripper_measure.write_csv(rows, tmp_path / "m.csv")
    read = list(csv.reader(open(tmp_path / "m.csv", encoding="utf-8")))
    assert read[0] == gripper_measure.HEADER and read[1][:3] == ["gripper_pinion_teeth", "18", "1"]
    assert read[1][5] == gripper_measure.ZIP_COMMIT and len(gripper_measure.ZIP_SHA256) == 64


def test_pitch_radius_of_a_spur_gear():
    # module 1.0541, 18 teeth: tip diameter m(N+2) = 21.082, pitch diameter m N = 18.974
    assert gripper_measure.pitch_radius(10.541, 18) == pytest.approx(9.4869, abs=1e-3)


def put_gripper(root, **extra):
    src = [{"id": "s", "resource": "/d.csv", "cell": "B1", "value": "1"}]
    cite = lambda v, u: {"value": v, "unit": u, "source": "s"}
    quantities = {"pinion_teeth": cite(18, "1"), "pinion_tip_radius": cite(10.541, "mm"), "jaw_travel": cite(0.014, "m"),
                  "servo_stall_torque": cite(24.5, "kg cm"), "servo_time_per_60deg": cite(0.16, "s")} | extra
    ingest._write(root / "grippers/gripper.md", {"type": "Gripper", "title": "gripper", "sources": src, "quantities": quantities}, "# g\n")
    ingest._write(root / "materials/petg.md", {"type": "Material", "title": "PETG", "sources": src,
                                               "quantities": {"density": cite(1.27, "g/cm^3")}}, "# m\n")


def test_force_speed_and_stroke_are_formulas_the_checker_recomputes(tmp_path):
    root = tmp_path / "kdb"
    put_gripper(root)
    assert gripper.derive_gripper(root) == ["grippers/gripper.md"]
    fm, _ = ingest._read(root / "grippers/gripper.md")
    q = fm["quantities"]
    assert q["pinion_pitch_radius"]["value"] == pytest.approx(9.4869, abs=1e-3)
    assert q["jaw_stroke"]["value"] == pytest.approx(14.0) and q["jaw_stroke"]["unit"] == "mm"   # per jaw
    assert q["jaw_force"]["value"] == pytest.approx(24.5 * 0.0980665 / (2 * 0.0094869), rel=1e-3) and q["jaw_force"]["unit"] == "N"
    assert q["jaw_speed"]["value"] == pytest.approx(60 * 0.0174532925 / 0.16 * 9.4869, rel=1e-3) and q["jaw_speed"]["unit"] == "mm/s"
    assert fm["material"] == "/materials/petg.md"
    assert not [f for f in validate(root).findings if f.rule in ("ar4.formula", "ar4.quantity", "ar4.link")]


def test_missing_inputs_are_named_and_nothing_changes(tmp_path):
    root = tmp_path / "kdb"
    put_gripper(root)
    ingest._write(root / "grippers/gripper.md", {"type": "Gripper", "title": "gripper", "sources": [], "quantities": {}}, "# g\n")
    before = (root / "grippers/gripper.md").read_text()
    with pytest.raises(ValueError, match="no servo_stall_torque"):
        gripper.derive_gripper(root)
    assert (root / "grippers/gripper.md").read_text() == before
