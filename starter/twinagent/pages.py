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
