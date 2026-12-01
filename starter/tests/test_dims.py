import pytest
from kdb_tools.validate import validate

from twinagent import dims, ingest


def kdb_with_links(root, joints):
    src = [{"id": "s", "resource": "/d.xlsx", "cell": "B1", "value": "1"}]
    ingest._write(root / "links/profile.md", {"type": "Link", "title": "profile", "sources": src, "quantities": {
        "tube_od_inches": {"value": 1, "unit": "1", "source": "s"},
        "tube_wall_inches": {"value": 0.035, "unit": "1", "source": "s"}}}, "# p\n")
    ingest._write(root / "materials/al.md", {"type": "Material", "title": "al", "sources": src, "quantities": {
        "density": {"value": 2.7, "unit": "g/cm^3", "source": "s"}}}, "# al\n")
    for name in dims.LINKS:
        ingest._write(root / f"links/{name}.md", {"type": "Link", "title": name, "material": "/materials/al.md",
                                                   "quantities": {}}, f"# {name}\n")
    for n, (d, a) in enumerate(joints, start=1):
        ingest._write(root / f"joints/j{n}.md", {"type": "Joint", "title": f"J{n}", "sources": src, "quantities": {
            "dh_d": {"value": d, "unit": "mm", "source": "s"}, "dh_a": {"value": a, "unit": "mm", "source": "s"}}}, f"# J{n}\n")


def test_link_dimensions_are_formulas_over_cited_values(tmp_path):
    root = tmp_path / "kdb"
    kdb_with_links(root, [(169.77, 64.2), (0, 305), (0, 0), (222.63, 0), (0, 0), (41, 0)])
    assert len(dims.derive_link_dims(root)) == 8                      # the profile, the base and six links
    q = lambda page, name: ingest._read(root / page)[0]["quantities"][name]
    assert q("links/profile.md", "tube_od")["value"] == 25.4 and q("links/profile.md", "tube_wall")["value"] == 0.889
    assert q("links/profile.md", "tube_od")["formula"] == "/links/profile.md#tube_od_inches * 25.4"
    hyp = (169.77**2 + 64.2**2) ** 0.5                      # cut back so the cap clears the table by 6 mm
    assert q("links/link-1.md", "length")["value"] == pytest.approx(hyp * (1 - 6 / 169.77) - 12.7 * 64.2 / 169.77)
    assert q("links/link-2.md", "length")["formula"] == "/joints/j2.md#dh_a" and q("links/link-2.md", "length")["value"] == 305
    assert q("links/link-4.md", "length")["formula"] == "/joints/j4.md#dh_d"
    for stub in ("base", "link-3", "link-5"):                          # no DH offsets: one tube_od long
        assert q(f"links/{stub}.md", "length") == {"value": 25.4, "unit": "mm", "formula": "/links/profile.md#tube_od"}
    assert not [f for f in validate(root).findings if f.rule in ("ar4.formula", "ar4.link", "ar4.quantity")]


def test_missing_inch_counts_stop_the_command_and_change_nothing(tmp_path):
    root = tmp_path / "kdb"
    kdb_with_links(root, [(1, 1)] * 6)
    ingest._write(root / "links/profile.md", {"type": "Link", "title": "profile", "quantities": {}, "sources": []}, "# p\n")
    before = (root / "links/link-2.md").read_text()
    with pytest.raises(ValueError, match="no tube_od_inches"):
        dims.derive_link_dims(root)
    assert (root / "links/link-2.md").read_text() == before
