"""Datasheets whose table cells repeat a number, whose pages are rotated, or that restate a value."""

from kdb_tools.ground import ground
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

from twinagent import ingest


def table_pdf(path, rotate=0):
    """A one-page 'datasheet': the label MAX TORQUE and its value 5 on one row, and another 5 on another row."""
    c = canvas.Canvas(str(path))
    c.drawString(72, 700, "EFFICIENCY")
    c.drawString(250, 700, "5")
    c.drawString(72, 650, "MAX TORQUE")
    c.drawString(250, 650, "5")
    c.drawString(72, 600, "RATIO")
    c.drawString(250, 600, "16")
    c.showPage()
    c.save()
    if rotate:
        reader, writer = PdfReader(path), PdfWriter()
        for page in reader.pages:
            page.rotate(rotate)
            writer.add_page(page)
        with open(path, "wb") as fh:
            writer.write(fh)
    return path


def text(name, number, quote, **kw):
    return ingest.FromText(entity="J1", page_type=kw.pop("page_type", "Gearbox"), name=name, number=number,
                           unit=kw.pop("unit", "N m"), quote=quote, page=1, **kw)


def test_a_repeated_number_is_cited_on_the_row_of_its_label(tmp_path):
    kdb = tmp_path / "kdb"
    pdf = table_pdf(tmp_path / "sheet.pdf")
    ingest.write_pages(kdb, pdf, ingest.Found(from_text=[
        text("max_torque", 5, "5", near="MAX TORQUE"),
        text("efficiency", 5, "5"),                      # repeated and no label: left out, never guessed
    ]))
    fm, _ = ingest._read(kdb / "gearboxes/j1.md")
    src, = fm["sources"]
    assert fm["quantities"] == {"max_torque": {"value": 5, "unit": "N m", "source": src["id"]}}
    assert 645 < src["bbox"][1] < 655                    # the MAX TORQUE row, not the EFFICIENCY row at 700
    assert "occurs 2 times" in (kdb / "log.md").read_text() and ground(kdb).errors == 0


def test_a_row_label_is_not_a_citation_for_its_number(tmp_path):
    kdb = tmp_path / "kdb"
    pdf = table_pdf(tmp_path / "sheet.pdf")
    ingest.write_pages(kdb, pdf, ingest.Found(from_text=[text("max_torque", 5, "MAX TORQUE")]))
    assert "holds no digit" in (kdb / "log.md").read_text()
    assert not (kdb / "gearboxes/j1.md").exists()


def test_a_rotated_pdf_is_read_as_its_upright_copy(tmp_path):
    kdb = tmp_path / "kdb"
    rotated = table_pdf(tmp_path / "sheet.pdf", rotate=270)
    assert PdfReader(rotated).pages[0].get("/Rotate") == 270
    flat = ingest.upright(rotated)
    assert flat.name == "sheet-upright.pdf" and not PdfReader(flat).pages[0].get("/Rotate")
    assert ingest.upright(flat) == flat                   # nothing to straighten twice
    assert ingest.upright(tmp_path / "x.xlsx") == tmp_path / "x.xlsx"
    ingest.write_pages(kdb, flat, ingest.Found(from_text=[text("ratio", 16, "16")]))
    assert ground(kdb).errors == 0                        # the highlight lands on its quote


def test_motor_direct_leaves_out_the_efficiency(tmp_path):
    from twin_tools.units import UNITS  # noqa: F401
    from kdb_tools.validate import validate

    from twinagent import effort

    kdb = tmp_path / "kdb"
    src = [{"id": "s", "resource": "/d.xlsx", "cell": "B1", "value": "1"}]
    ingest._write(kdb / "joints/j5.md", {"type": "Joint", "title": "J5", "sources": src, "quantities": {
        "total_reduction": {"value": 10, "unit": "1", "source": "s"}}}, "# J5\n")
    ingest._write(kdb / "motors/j5.md", {"type": "Motor", "title": "m", "sources": src, "quantities": {
        "holding_torque": {"value": 0.44, "unit": "N m", "source": "s"}}}, "# m\n")
    skip = {n: "skip" for n in (1, 2, 3, 4, 6)}
    assert effort.derive_effort_limits(kdb, skip | {5: "motor_direct"}) == ["joints/j5.md"]   # no gearbox page needed
    q = ingest._read(kdb / "joints/j5.md")[0]["quantities"]["effort_limit"]
    assert q["value"] == 4.4 and q["formula"] == "/motors/j5.md#holding_torque * /joints/j5.md#total_reduction"
    assert not [f for f in validate(kdb).findings if f.rule == "ar4.formula"]


def test_a_gearbox_page_keeps_to_its_quantities_and_to_its_first_citation(tmp_path):
    kdb = tmp_path / "kdb"
    first, second = table_pdf(tmp_path / "a.pdf"), table_pdf(tmp_path / "b.pdf")
    ingest.write_pages(kdb, first, ingest.Found(from_text=[text("ratio", 16, "16", unit="1")]))
    ingest.write_pages(kdb, second, ingest.Found(from_text=[
        text("ratio", 16, "16", unit="1"),               # the same value from another document
        text("max_torque", 99, "5", near="MAX TORQUE", page_type="Gearbox"),
        text("moment_torque", 10, "5", near="MAX TORQUE"),  # not a Gearbox quantity
    ]))
    fm, _ = ingest._read(kdb / "gearboxes/j1.md")
    assert set(fm["quantities"]) == {"ratio", "max_torque"}
    assert fm["quantities"]["ratio"]["source"].startswith("a-p1-")   # still cites the first document
    assert "moment_torque" in (kdb / "log.md").read_text() and ground(kdb).errors == 0
