import pytest
from kdb_tools.validate import validate

from twinagent import ingest, links, pages


def test_parse_pages():
    assert pages.parse_pages("30-32,40") == [30, 31, 32, 40]
    assert pages.parse_pages("5,3-4,4") == [3, 4, 5]
    for bad in ("", "0", "5-3", "x-y"):
        with pytest.raises(ValueError):
            pages.parse_pages(bad)


def test_pdf_chunks_in_reads_only_the_given_pages(tmp_path):
    from reportlab.pdfgen import canvas

    pdf = tmp_path / "m.pdf"
    c = canvas.Canvas(str(pdf))
    for n in range(1, 8):
        c.drawString(72, 700, f"text of page {n}")
        c.showPage()
    c.save()
    got = list(pages.pdf_chunks_in(pdf, [2, 3, 4, 7], per_chunk=3))
    assert [ch.pages for ch, _ in got] == [[2, 3, 4], [7]]
    assert "=== page 7 ===\ntext of page 7" in got[1][1] and "page 5" not in got[0][1] + got[1][1]
    with pytest.raises(ValueError, match="no page 9"):
        list(pages.pdf_chunks_in(pdf, [9]))


def put(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_links_connect_joints_and_pass_the_profile(tmp_path):
    root = tmp_path / "kdb"
    put(root, "materials/al.md", "---\ntype: Material\ntitle: Aluminium\n---\n\nx\n")
    with pytest.raises(ValueError, match="not a Material page"):
        links.write_links(root, "materials/missing.md")
    ingest._write(root / "joints/j2.md", {"type": "Joint", "title": "J2", "quantities": {}, "sources": []}, "# J2\n")
    written = links.write_links(root, "/materials/al.md")
    assert "links/link-6.md" in written and "joints/j2.md" in written and "joints/j1.md" not in written
    fm, _ = ingest._read(root / "joints/j2.md")
    assert fm["parent"] == "/links/link-1.md" and fm["child"] == "/links/link-2.md"
    findings = [f for f in validate(root).findings if f.rule == "ar4.link" or "parent" in f.message or "child" in f.message]
    assert not findings, findings


def test_the_commands(tmp_path, monkeypatch, capsys):
    from twinagent import cli
    from reportlab.pdfgen import canvas

    (tmp_path / "kdb.toml").write_text('base_url = "http://localhost:1/v1"\nmodel = "m"\n')
    seen = []
    monkeypatch.setattr(ingest, "extraction_agent", lambda *a, **k: type("A", (), {
        "run_sync": lambda self, prompt, deps, **k: seen.append(deps.pages) or type("R", (), {"output": ingest.Found()})()})())
    pdf = tmp_path / "m.pdf"
    c = canvas.Canvas(str(pdf))
    for n in range(1, 6):
        c.drawString(72, 700, f"page {n}")
        c.showPage()
    c.save()
    base = ["--config", str(tmp_path / "kdb.toml"), "--kdb", str(tmp_path / "kdb")]
    assert cli.main(base + ["ingest", str(pdf), "--pages", "2-4"]) == 0
    assert seen == [[2, 3, 4]]
    assert cli.main(base + ["ingest", str(pdf), "--pages", "9"]) == 1
    assert cli.main(base + ["links", "--material", "materials/none.md"]) == 1
    assert "not a Material page" in capsys.readouterr().err



def test_cell_ranges(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A4"], ws["A5"], ws["B5"], ws["A12"], ws["E12"], ws["E13"], ws["F12"] = "J1 ( -170 / 170 )", "J2", 7, "joint", 64.2, 305, 999
    wb.create_sheet("Other")["A1"] = 5
    path = tmp_path / "dh.xlsx"
    wb.save(path)
    got = pages.parse_cells("Sheet1!A4:A5, Sheet1!A12:E13")
    assert got == {"Sheet1": [(4, 1, 5, 1), (12, 1, 13, 5)]}
    chunks = list(pages.sheet_chunks_in(path, got))
    assert [c.sheet for c, _ in chunks] == ["Sheet1"]  # Other has no range, so it is skipped
    prompt = chunks[0][1]
    assert "A4: J1 ( -170 / 170 )" in prompt and "E12: 64.2" in prompt and "E13: 305" in prompt
    assert "B5" not in prompt and "F12" not in prompt and "999" not in prompt
    for bad in ("!A4:A9", "Sheet1!A9:A4", "Sheet1!4A", ""):
        with pytest.raises(ValueError):
            pages.parse_cells(bad)
    with pytest.raises(ValueError, match="no sheet 'Nope'"):
        list(pages.sheet_chunks_in(path, {"Nope": [(1, 1, 1, 1)]}))


def test_theta_offsets_come_from_theta_minus_the_example_pose(tmp_path):
    import math

    from twinagent import dh

    root = tmp_path / "kdb"
    theta = [0, -math.pi / 2, math.pi, 0, math.pi / 2, 0]   # the workbook's cached Theta column
    q = [0, 0, 0, 0, math.pi / 2, 0]                         # its example pose: J5 sits at 90 degrees
    for n in range(1, 7):
        ingest._write(root / f"joints/j{n}.md", {
            "type": "Joint", "title": f"J{n}", "sources": [{"id": "s", "resource": "/d.xlsx", "cell": "B1", "value": "1"}],
            "quantities": {"dh_theta": {"value": theta[n - 1], "unit": "rad", "source": "s"},
                           "example_q": {"value": q[n - 1], "unit": "rad", "source": "s"},
                           "dh_theta_offset": {"value": theta[n - 1], "unit": "rad", "source": "s"}}}, "# J\n")
    assert len(dh.derive_theta_offsets(root)) == 6
    got = {n: ingest._read(root / f"joints/j{n}.md")[0]["quantities"]["dh_theta_offset"] for n in range(1, 7)}
    assert got[5]["value"] == 0 and "formula" in got[5] and "source" not in got[5]   # the wrong 1.5708 is gone
    assert got[2]["value"] == pytest.approx(-math.pi / 2) and got[3]["value"] == pytest.approx(math.pi)
    errs = [f for f in validate(root).findings if f.rule == "ar4.formula"]
    assert not errs, errs                                    # the checker recomputes every formula and agrees
    ingest._write(root / "joints/j4.md", {"type": "Joint", "title": "J4", "quantities": {}, "sources": []}, "# J4\n")
    with pytest.raises(ValueError, match="j4.md lacks dh_theta, example_q"):
        dh.derive_theta_offsets(root)


def test_joint_ranges_are_parsed_and_cited_with_the_cells_own_text(tmp_path):
    import openpyxl
    from kdb_tools.ground import ground

    from twinagent import limits

    kdb = tmp_path / "kdb"
    (kdb / "documents").mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    for i, text in enumerate(["J1  *  ( -170 / 170 )", "J2 * ( -42  /  90 )", "J3 * ( -89  / 52 )"], start=4):
        ws[f"A{i}"] = text
    wb.save(kdb / "documents" / "dh.xlsx")
    limits.write_ranges(kdb, kdb / "documents" / "dh.xlsx", "Sheet1", "A4", "A6")
    fm, _ = ingest._read(kdb / "joints" / "j2.md")
    assert fm["quantities"]["lower_limit"]["value"] == -42 and fm["quantities"]["upper_limit"]["value"] == 90
    assert fm["sources"][0]["value"] == "J2 * ( -42  /  90 )"   # the cell's own text, spacing kept
    assert ground(kdb).errors == 0
    assert ingest._read(kdb / "joints" / "j3.md")[0]["quantities"]["lower_limit"]["value"] == -89
    with pytest.raises(ValueError, match="not a joint range"):
        limits.read_ranges(kdb / "documents" / "dh.xlsx", "Sheet1", "A4", "A7")


def test_a_csv_range_has_no_sheet_name(tmp_path):
    csv = tmp_path / "driver-values.csv"
    csv.write_text("name,value,unit\nj1_velocity_limit,60,deg/s\nj2_velocity_limit,60,deg/s\nnote,999,x\n")
    got = pages.parse_cells("B2:B3")
    assert got == {"": [(2, 2, 3, 2)]}
    (chunk, prompt), = list(pages.sheet_chunks_in(csv, got))
    assert chunk.sheet is None and prompt.startswith("=== driver-values.csv ===")
    assert "B2: 60" in prompt and "B3: 60" in prompt and "999" not in prompt and "A2" not in prompt
    with pytest.raises(ValueError, match="no sheet 'Nope'"):
        list(pages.sheet_chunks_in(csv, {"Nope": [(1, 1, 1, 1)]}))


def _effort_kdb(root):
    """Made-up numbers in the shape of the datasheets: this tests the arithmetic, it is not the AR4's data."""
    def page(rel, kind, quantities):
        ingest._write(root / rel, {"type": kind, "title": rel, "sources": [{"id": "s", "resource": "/d.xlsx", "cell": "B1", "value": "1"}],
                                   "quantities": {k: {"value": v, "unit": u, "source": "s"} for k, (v, u) in quantities.items()}}, "# x\n")
    page("joints/j3.md", "Joint", {"total_reduction": (50, "1")})
    page("motors/j3.md", "Motor", {"holding_torque": (39, "N cm")})
    page("gearboxes/j3.md", "Gearbox", {"ratio": (50, "1"), "efficiency": (0.94, "1"), "max_torque": (10, "N m")})
    page("joints/j1.md", "Joint", {"total_reduction": (40, "1")})          # a 4x belt after a 10:1 gearbox
    page("motors/j1.md", "Motor", {"holding_torque": (0.39, "N m")})
    page("gearboxes/j1.md", "Gearbox", {"ratio": (10, "1"), "efficiency": (0.85, "1"), "max_torque": (3.5, "N m")})


def test_effort_limit_is_the_lower_of_the_motor_and_the_gearbox(tmp_path):
    from twinagent import effort

    root = tmp_path / "kdb"
    _effort_kdb(root)
    assert effort.derive_effort_limits(root, {2: "skip", 4: "skip", 6: "skip"}) == ["joints/j1.md", "joints/j3.md"]
    j3 = ingest._read(root / "joints/j3.md")[0]["quantities"]["effort_limit"]
    assert j3["value"] == 10 and j3["unit"] == "N m"                       # 0.39*50*0.94 = 18.3 > the gearbox's 10
    assert j3["formula"] == "/gearboxes/j3.md#max_torque * /joints/j3.md#total_reduction / /gearboxes/j3.md#ratio"
    j1 = ingest._read(root / "joints/j1.md")[0]["quantities"]["effort_limit"]
    assert j1["value"] == pytest.approx(0.39 * 40 * 0.85)                   # 13.26 N m: here the motor is below the gearbox cap, 3.5*40/10 = 14
    assert j1["formula"] == "/motors/j1.md#holding_torque * /joints/j1.md#total_reduction * /gearboxes/j1.md#efficiency"
    errors = [f for f in validate(root).findings if f.rule == "ar4.formula"]
    assert not errors, errors                                               # the checker recomputes both formulas
    effort.derive_effort_limits(root, {1: "motor", 2: "skip", 3: "motor", 4: "skip", 6: "skip"})
    assert ingest._read(root / "joints/j3.md")[0]["quantities"]["effort_limit"]["value"] == pytest.approx(0.39 * 50 * 0.94)
    assert "N cm" not in ingest._read(root / "joints/j3.md")[0]["quantities"]["effort_limit"]["formula"]  # factor written as 0.01
    assert "* 0.01" in ingest._read(root / "joints/j3.md")[0]["quantities"]["effort_limit"]["formula"]
    assert not [f for f in validate(root).findings if f.rule == "ar4.formula"]


def test_effort_limits_name_everything_missing_and_change_nothing(tmp_path):
    from twinagent import effort

    root = tmp_path / "kdb"
    _effort_kdb(root)
    before = (root / "joints/j3.md").read_text()
    with pytest.raises(ValueError) as e:
        effort.derive_effort_limits(root)                                  # J2, J4 and J6 have no pages at all
    assert "joints/j2.md has no total_reduction" in str(e.value) and "motors/j4.md has no holding_torque" in str(e.value)
    assert (root / "joints/j3.md").read_text() == before
    with pytest.raises(ValueError, match="unknown rule"):
        effort.derive_effort_limits(root, {3: "fastest"})
