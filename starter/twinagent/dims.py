"""link-dims: the placeholder link geometry, as formulas over cited values.

The only citable cross-section is the J4 main-shaft tube of manual p27, stated in inches. The agent files
those two inch counts on links/profile.md (tube_od_inches, tube_wall_inches, each cited). This writes, in the
open, the conversion and the lengths:

  links/profile.md   tube_od = tube_od_inches * 25.4 mm, tube_wall = tube_wall_inches * 25.4 mm
  links/<link>.md    tube_od and tube_wall (from the profile) and length, from the link's own DH offsets:
                     link n spans joint n's offsets, so its length is dh_a, dh_d or sqrt(dh_d^2 + dh_a^2),
                     whichever of them are not zero; a link with neither (and the base) is a stub one tube_od long.

It invents no number: every value is a formula over cited quantities, which okf-validate recomputes.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .ingest import ACTOR, _append_log, _body, _number, _read, _write

JOINTS = 6
MM_PER_INCH = 25.4
TABLE_CLEARANCE_MM = 6.0  # the diagonal link-1's cap clears the table by this much: the 5 mm contact gap plus 1 mm
PROFILE = "links/profile.md"
LINKS = ["base"] + [f"link-{n}" for n in range(1, JOINTS + 1)]


def _value(fm: dict, name: str):
    q = (fm.get("quantities") or {}).get(name)
    return q["value"] if isinstance(q, dict) and isinstance(q.get("value"), (int, float)) else None


def _length_formula(n: int | None, joint: dict, od_mm: float = 0.0) -> tuple[str, float, str]:
    """(formula, value in mm, which rule) for link n, from its joint's DH offsets (od_mm: the tube's outer diameter)."""
    stub = "/links/profile.md#tube_od"
    if n is None:
        return stub, None, "stub"
    d, a = _value(joint, "dh_d"), _value(joint, "dh_a")
    if d is None or a is None:
        raise ValueError(f"joints/j{n}.md has no dh_d and dh_a")
    j = f"/joints/j{n}.md"
    if d and a:  # a diagonal. Its base-end cap is tilted by atan(a/d) and would dip r * a/d below the table, jamming the
        # base joint on it; contact is also felt within the 5 mm contact gap, which drags the joint. So that end is cut back
        # until the cap's lowest point is TABLE_CLEARANCE_MM above the table: by r * a/d + C * hypotenuse / d along the axis.
        hyp = (d * d + a * a) ** 0.5
        return (f"({j}#dh_d ** 2 + {j}#dh_a ** 2) ** 0.5 * (1 - {TABLE_CLEARANCE_MM:g} / {j}#dh_d) "
                f"- /links/profile.md#tube_od / 2 * {j}#dh_a / {j}#dh_d",
                hyp * (1 - TABLE_CLEARANCE_MM / d) - (od_mm / 2) * a / d,
                f"hypotenuse of dh_d and dh_a, cut back at the base end so the cap clears the table by {TABLE_CLEARANCE_MM:g} mm")
    if a:
        return f"{j}#dh_a", a, "dh_a"
    if d:
        return f"{j}#dh_d", d, "dh_d"
    return stub, None, "stub"


def derive_link_dims(root: Path) -> list[str]:
    """Write the profile's conversion and every link's tube_od, tube_wall and length. Returns the pages written.

    Raises ValueError, before any page is changed, naming what is missing."""
    root = Path(root)
    profile, _ = _read(root / PROFILE)
    inches = {k: _value(profile, k) for k in ("tube_od_inches", "tube_wall_inches")}
    problems = [f"{PROFILE} has no {k}" for k, v in inches.items() if v is None]
    link_pages = {name: _read(root / f"links/{name}.md")[0] for name in LINKS}
    problems += [f"links/{name}.md does not exist; run twin links first" for name, fm in link_pages.items() if not fm]
    joints = {n: _read(root / f"joints/j{n}.md")[0] for n in range(1, JOINTS + 1)}
    problems += [f"joints/j{n}.md does not exist" for n, fm in joints.items() if not fm]
    if problems:
        raise ValueError("cannot derive the link dimensions: " + "; ".join(problems))
    material = link_pages["link-1"].get("material")
    if not material:
        raise ValueError("links/link-1.md names no material; run twin links first")

    od = _number(round(inches["tube_od_inches"] * MM_PER_INCH, 9))
    wall = _number(round(inches["tube_wall_inches"] * MM_PER_INCH, 9))
    if not 0 < wall < od / 2:
        raise ValueError(f"a wall of {wall} mm does not fit a tube of {od} mm outer diameter")
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    log: list[str] = []

    profile["material"] = material
    profile["quantities"]["tube_od"] = {"value": od, "unit": "mm", "formula": f"/{PROFILE}#tube_od_inches * {MM_PER_INCH}"}
    profile["quantities"]["tube_wall"] = {"value": wall, "unit": "mm", "formula": f"/{PROFILE}#tube_wall_inches * {MM_PER_INCH}"}
    profile["generated"] = {"by": ACTOR, "at": now}
    written = [PROFILE]
    _write(root / PROFILE, profile, _body(profile))

    for name, fm in link_pages.items():
        n = None if name == "base" else int(name.split("-")[1])
        formula, value, rule = _length_formula(n, joints[n], od) if n else _length_formula(None, {}, od)
        q = fm.setdefault("quantities", {})
        q["tube_od"] = {"value": od, "unit": "mm", "formula": f"/{PROFILE}#tube_od"}
        q["tube_wall"] = {"value": wall, "unit": "mm", "formula": f"/{PROFILE}#tube_wall"}
        q["length"] = {"value": _number(round(value if value is not None else od, 9)), "unit": "mm", "formula": formula}
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / f"links/{name}.md", fm, _body(fm))
        written.append(f"links/{name}.md")
        log.append(f"links/{name}.md#length: {q['length']['value']:.6g} mm from {rule}")

    _append_log(root, [f"derived link dimensions: tube {od} x {wall} mm (inches * {MM_PER_INCH}) on {len(written)} pages"] + log)
    return written
