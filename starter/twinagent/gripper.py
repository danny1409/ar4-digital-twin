"""gripper-derive: the gripper's lever, stroke, force and speed, as formulas over cited values.

grippers/gripper.md holds, each cited:
  pinion_teeth, pinion_tip_radius   measured from the gear STEP file (gripper-measurements.csv)
  jaw_travel                        the driver's per-jaw travel (driver-values.csv, ar_gripper_macro.xacro)
  servo_stall_torque, servo_time_per_60deg   the DS3225 datasheet's 5 V column (the manual's gripper runs from 5 V)
and this writes, as formulas the checker recomputes:
  pinion_pitch_radius = tip * N / (N + 2)             the pinion is the lever of the rack and pinion
  jaw_stroke          = jaw_travel                    STAND-IN: each jaw's open limit is the driver's per-jaw travel
  jaw_force           = stall torque / (2 * pitch radius)    the pinion drives two racks, one per jaw
  jaw_speed           = (60 deg / time per 60 deg) * pitch radius
and sets the gripper's material. No number is invented here. See NOTES.md for what each one assumes.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from twin_tools import units as U

from .ingest import ACTOR, _append_log, _body, _number, _read, _write

PAGE = "grippers/gripper.md"
REF = "/grippers/gripper.md#"
NEEDED = {"pinion_teeth": "ratio", "pinion_tip_radius": "length", "jaw_travel": "length",
          "servo_stall_torque": "torque", "servo_time_per_60deg": "time"}


def derive_gripper(root: Path, material: str = "/materials/petg.md") -> list[str]:
    """Write the formulas and the material on the Gripper page. Returns the page written.

    Raises ValueError, before any change, naming what is missing."""
    root = Path(root)
    fm, _ = _read(root / PAGE)
    q = fm.get("quantities") or {}
    problems = []
    for name, kind in NEEDED.items():
        item = q.get(name)
        if not isinstance(item, dict) or not isinstance(item.get("value"), (int, float)):
            problems.append(f"{PAGE} has no {name}")
        elif U.kind(item.get("unit")) != kind:
            problems.append(f"{PAGE}: {name} is in '{item.get('unit')}', not a {kind} unit")
    if not (root / material.lstrip("/")).is_file():
        problems.append(f"{material} does not exist")
    if problems:
        raise ValueError("cannot derive the gripper: " + "; ".join(problems))

    def si(name: str) -> float:
        return q[name]["value"] * U.UNITS[q[name]["unit"]][1]

    teeth, tip = q["pinion_teeth"]["value"], q["pinion_tip_radius"]["value"]
    pitch = tip * teeth / (teeth + 2)                                   # mm
    angle = 60 * U.UNITS["deg"][1]                                      # rad
    torque_factor, mm = U.UNITS[q["servo_stall_torque"]["unit"]][1], U.UNITS["mm"][1]
    q["pinion_pitch_radius"] = {"value": _number(round(pitch, 9)), "unit": "mm",
                                "formula": f"{REF}pinion_tip_radius * {REF}pinion_teeth / ({REF}pinion_teeth + 2)"}
    q["jaw_stroke"] = {"value": _number(round(q["jaw_travel"]["value"] * U.UNITS[q["jaw_travel"]["unit"]][1] / mm, 9)),
                       "unit": "mm", "formula": f"{REF}jaw_travel * {U.UNITS[q['jaw_travel']['unit']][1]!r} / {mm!r}"}
    # the pinion drives two racks, one per jaw, so each jaw gets half the tangential force: T / (2 r)
    q["jaw_force"] = {"value": _number(round(si("servo_stall_torque") / (2 * pitch * mm), 9)), "unit": "N",
                      "formula": f"{REF}servo_stall_torque * {torque_factor!r} / (2 * {REF}pinion_pitch_radius * {mm!r})"}
    q["jaw_speed"] = {"value": _number(round(angle / si("servo_time_per_60deg") * pitch, 9)), "unit": "mm/s",
                      "formula": f"{angle!r} / {REF}servo_time_per_60deg * {REF}pinion_pitch_radius"}
    fm["quantities"] = q
    fm["material"] = material
    fm["generated"] = {"by": ACTOR, "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    _write(root / PAGE, fm, _body(fm))
    _append_log(root, [f"derived the gripper: pitch radius {q['pinion_pitch_radius']['value']:.4g} mm, jaw_stroke "
                       f"{q['jaw_stroke']['value']:.4g} mm per jaw (stand-in), jaw_force{q['jaw_force']['value']:.4g} N, "
                       f"jaw_speed {q['jaw_speed']['value']:.4g} mm/s"])
    return [PAGE]
