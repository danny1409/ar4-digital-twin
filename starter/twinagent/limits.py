"""limits: read joint ranges written as text in one spreadsheet column, such as "J2 * ( -42  /  90 )".

Annin's kinematic workbook states each joint's range as a text cell in degrees. The extraction agent must cite a text
cell exactly, spaces included, and a model reliably normalizes irregular spacing, so the range is parsed here instead.
The cited value is the cell's own text, read from the workbook; okf-ground checks it again. No number is invented.
"""

from __future__ import annotations

import re
from pathlib import Path

from kdb_tools import sheet as S

from .ingest import Found, FromCell, write_pages

RANGE = re.compile(r"^\s*J\s*([1-9])\s*\*?\s*\(\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)\s*\)\s*$")


def read_ranges(document: Path, sheet: str, first: str, last: str) -> Found:
    """Found for every cell from first to last in one column: lower_limit and upper_limit of the joint it names, in deg."""
    book = S.Workbook(document)
    (c1, r1), (c2, r2) = (re.match(r"([A-Z]+)(\d+)$", ref).groups() for ref in (first, last))
    if c1 != c2 or int(r2) < int(r1):
        raise ValueError(f"{first}:{last} is not one column read downwards")
    found, seen = Found(), set()
    for row in range(int(r1), int(r2) + 1):
        ref = f"{c1}{row}"
        text = book.read(sheet, ref)
        m = RANGE.match(str(text))
        if not m:
            raise ValueError(f"{sheet}!{ref} holds {text!r}, which is not a joint range such as J2 * ( -42 / 90 )")
        joint, lo, hi = int(m.group(1)), float(m.group(2)), float(m.group(3))
        if joint in seen or lo >= hi:
            raise ValueError(f"{sheet}!{ref}: {'J%d appears twice' % joint if joint in seen else 'the lower limit is not below the upper'}")
        seen.add(joint)
        for name, number in (("lower_limit", lo), ("upper_limit", hi)):
            found.from_cells.append(FromCell(entity=f"J{joint}", page_type="Joint", name=name, number=number, unit="deg",
                                             value=str(text), cell=ref, sheet=sheet))
    return found


def write_ranges(root: Path, document: Path, sheet: str, first: str, last: str) -> list[str]:
    return write_pages(root, document, read_ranges(document, sheet, first, last))
