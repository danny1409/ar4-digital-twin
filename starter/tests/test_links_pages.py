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
        "run_sync": lambda self, prompt, deps: seen.append(deps.pages) or type("R", (), {"output": ingest.Found()})()})())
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
