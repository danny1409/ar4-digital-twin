"""The motor documents: what the agent is asked to draw comes from the Motor pages, and the drift check reports a document that no
longer matches the kDB values twin/build.py uses."""

import importlib.util
import math
import zipfile
from pathlib import Path

import pytest

from twinagent import motor_cad

REPO = Path(__file__).resolve().parents[2]
KDB = REPO / "kdb"
needs_kdb = pytest.mark.skipif(not (KDB / "motors" / "j3.md").is_file() or
                                "shaft_diameter" not in (KDB / "motors" / "j3.md").read_text(), reason="needs the project's kDB")


def check_module():
    spec = importlib.util.spec_from_file_location("motor_cad_check", REPO / "scripts" / "motor_cad_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@needs_kdb
@pytest.mark.parametrize("joint, names, frame, length, z_lo, z_hi", [
    # the body is flush to the +z face of the twin's box (z = envelope/2), the shaft leaves it
    ("j1", ["motor", "gearbox", "shaft"], 42, 99.5, 49.75 - 39 - 56, 49.75 + 21.5),
    ("j2", ["motor", "gearbox", "shaft"], 57, 128, 64 - 55 - 73, 64 + 35),
    ("j3", ["motor", "gearbox", "shaft"], 42, 106, 53 - 39 - 67, 53 + 21.5),
    ("j4", ["motor", "gearbox", "shaft"], 28, 99, 49.5 - 51 - 41.5, 49.5 + 20),
    ("j5", ["body", "lead_screw", "rear_shaft"], 42, 48, -24 - 13, 24 + 200),  # the lead screw, and the rear shaft behind the body
    ("j6", ["motor", "gearbox", "shaft"], 35, 77.5, 38.75 - 28 - 49.5, 38.75 + 20),
])
def test_parts_from_the_page(joint, names, frame, length, z_lo, z_hi):
    p = motor_cad.plan(REPO, KDB, joint)
    assert [s["name"] for s in p["parts"]] == names
    assert p["lo"] == pytest.approx([-frame / 2, -frame / 2, z_lo]) and p["hi"] == pytest.approx([frame / 2, frame / 2, z_hi])
    boxes = [s for s in p["parts"] if s["kind"] == "box"]
    for a, b in zip(boxes, boxes[1:]):
        assert a["z0"] + a["h"] == pytest.approx(b["z0"])                          # the box parts touch
    assert boxes[-1]["z0"] + boxes[-1]["h"] == pytest.approx(length / 2)            # the body ends at the twin box's +z face
    shaft = next(s for s in p["parts"] if s["kind"] == "cylinder")                  # the output: a shaft, or J5's lead screw
    assert shaft["z0"] == pytest.approx(length / 2) and shaft["d"] > 0 and shaft["d_expr"] == "kDB.shaft_diameter"
    want = sum(frame ** 2 * s["h"] for s in boxes) + sum(math.pi / 4 * s["d"] ** 2 * s["h"] for s in p["parts"] if s["kind"] == "cylinder")
    assert p["volume"] == pytest.approx(want)


@needs_kdb
@pytest.mark.parametrize("joint, d, length", [("j1", 8, 21.5), ("j2", 14, 35), ("j3", 8, 21.5), ("j4", 7, 20), ("j5", 8, 200), ("j6", 8, 20)])
def test_shaft_sizes_are_the_pages(joint, d, length):
    shaft = next(s for s in motor_cad.plan(REPO, KDB, joint)["parts"] if s["kind"] == "cylinder")
    assert shaft["d"] == pytest.approx(d) and shaft["h"] == pytest.approx(length)


@needs_kdb
def test_j5_output_is_called_the_lead_screw_and_only_j5():
    c = check_module()
    assert c.is_lead_screw(KDB, 5) and not any(c.is_lead_screw(KDB, n) for n in (1, 2, 3, 4, 6))
    text = motor_cad.task(REPO, KDB, "j5")
    assert "lead screw" in text and "lead_screw" in text and "not a plain shaft" in text
    assert "lead screw" not in motor_cad.task(REPO, KDB, "j3")


@needs_kdb
def test_the_task_names_the_rows_and_the_shaft():
    text = motor_cad.task(REPO, KDB, "j1")
    for row in ("frame_size", "envelope_length", "motor_length", "gearbox_length", "shaft_diameter", "shaft_length"):
        assert f"/motors/j1.md#{row}" in text
    assert "shaft: a circle on the z axis, diameter `kDB.shaft_diameter` (= 8 mm)" in text and "output_end" not in text
    j5 = motor_cad.task(REPO, KDB, "j5")
    assert "rear_shaft_diameter" in j5 and "gearbox_length" not in j5 and "(= 200" in j5


# -- a page with no shaft keeps the labelled output-end block; the plan is a function of the page's quantities -----------------
def test_a_page_without_a_shaft_gets_the_output_end_block():
    c = check_module()
    v = {"frame_size": 42, "envelope_length": 99.5, "motor_length": 39, "gearbox_length": 56}
    parts = c.plan(v)
    assert [p["name"] for p in parts] == ["motor", "gearbox", "output_end"]
    assert parts[2]["h"] == pytest.approx(4.5) and parts[2]["h_expr"] == "kDB.envelope_length - kDB.motor_length - kDB.gearbox_length"
    lo, hi, volume = c.expected_solid(v)
    assert lo == pytest.approx([-21, -21, -49.75]) and hi == pytest.approx([21, 21, 49.75]) and volume == pytest.approx(42 * 42 * 99.5)
    assert c.rows_needed(v) == ["frame_size", "envelope_length", "motor_length", "gearbox_length"]
    assert [p["name"] for p in c.plan({"frame_size": 42, "envelope_length": 48})] == ["body"]


# -- the drift check, on small documents built here ------------------------------------------------------------------------
def document(rows, constraints=(), exprs=(), pad_expr="kDB.envelope_length", offset_z=0.0, offset_expr=None, pad="Pad_lead_screw"):
    """A Document.xml with a kDB sheet and one sketch and pad, as FreeCAD writes them (only what the check reads)."""
    cells = "".join(f'<Cell address="A{i}" content="&apos;{ref}"/><Cell address="B{i}" content="{val}" alias="{alias}"/>'
                    f'<Cell address="C{i}" content="&apos;mm"/>' for i, (ref, val, alias) in enumerate(rows, 1))
    cons = "".join(f'<Constrain Name="{n}" Type="{t}" Value="{v}" IsDriving="1"/>' for n, t, v in constraints)
    all_exprs = list(exprs) + ([(".AttachmentOffset.Base.z", offset_expr)] if offset_expr else [])
    ee = "".join(f'<Expression path="{p}" expression="{e}"/>' for p, e in all_exprs)
    pad_ee = f'<Expression path="Length" expression="{pad_expr}"/>' if pad_expr else ""
    return f"""<Document><Objects Count="3"><Object type="Spreadsheet::Sheet" name="kDB"/>
<Object type="Sketcher::SketchObject" name="Sketch"/><Object type="PartDesign::Pad" name="{pad}"/></Objects>
<ObjectData Count="3">
<Object name="kDB"><Properties Count="2"><Property name="Label"><String value="kDB"/></Property>
<Property name="cells"><Cells Count="{3 * len(rows)}">{cells}</Cells></Property></Properties></Object>
<Object name="Sketch"><Properties Count="3"><Property name="ExpressionEngine"><ExpressionEngine count="1">{ee}</ExpressionEngine></Property>
<Property name="Constraints"><ConstraintList count="1">{cons}</ConstraintList></Property>
<Property name="AttachmentOffset"><PropertyPlacement Px="0" Py="0" Pz="{offset_z}" Q0="0" Q1="0" Q2="0" Q3="1"/></Property></Properties></Object>
<Object name="{pad}"><Properties Count="1"><Property name="ExpressionEngine"><ExpressionEngine count="1">{pad_ee}</ExpressionEngine></Property></Properties></Object>
</ObjectData></Document>"""


def write(tmp_path, xml, name="j5.FCStd"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Document.xml", xml)
    return path


# J5's page: the rows its parts need (a box, the lead screw and the rear shaft)
GOOD_ROWS = [(f"/motors/j5.md#{q}", v, q) for q, v in (("frame_size", 42), ("envelope_length", 48), ("motor_length", 48),
                                                       ("shaft_diameter", 8), ("shaft_length", 200), ("rear_shaft_diameter", 5),
                                                       ("rear_shaft_length", 13))]
GOOD_CONS = [("width", 7, 42), ("depth", 8, 42)]
GOOD_EXPRS = [(".Constraints.width", "kDB.frame_size"), (".Constraints.depth", "kDB.frame_size")]
OFFSET = "kDB.envelope_length / 2 - kDB.motor_length"


@needs_kdb
def test_a_bound_document_passes(tmp_path):
    xml = document(GOOD_ROWS, GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=OFFSET)
    assert check_module().check_document(write(tmp_path, xml), KDB, 5) == []


@needs_kdb
def test_a_lead_screw_motor_document_must_call_it_the_lead_screw(tmp_path):
    xml = document(GOOD_ROWS, GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=OFFSET, pad="Pad_shaft")
    found = check_module().check_document(write(tmp_path, xml), KDB, 5)
    assert [f["rule"] for f in found] == ["motor-cad.name"] and "Pad_lead_screw" in found[0]["message"]


@needs_kdb
def test_a_changed_value_is_drift(tmp_path):
    rows = [r if r[2] != "shaft_length" else (r[0], 199, r[2]) for r in GOOD_ROWS]          # the kDB says 200
    xml = document(rows, GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=OFFSET)
    found = check_module().check_document(write(tmp_path, xml), KDB, 5)
    assert [f["rule"] for f in found] == ["motor-cad.drift"] and "199 mm in the document but 200 mm in the kDB" in found[0]["message"]


@needs_kdb
def test_a_typed_number_is_reported(tmp_path):
    xml = document(GOOD_ROWS, GOOD_CONS, GOOD_EXPRS[:1], pad_expr=None, offset_z=-24, offset_expr=OFFSET)
    rules = [(f["rule"], f["message"]) for f in check_module().check_document(write(tmp_path, xml), KDB, 5)]
    assert any("depth" in m and "typed number" in m for _, m in rules) and any("pad length" in m for _, m in rules)
    assert all(r == "motor-cad.typed" for r, _ in rules)
    xml = document(GOOD_ROWS, GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=None)      # a sketch offset with no expression
    assert any("offset along z" in f["message"] for f in check_module().check_document(write(tmp_path, xml), KDB, 5))


@needs_kdb
def test_a_missing_or_foreign_row_is_reported(tmp_path):
    xml = document([r for r in GOOD_ROWS if r[2] != "shaft_diameter"], GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=OFFSET)
    found = check_module().check_document(write(tmp_path, xml), KDB, 5)
    assert any(f["rule"] == "motor-cad.unused" and "shaft_diameter" in f["message"] for f in found)
    xml = document(GOOD_ROWS + [("/motors/j3.md#frame_size", 42, "other")], GOOD_CONS, GOOD_EXPRS, offset_z=-24, offset_expr=OFFSET)
    assert any(f["rule"] == "motor-cad.foreign" for f in check_module().check_document(write(tmp_path, xml), KDB, 5))


def test_a_document_without_the_sheet(tmp_path):
    path = write(tmp_path, "<Document><Objects Count='0'></Objects><ObjectData Count='0'></ObjectData></Document>")
    assert [f["rule"] for f in check_module().check_document(path, KDB, 5)] == ["motor-cad.no-sheet"]
