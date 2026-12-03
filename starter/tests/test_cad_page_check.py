"""The CAD validator checks a link's mesh against its own page: every committed mesh passes, a swapped one is refused."""

from pathlib import Path

import pytest

from twinagent import cad, solid

REPO = Path(__file__).resolve().parents[2]
LINKS = ["base"] + [f"link-{n}" for n in range(1, 7)]


@pytest.mark.parametrize("link", LINKS)
def test_committed_mesh_matches_its_page(link):
    m = solid.measure(REPO / "cad" / f"{link}.stl")
    assert cad.page_mismatch(REPO / "kdb", f"links/{link}.md", m) == []


def test_link4_mesh_is_refused_as_link5():
    m = solid.measure(REPO / "cad" / "link-4.stl")
    assert cad.page_mismatch(REPO / "kdb", "links/link-5.md", m)
