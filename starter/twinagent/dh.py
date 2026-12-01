"""dh-offsets: derive each joint's dh_theta_offset from two cited cells of Annin's DH workbook.

In Annin's workbook the Theta column is a formula, Theta_n = q_n + offset_n, evaluated at an example pose whose
joint angles sit in C4:C9 (J5 is at 90 degrees there). So a Theta cell alone is not the offset. The offset is
Theta_n - q_n, which this writes as a formula quantity over two sourced quantities on each joint page:

    dh_theta   the Theta cell of the DH table (B13:B18), cited
    example_q  the example pose's joint angle (C4:C9), cited
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .ingest import ACTOR, _append_log, _body, _number, _read, _write

JOINTS = 6


def derive_theta_offsets(root: Path) -> list[str]:
    """Write dh_theta_offset = dh_theta - example_q as a formula on every joint page that has both. Returns the pages
    written. Raises if a joint page lacks one of the two, so a wrong offset is never left in place."""
    root = Path(root)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    written, log, missing = [], [], []
    for n in range(1, JOINTS + 1):
        rel = f"joints/j{n}.md"
        fm, _ = _read(root / rel)
        q = fm.get("quantities") or {}
        absent = [k for k in ("dh_theta", "example_q") if not isinstance(q.get(k), dict)]
        if absent:
            missing.append(f"{rel} lacks {', '.join(absent)}")
            continue
        for k in ("dh_theta", "example_q"):
            if q[k].get("unit") != "rad":
                missing.append(f"{rel}: {k} is in {q[k].get('unit')}, not rad")
        if missing and missing[-1].startswith(rel):
            continue
        value = _number(q["dh_theta"]["value"] - q["example_q"]["value"])
        old = q.get("dh_theta_offset")
        q["dh_theta_offset"] = {"value": value, "unit": "rad", "formula": f"/{rel}#dh_theta - /{rel}#example_q"}
        fm["quantities"] = q
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / rel, fm, _body(fm))
        written.append(rel)
        if old and old.get("value") != value:
            log.append(f"{rel}#dh_theta_offset: {old.get('value')} replaced by {value}, derived as dh_theta - example_q")
    if missing:
        raise ValueError("cannot derive every offset: " + "; ".join(missing))
    _append_log(root, [f"derived dh_theta_offset on {len(written)} joint pages from dh_theta - example_q"] + log)
    return written
