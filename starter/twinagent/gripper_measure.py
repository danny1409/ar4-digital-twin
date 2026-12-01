"""gripper_measure: measure Annin's servo-gripper STEP files and write kdb/documents/gripper-measurements.csv.

The kDB cannot cite a STEP file, so the measurements go into a CSV, one row per quantity, and the ingest cites the
CSV's cells. Run it inside the project container, where FreeCAD's Part module lives:

    docker/run.sh freecadcmd /work/starter/twinagent/gripper_measure.py

The STEP files are those of AR4-Servo-Gripper-CAD.zip in Annin-Robotics/downloads, used for the gripper only, as the
README allows. Each STEP part is in its own local coordinates, not in an assembly pose, so what is measured here is
the size of each part and the pinion's geometry, never a distance between parts.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ZIP_COMMIT = "e5cf6adc28f0f062cafbb7c3451f7ce459211aa2"  # Annin-Robotics/downloads, 2025/07/AR4-Servo-Gripper-CAD.zip
ZIP_SHA256 = "4bd970daf696e39140c30667361e28a60d1fa8d0d84eefe4aeeb68d98da1243c"
HEADER = ["name", "value", "unit", "step_file", "part", "zip_commit", "method"]


def pitch_radius(tip_radius: float, teeth: int) -> float:
    """A spur gear's pitch radius from its tip radius and tooth count: tip = m (N + 2) / 2 and pitch = m N / 2."""
    return tip_radius * teeth / (teeth + 2)


def write_csv(rows: list[list], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(HEADER)
        writer.writerows(rows)


def _row(name, value, unit, step, part, method):
    return [name, value, unit, step, part, ZIP_COMMIT, method]


def measure(step_dir: Path) -> list[list]:
    """The CSV rows, from the STEP files in step_dir. Needs FreeCAD's Part module."""
    import Part

    rows: list[list] = []
    gear = Part.read(str(step_dir / "AR4_SG1_gear.STEP"))
    axis = max(
        (f.Surface.Axis for f in gear.Faces if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - 1.5) < 1e-3),
        key=lambda a: abs(a.x), default=None)
    if axis is None or abs(abs(axis.x) - 1.0) > 1e-6:
        raise ValueError("the pinion's bore axis is not the x axis, so its radii are not measured as y-z distances")
    tip = max(math.hypot(v.Y, v.Z) for v in gear.Vertexes)
    tip_faces = [f for f in gear.Faces if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - tip) < 1e-3]
    angles = {round(math.degrees(math.atan2(f.CenterOfMass.z, f.CenterOfMass.y)) % 360, 1) for f in tip_faces}
    teeth = len(angles)
    steps = {round((b - a), 1) for a, b in zip(sorted(angles), sorted(angles)[1:])}
    if teeth < 6 or max(steps) - min(steps) > 0.3:
        raise ValueError(f"the pinion's tip faces are not evenly spaced ({sorted(steps)} deg); count the teeth by hand")
    rows.append(_row("gripper_pinion_teeth", teeth, "1", "AR4_SG1_gear.STEP", "gear",
                     "number of distinct angular positions of the tip faces (cylinders at the largest radius), evenly spaced"))
    rows.append(_row("gripper_pinion_tip_radius", round(tip, 3), "mm", "AR4_SG1_gear.STEP", "gear",
                     "largest distance of any vertex from the gear axis (the x axis)"))
    for part in ("jaw1", "jaw2", "base"):
        box = Part.read(str(step_dir / f"AR4_SG1_{part}.STEP")).BoundBox
        for axis_name, size in (("x", box.XLength), ("y", box.YLength), ("z", box.ZLength)):
            rows.append(_row(f"gripper_{part}_size_{axis_name}", round(size, 2), "mm", f"AR4_SG1_{part}.STEP", part,
                             f"bounding box length along {axis_name} in the part's own coordinates"))
    return rows


def main() -> None:  # run by freecadcmd
    root = Path("/work") if Path("/work/kdb").is_dir() else Path(__file__).resolve().parents[2]
    rows = measure(root / "kdb" / "documents" / "gripper-step")
    write_csv(rows, root / "kdb" / "documents" / "gripper-measurements.csv")
    for r in rows:
        print(r[0], r[1], r[2])


if __name__ == "__main__" or __name__ == "gripper_measure":
    try:
        import Part  # noqa: F401  (FreeCAD is present: run)
        main()
    except ImportError:
        pass  # imported for its functions outside FreeCAD, as the tests do
