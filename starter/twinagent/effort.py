"""effort-limits: derive each joint's effort_limit from its motor and gearbox pages, as a formula the checker recomputes.

Two torques can limit a joint. Both are computed at the joint's output:
  motor    holding torque x total_reduction x gearbox efficiency
  gearbox  the gearbox's max permissible torque x the stage after it (total_reduction / ratio, a belt or pulley)
The rule per joint is "auto" (the lower of the two, the default), "motor", "gearbox" or "skip". Holding torque is a
standstill figure, so "motor" overstates what a stepper gives at speed; if the arm cannot lift in simulation, this is
the first number to question. Nothing is guessed: a missing quantity stops the command and is named.

Pages read (the entity of a datasheet must be the joint, J1 to J6, so the pages are motors/jN.md and gearboxes/jN.md):
  motors/jN.md     holding_torque (a torque unit)
  gearboxes/jN.md  ratio, efficiency (unit 1), max_torque (a torque unit)
  joints/jN.md     total_reduction
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from twin_tools import units as U

from .ingest import ACTOR, _append_log, _body, _number, _read, _write

JOINTS = 6
RULES = ("auto", "motor", "motor_direct", "gearbox", "skip")  # motor_direct: no efficiency factor, an upper bound
DEFAULT_RULES = {n: "auto" for n in range(1, JOINTS + 1)} | {5: "skip"}  # J5 is a lead screw: its own calculation


def _q(fm: dict, name: str, kind: str | None, where: str, problems: list[str]):
    """A quantity's (value in its unit, unit), or None with a problem noted."""
    q = (fm.get("quantities") or {}).get(name)
    if not isinstance(q, dict) or not isinstance(q.get("value"), (int, float)):
        problems.append(f"{where} has no {name}")
        return None
    if kind and U.kind(q.get("unit")) != kind:
        problems.append(f"{where}: {name} is in '{q.get('unit')}', which is not a {kind} unit")
        return None
    return q["value"], q["unit"]


def _factor(unit: str) -> str:
    """The unit's factor to SI as it is written in a formula: '' for 1, else ' * <factor>'."""
    f = U.UNITS[unit][1]
    return "" if f == 1 else f" * {f!r}"


def derive_effort_limits(root: Path, rules: dict[int, str] | None = None) -> list[str]:
    """Write effort_limit as a formula on each joint page whose rule is not skip. Returns the pages written.

    Raises ValueError naming every missing quantity, before any page is changed."""
    root = Path(root)
    rules = DEFAULT_RULES | (rules or {})
    bad = [f"J{n}={r}" for n, r in rules.items() if r not in RULES or n not in range(1, JOINTS + 1)]
    if bad:
        raise ValueError(f"unknown rule: {', '.join(bad)}; a joint is 1 to 6 and a rule is one of {', '.join(RULES)}")
    problems: list[str] = []
    plan: list[tuple[int, dict, dict, str]] = []  # joint, its front matter, the new quantity, a log line
    for n in range(1, JOINTS + 1):
        if rules[n] == "skip":
            continue
        joint, _ = _read(root / f"joints/j{n}.md")
        motor, _ = _read(root / f"motors/j{n}.md")
        gear, _ = _read(root / f"gearboxes/j{n}.md")
        jm, gm, mm = f"joints/j{n}.md", f"gearboxes/j{n}.md", f"motors/j{n}.md"
        red = _q(joint, "total_reduction", "ratio", jm, problems)
        hold = _q(motor, "holding_torque", "torque", mm, problems) if rules[n] in ("auto", "motor", "motor_direct") else None
        eff = _q(gear, "efficiency", "ratio", gm, problems) if rules[n] in ("auto", "motor") else None
        ratio = _q(gear, "ratio", "ratio", gm, problems) if rules[n] in ("auto", "gearbox") else None
        cap = _q(gear, "max_torque", "torque", gm, problems) if rules[n] in ("auto", "gearbox") else None
        if problems and any(p.startswith((jm, gm, mm)) for p in problems):
            continue
        options = {}
        if rules[n] == "motor_direct" and hold and red:  # no gearbox efficiency: holding torque x total reduction
            value = hold[0] * U.UNITS[hold[1]][1] * red[0]
            options["motor_direct"] = (value, f"/{mm}#holding_torque{_factor(hold[1])} * /{jm}#total_reduction")
        if hold and eff and red:
            value = hold[0] * U.UNITS[hold[1]][1] * red[0] * eff[0]
            options["motor"] = (value, f"/{mm}#holding_torque{_factor(hold[1])} * /{jm}#total_reduction * /{gm}#efficiency")
        if cap and ratio and red:
            value = cap[0] * U.UNITS[cap[1]][1] * red[0] / ratio[0]
            options["gearbox"] = (value, f"/{gm}#max_torque{_factor(cap[1])} * /{jm}#total_reduction / /{gm}#ratio")
        chosen = min(options, key=lambda k: options[k][0]) if rules[n] == "auto" else rules[n]
        value, formula = options[chosen]
        note = ", ".join(f"{k} {v[0]:.4g} N m" for k, v in options.items())
        plan.append((n, joint, {"value": _number(value), "unit": "N m", "formula": formula},
                     f"joints/j{n}.md#effort_limit: {chosen} rule ({note})" + (f", {chosen} binds" if len(options) > 1 else "")))
    if problems:
        raise ValueError("cannot derive every effort limit: " + "; ".join(problems))
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    written, log = [], []
    for n, fm, quantity, line in plan:
        old = (fm.get("quantities") or {}).get("effort_limit")
        fm.setdefault("quantities", {})["effort_limit"] = quantity
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / f"joints/j{n}.md", fm, _body(fm))
        written.append(f"joints/j{n}.md")
        log.append(line + (f"; replaced {old.get('value')}" if old and old.get("value") != quantity["value"] else ""))
    _append_log(root, [f"derived effort_limit on {len(written)} joint pages"] + log)
    return written
