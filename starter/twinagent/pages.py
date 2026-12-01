"""Read only some pages of a PDF: ingest --pages 30-60,72."""

from __future__ import annotations

from pathlib import Path

import pdfplumber
from kdb_tools.agent import Chunk


def parse_pages(spec: str) -> list[int]:
    """'30-32,40' -> [30, 31, 32, 40]. Pages count from 1."""
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        lo, _, hi = part.partition("-")
        try:
            a, b = int(lo), int(hi or lo)
        except ValueError as exc:
            raise ValueError(f"'{part}' is not a page or a range such as 30-60") from exc
        if a < 1 or b < a:
            raise ValueError(f"'{part}' is not a valid page range")
        pages.update(range(a, b + 1))
    if not pages:
        raise ValueError("no pages given")
    return sorted(pages)


def pdf_chunks_in(pdf: Path, pages: list[int], per_chunk: int = 3):
    """Like kdb_tools.agent.pdf_chunks, but only for the given pages, with the same prompt format."""
    with pdfplumber.open(pdf) as doc:
        total = len(doc.pages)
        missing = [p for p in pages if p > total]
        if missing:
            raise ValueError(f"{pdf.name} has {total} pages; no page {missing[0]}")
        texts = {p: doc.pages[p - 1].extract_text() or "" for p in pages}
    for i in range(0, len(pages), per_chunk):
        group = pages[i:i + per_chunk]
        yield Chunk(pdf, group), "\n".join(f"=== page {n} ===\n{texts[n]}" for n in group)


# --- spreadsheet cell ranges: ingest --cells "Sheet1!A4:A9,Sheet1!A12:E18" ---------------------------

import re as _re

from kdb_tools import sheet as _S

_A1 = _re.compile(r"^([A-Za-z]+)(\d+)$")


def _corner(ref: str) -> tuple[int, int]:
    m = _A1.match(ref.strip())
    if not m:
        raise ValueError(f"'{ref}' is not a cell such as B4")
    return int(m.group(2)), _S.column_index(m.group(1).upper())


def parse_cells(spec: str) -> dict[str, list[tuple[int, int, int, int]]]:
    """'Sheet1!A4:A9,Sheet1!A12:E18' -> {'Sheet1': [(4,1,9,1), (12,1,18,5)]} as (row0, col0, row1, col1).

    A .csv file has no sheets, so there a range is written without one, such as 'B2:B7', and is kept under ''."""
    out: dict[str, list[tuple[int, int, int, int]]] = {}
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        sheet, bang, rng = part.rpartition("!")
        if bang and not sheet:
            raise ValueError(f"'{part}' has an empty sheet name; write A4:A9 for a .csv file or Sheet1!A4:A9")
        a, _, b = rng.partition(":")
        (r0, c0), (r1, c1) = _corner(a), _corner(b or a)
        if r1 < r0 or c1 < c0:
            raise ValueError(f"'{rng}' runs backwards; write the top left cell first")
        out.setdefault(sheet.strip("'"), []).append((r0, c0, r1, c1))
    if not out:
        raise ValueError("no cells given")
    return out


def sheet_chunks_in(path: Path, ranges: dict[str, list[tuple[int, int, int, int]]]):
    """Like kdb_tools.agent.sheet_chunks, but only the cells inside the given ranges, in the same prompt format.

    The model never sees the other cells, so it cannot take a number from them. A sheet with no range is skipped."""
    book = _S.Workbook(path)
    names = {n or "" for n in book.sheets}
    unknown = [s for s in ranges if s not in names]
    if unknown:
        raise ValueError(f"{path.name} has no sheet '{unknown[0]}'; it has {', '.join(repr(n or '') for n in book.sheets)}")
    for name, cells in book.sheets.items():
        boxes = ranges.get(name or "")
        if not boxes:
            continue
        rows: dict[int, list[str]] = {}
        for (r, c), v in sorted(cells.items()):
            if any(r0 <= r <= r1 and c0 <= c <= c1 for r0, c0, r1, c1 in boxes):
                rows.setdefault(r, []).append(f"{_S.column_letters(c)}{r}: {_S.show(v)}")
        if rows:
            title = f"sheet {name}" if name else path.name
            yield Chunk(path, sheet=name or None), f"=== {title} ===\n" + "\n".join(" | ".join(v) for v in rows.values())
