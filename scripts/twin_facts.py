"""The twin's measured facts against the manual's cited ones, for `twin improve`'s sanity checks. Run in the course container:

    docker/run.sh python scripts/twin_facts.py        # prints one JSON object

- mass: the sum of the body masses Newton gets from twin/build.py (arm, base and gripper).
- reach: the farthest the flange (DH frame 6) gets from the J1 axis, sampled over J2, J3 and J5 within their limits.
- the manual's statements, each checked to be on its page (p360: "Robot weight (aluminum) - 27lbs (12.25kg)" and
  "Reach - 24.75 inches (62.9cm)"), so the comparison cites a page and a quote that are really there.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
import math
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANUAL = REPO / "kdb" / "documents" / "AR4-MK4-Robot-Manul-1.1.pdf"
FACTS = [
    {"name": "robot_weight", "value": 12.25, "unit": "kg", "document": "/documents/AR4-MK4-Robot-Manul-1.1.pdf", "page": 360,
     "quote": "Robot weight (aluminum) – 27lbs (12.25kg)"},
    {"name": "reach", "value": 0.629, "unit": "m", "document": "/documents/AR4-MK4-Robot-Manul-1.1.pdf", "page": 360,
     "quote": "Reach – 24.75 inches (62.9cm)"},
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("–", "-").replace("—", "-")).strip().lower()


def verify_facts() -> list[dict]:
    import pdfplumber

    with pdfplumber.open(MANUAL) as pdf:
        out = []
        for f in FACTS:
            text = _norm(pdf.pages[f["page"] - 1].extract_text() or "")
            out.append(f | {"quote_found": _norm(f["quote"]) in text})
    return out


def twin_mass() -> dict:
    import newton
    from twin_tools import kdb

    kdb.use(REPO / "kdb")
    spec = importlib.util.spec_from_file_location("twin_build", REPO / "twin" / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    builder = newton.ModelBuilder()
    build.build(builder)
    masses = [float(m) for m in builder.body_mass]
    labels = list(getattr(builder, "body_label", None) or getattr(builder, "body_key", [str(i) for i in range(len(masses))]))
    return {"total_kg": sum(masses), "bodies": {str(k): round(m, 5) for k, m in zip(labels, masses)}}


def twin_reach() -> float:
    from twin_tools import dh, kdb
    from twin_tools.kdb import si

    kdb.use(REPO / "kdb")
    rows = [dh.row(f"joints/j{n}.md") for n in range(1, 7)]
    lim = [(si(f"joints/j{n}.md", "lower_limit"), si(f"joints/j{n}.md", "upper_limit")) for n in range(1, 7)]
    grid = lambda n, k=13: [lim[n][0] + (lim[n][1] - lim[n][0]) * i / (k - 1) for i in range(k)]
    best = 0.0
    for q2, q3, q5 in itertools.product(grid(1), grid(2), grid(4)):
        T = dh.frames(rows, [0.0, q2, q3, 0.0, q5, 0.0])[6]
        best = max(best, math.hypot(T[0][3], T[1][3]))
    return best


if __name__ == "__main__":
    print(json.dumps({"facts": verify_facts(), "mass": twin_mass(), "reach_m": twin_reach()}))
