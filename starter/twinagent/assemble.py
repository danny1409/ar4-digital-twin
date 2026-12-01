"""assemble: cad/ar4.FCStd, the whole arm with its gripper, from the link documents and the kDB's DH rows.

Run it in the project container, where FreeCAD and twin_tools live, then save the document with the GUI:

    docker/run.sh freecadcmd /work/starter/twinagent/assemble.py
    docker/run.sh twin-guisave

Each link is a copy of its document's body, labeled with its link page's stem and placed at its DH frame at q = 0 (what
twin-sync checks). The gripper is its base and two jaws as boxes of the sizes in the kDB, at link 6's frame with z
along its axis and the jaws closed, the same boxes twin/build.py builds. It is a Part-style assembly with no
assembly joints: the links are rigid copies, since only the pose at q = 0 is checked.
"""

from __future__ import annotations

from pathlib import Path

LINKS = ["base"] + [f"link-{n}" for n in range(1, 7)]
CLOSED_GAP_MM = 2.0  # the same placeholder as twin/build.py's CLOSED_GAP


def _placement(T):
    import FreeCAD as App

    m = App.Matrix(T[0][0], T[0][1], T[0][2], 1000 * T[0][3],
                   T[1][0], T[1][1], T[1][2], 1000 * T[1][3],
                   T[2][0], T[2][1], T[2][2], 1000 * T[2][3], 0, 0, 0, 1)
    return App.Placement(m)


def main() -> None:
    import FreeCAD as App
    import Part
    from twin_tools import dh, kdb
    from twin_tools.kdb import si

    root = Path("/work")
    kdb.use(root / "kdb")
    frames = dh.frames([dh.row(f"joints/j{n}.md") for n in range(1, 7)], [0.0] * 6)
    doc = App.newDocument("ar4")
    for n, stem in enumerate(LINKS):
        src = App.openDocument(str(root / "cad" / f"{stem}.FCStd"))
        body = next(o for o in src.Objects if o.TypeId == "PartDesign::Body")
        shape = body.Shape.copy()
        placed = shape.Placement.toMatrix()          # the body's own placement is part of the link's geometry
        shape.Placement = App.Placement()
        shape.transformShape(placed)
        obj = doc.addObject("Part::Feature", stem)
        obj.Label = stem
        obj.Shape = shape
        obj.Placement = _placement(frames[n])
        App.closeDocument(src.Name)

    page = "grippers/gripper.md"
    size = lambda part, axis: 1000 * si(page, f"{part}_size_{axis}")  # mm
    base_x, base_y, base_z = size("base", "x"), size("base", "y"), size("base", "z")
    jaw_x, jaw_y, jaw_z = size("jaw1", "x") / 2, size("jaw1", "y"), size("jaw1", "z")  # a jaw is half the part's x thick
    to_frame6 = _placement(frames[6])

    def add_box(label, sx, sy, sz, at):
        box = Part.makeBox(sx, sy, sz, App.Vector(-sx / 2, -sy / 2, 0))   # centered on the axis, standing on z = 0
        obj = doc.addObject("Part::Feature", label)
        obj.Label = label
        obj.Shape = box
        obj.Placement = to_frame6.multiply(App.Placement(App.Vector(*at), App.Rotation()))

    add_box("gripper_base", base_x, base_y, base_z, (0, 0, 0))
    for label, side in (("jaw1", 1.0), ("jaw2", -1.0)):
        add_box(label, jaw_x, jaw_y, jaw_z, (side * (CLOSED_GAP_MM / 2 + jaw_x / 2), 0, base_z))
    doc.recompute()
    doc.saveAs(str(root / "cad" / "ar4.FCStd"))
    for o in doc.Objects:
        bb = o.Shape.BoundBox
        print(f"ASSEMBLED {o.Label:13} at ({o.Placement.Base.x:8.2f}, {o.Placement.Base.y:8.2f}, {o.Placement.Base.z:8.2f}) mm "
              f"volume {o.Shape.Volume:10.1f} mm3  bbox z[{bb.ZMin:.1f},{bb.ZMax:.1f}]")


if __name__ == "__main__" or __name__ == "assemble":
    try:
        import FreeCAD  # noqa: F401  (FreeCAD is present: run)
        main()
    except ImportError:
        pass  # imported outside FreeCAD
