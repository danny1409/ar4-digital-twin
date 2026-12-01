"""links: write the Link pages and connect each Joint to its parent and child links.

The extractor returns quantities only, but the ar4 profile also needs structure: a Joint names its
parent and child Link pages, and a Link names its Material page. The chain is fixed by the AR4's
six joints: base -> J1 -> link-1 -> J2 -> link-2 ... J6 -> link-6. This writes that structure and
nothing else. It invents no numbers; the material is one you name, and its page must exist.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from kdb_tools import bundle as B

from .ingest import ACTOR, _append_log, _body, _read, _write, _write_index

JOINTS = 6


def _material(root: Path, material: str) -> str:
    rel = material.lstrip("/")
    fm, _ = _read(root / rel)
    if fm.get("type") != "Material":
        raise ValueError(f"{material} is not a Material page in the kDB; ingest the material's datasheet first")
    return "/" + rel


def write_links(root: Path, material: str) -> list[str]:
    """Create links/base.md and links/link-1..6.md, and set parent and child on joints/j1..j6.md.

    Returns the pages written. A joint page that does not exist yet is skipped and reported."""
    root = Path(root)
    mat = _material(root, material)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    names = ["base"] + [f"link-{n}" for n in range(1, JOINTS + 1)]
    written: list[str] = []
    notes: list[str] = []

    for name in names:
        rel = f"links/{name}.md"
        fm, _ = _read(root / rel)
        fm.update({"type": "Link", "title": "Base" if name == "base" else f"Link {name.split('-')[1]}",
                   "material": mat, "generated": {"by": ACTOR, "at": now}})
        fm.setdefault("quantities", {})
        _write(root / rel, fm, _body(fm))
        written.append(rel)

    for n in range(1, JOINTS + 1):
        rel = f"joints/j{n}.md"
        if not (root / rel).is_file():
            notes.append(f"{rel} does not exist yet, so its parent and child were not set")
            continue
        fm, _ = _read(root / rel)
        fm["parent"], fm["child"] = f"/links/{names[n - 1]}.md", f"/links/{names[n]}.md"
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / rel, fm, _body(fm))
        written.append(rel)

    _write_index(root)
    _append_log(root, [f"links: wrote {len(names)} Link pages with material {mat} and connected the joints"] + notes)
    for line in notes:
        print(line)
    return written
