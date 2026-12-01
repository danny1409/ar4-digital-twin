import math
from pathlib import Path

import pytest

from twinagent import cad, ingest

KDB = Path(__file__).resolve().parents[2] / "kdb"


def test_each_links_far_end_follows_from_the_dh_rows():
    expected = {1: [-64.2, 169.77, 0], 2: [-305, 0, 0], 3: [0, 0, 0], 4: [0, 222.63, 0], 5: [0, 0, 0], 6: [0, 0, -41]}
    for n, want in expected.items():
        got = cad.link_start(KDB, n)
        assert got == pytest.approx(want, abs=1e-6), n


def test_the_placement_text_names_the_axis_and_the_plane():
    assert "x axis, running from x = 0 to x = -length" in cad.placement(KDB, "links/link-2.md")
    assert "y axis, running from y = 0 to y = +length" in cad.placement(KDB, "links/link-4.md")
    assert "XZ_Plane" in cad.placement(KDB, "links/link-4.md")
    assert "z axis, running from z = 0 to z = -length" in cad.placement(KDB, "links/link-6.md")
    for stub in ("links/link-3.md", "links/link-5.md"):
        assert "stub" in cad.placement(KDB, stub)
    assert "stub" in cad.placement(KDB, "links/base.md")
    diagonal = cad.placement(KDB, "links/link-1.md")            # link-1 is a diagonal in the XY plane
    assert "(-64.200, 169.770, 0)" in diagonal and "-69.2" in diagonal and "z axis by" in diagonal
    # turning the tube from the x axis by phi puts (-L, 0) on the start point (-64.2, 169.77)
    phi, length = math.radians(-69.2855), (64.2**2 + 169.77**2) ** 0.5
    assert (-length * math.cos(phi), -length * math.sin(phi)) == pytest.approx((-64.2, 169.77), abs=1e-3)
