"""cad-gripper <part>: model one part of the servo gripper in FreeCAD from the Gripper page, into cad/gripper/.

The parts are the three boxes the Gripper page sizes: the base and the two jaws (twin/build.py simulates the same boxes).
Each document is parametric like a link's: a spreadsheet labeled kDB with one row per quantity, and every sketch
dimension, pad length and offset bound to its aliases. Its origin is the gripper frame at link 6's flange: z points out of
the gripper and the jaws close along x. The base stands on the origin; the jaws sit on the base, closed, jaw 1 on +x and
jaw 2 on -x. The output validator measures the exported mesh against the sizes and the position the kDB gives, not only
against what the agent expected, and copies the files to cad/gripper/ only when they agree. The grader does not check
cad/gripper/; scripts/precheck.sh does (twin-sync on that directory, and the GUI save).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.usage import UsageLimits
from twin_tools import kdb as K

from . import cad, solid

GRIPPER = "grippers/gripper.md"
PARTS = ("base", "jaw1", "jaw2")
DOCS = {"base": "gripper-base", "jaw1": "jaw1", "jaw2": "jaw2"}
POSITION_TOLERANCE = 0.5  # mm on each face of the bounding box


def rows(part: str) -> list[str]:
    """The Gripper page's quantities the part's spreadsheet holds."""
    own = [f"{part}_size_{a}" for a in "xyz"]
    return own if part == "base" else own + ["base_size_z"]


def expected_box(kdb: Path, part: str) -> tuple[list[float], list[float]]:
    """(min corner, max corner) of the part in the gripper frame, in mm, from the Gripper page."""
    K.use(kdb)
    mm = lambda name: K.si(GRIPPER, name) * 1000.0
    sx, sy, sz = (mm(f"{part}_size_{a}") for a in "xyz")
    if part == "base":
        return [-sx / 2, -sy / 2, 0.0], [sx / 2, sy / 2, sz]
    bz = mm("base_size_z")
    x0, x1 = (0.0, sx) if part == "jaw1" else (-sx, 0.0)
    return [x0, -sy / 2, bz], [x1, sy / 2, bz + sz]


def bounds(path: Path) -> tuple[list[float], list[float]]:
    pts = [p for t in solid.triangles(path) for p in t]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


INSTRUCTIONS = (
    "You model one part of the AR4's servo gripper in FreeCAD through its tools: a rectangular box. Read the Gripper page "
    "with read_page('grippers/gripper.md') and use no numbers but its quantities. Save the document and export an STL mesh "
    "under /work/.home/out/, the only place FreeCAD may write, and return their paths with the volume, bounding box size and "
    "number of through holes (0) you expect. The mesh is measured against the page, and you are sent back if it differs.\n"
    "The part must be parametric, or the checks reject it. (1) The document has a Spreadsheet whose Label is exactly 'kDB'. "
    "Each quantity you use is one row: column A its reference, such as /grippers/gripper.md#base_size_x, column B its value "
    "as a plain number with an alias named after the quantity (base_size_x), column C its unit (mm). (2) Every sketch "
    "dimension, the pad length and the sketch's offset along z are bound to aliases by expressions, such as kDB.base_size_x "
    "or -kDB.base_size_x / 2; a number typed into a sketch or pad is rejected. Use constraints without a value (Coincident, "
    "Horizontal, Vertical, PointOnObject) for anything at zero. (3) The document's origin is the gripper frame at link 6's "
    "flange: z points out of the gripper and the jaws close along x. The placement below says where the box sits."
)

BOX_RECIPE = """\
A box from x0..x1, y0..y1, z0..z0+h, built in execute_python (adapt it; check the result with measurement_operations):
    import FreeCAD as App, Part, Sketcher
    V = App.Vector
    doc = App.ActiveDocument
    sheet = doc.addObject('Spreadsheet::Sheet', 'kDB'); sheet.Label = 'kDB'
    for i, (ref, val, alias) in enumerate([('/grippers/gripper.md#base_size_x', 60, 'base_size_x'), ...], 1):
        sheet.set(f'A{i}', ref); sheet.set(f'B{i}', str(val)); sheet.set(f'C{i}', 'mm'); sheet.setAlias(f'B{i}', alias)
    doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    xy = [o for o in body.Origin.OriginFeatures if o.Role == 'XY_Plane'][0]
    sk = body.newObject('Sketcher::SketchObject', 'Sketch'); sk.AttachmentSupport = [(xy, '')]; sk.MapMode = 'FlatFace'
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(V(*pts[i], 0), V(*pts[(i + 1) % 4], 0)))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint('Coincident', i, 2, (i + 1) % 4, 1))
    for i, kind in enumerate(('Horizontal', 'Vertical', 'Horizontal', 'Vertical')):
        sk.addConstraint(Sketcher.Constraint(kind, i))
    def dim(c, name, expr):
        n = sk.addConstraint(c); sk.renameConstraint(n, name); sk.setExpression(f'Constraints.{name}', expr)
    dim(Sketcher.Constraint('DistanceX', 0, 1, 0, 2, x1 - x0), 'width', 'kDB.base_size_x')
    dim(Sketcher.Constraint('DistanceY', 1, 1, 1, 2, y1 - y0), 'depth', 'kDB.base_size_y')
    # the first corner (x0, y0) from the sketch origin; when x0 is 0, use
    # sk.addConstraint(Sketcher.Constraint('PointOnObject', 0, 1, -2)) (on the sketch's vertical axis) instead of a DistanceX
    dim(Sketcher.Constraint('DistanceX', -1, 1, 0, 1, x0), 'x0', '-kDB.base_size_x / 2')
    dim(Sketcher.Constraint('DistanceY', -1, 1, 0, 1, y0), 'y0', '-kDB.base_size_y / 2')
    sk.AttachmentOffset = App.Placement(V(0, 0, z0), App.Rotation())       # z0 = 0 for the base: then leave it unset
    sk.setExpression('.AttachmentOffset.Base.z', 'kDB.base_size_z')        # the jaws only: they sit on the base
    pad = body.newObject('PartDesign::Pad', 'Pad'); pad.Profile = sk; pad.Length = h
    pad.setExpression('Length', 'kDB.base_size_z'); doc.recompute()
A DistanceX from the origin (-1, 1) to a vertex is signed: negative when the vertex is on -x."""


def placement(kdb: Path, part: str) -> str:
    lo, hi = expected_box(kdb, part)
    where = {
        "base": "The base stands on the origin: x from -base_size_x/2 to +base_size_x/2, y from -base_size_y/2 to "
                "+base_size_y/2, z from 0 to base_size_z (pad length kDB.base_size_z, no z offset).",
        "jaw1": "Jaw 1 is closed, on +x, standing on the base: x from 0 to +jaw1_size_x (its inner face on the y-z plane: the "
                "first corner on the sketch's vertical axis), y from -jaw1_size_y/2 to +jaw1_size_y/2, z from base_size_z "
                "to base_size_z + jaw1_size_z (sketch offset kDB.base_size_z, pad length kDB.jaw1_size_z).",
        "jaw2": "Jaw 2 is closed, on -x, standing on the base: x from -jaw2_size_x to 0 (its inner face on the y-z plane), "
                "y from -jaw2_size_y/2 to +jaw2_size_y/2, z from base_size_z to base_size_z + jaw2_size_z (sketch offset "
                "kDB.base_size_z, pad length kDB.jaw2_size_z).",
    }[part]
    return (f"Placement: {where} Its rows: {', '.join(rows(part))}. Its bounding box is therefore "
            f"({lo[0]:.3f}, {lo[1]:.3f}, {lo[2]:.3f}) to ({hi[0]:.3f}, {hi[1]:.3f}, {hi[2]:.3f}) mm.")


def make_agent(model, freecad, part: str, settings: dict | None = None) -> Agent[cad.Workspace, cad.Part]:
    agent = Agent(model, deps_type=cad.Workspace, output_type=cad.Part, instructions=[INSTRUCTIONS, cad.WORKFLOW, BOX_RECIPE],
                  retries=cad.RETRIES, toolsets=[freecad], model_settings=settings or None)
    fetched: list[str] = []

    @agent.instructions
    async def advice_from_the_server(ctx: RunContext[cad.Workspace]) -> str:
        if not fetched:
            fetched.append(await cad.server_guidance(freecad))
        return f"Advice from the FreeCAD server:\n{fetched[0]}" if fetched[0] else ""

    @agent.tool
    def read_page(ctx: RunContext[cad.Workspace], page: str) -> dict:
        """A kDB page, such as grippers/gripper.md: its title, its text, and its quantities with their values and units."""
        K.use(ctx.deps.kdb)
        try:
            fm, body = K.page(page)
        except K.KdbError as e:
            raise ModelRetry(str(e)) from e
        quantities = fm.get("quantities") if isinstance(fm.get("quantities"), dict) else {}
        return {"title": fm.get("title"), "text": body, "quantities": quantities}

    @agent.output_validator
    def files_hold_the_part(ctx: RunContext[cad.Workspace], out: cad.Part) -> cad.Part:
        missing = [p for p in (out.fcstd, out.mesh) if not cad.host_path(ctx.deps, p).is_file()]
        if missing:
            raise ModelRetry(f"these files do not exist: {', '.join(missing)}. Save and export them, then answer again.")
        stale = [p for p in (out.fcstd, out.mesh) if cad.host_path(ctx.deps, p).stat().st_mtime < ctx.deps.started]
        if stale:
            raise ModelRetry(f"these files were written before this run started, so they are another part's: "
                             f"{', '.join(stale)}. Save and export this part now, then answer again.")
        mesh = cad.host_path(ctx.deps, out.mesh)
        problems = cad.mismatches(solid.measure(mesh), out)
        lo, hi = expected_box(ctx.deps.kdb, part)                     # the page decides, not the agent's expectation
        size = [h - l for l, h in zip(lo, hi)]
        m = solid.measure(mesh)
        if abs(m.volume - size[0] * size[1] * size[2]) > cad.VOLUME_TOLERANCE * size[0] * size[1] * size[2]:
            problems.append(f"its volume is {m.volume:.1f} mm^3 but the page's sizes give {size[0] * size[1] * size[2]:.1f}")
        got_lo, got_hi = bounds(mesh)
        off = [(a, g, w) for a, g, w in zip("xyz", got_lo + got_hi, lo + hi) if abs(g - w) > POSITION_TOLERANCE]
        if off:
            problems.append("its bounding box is (" + ", ".join(f"{v:.2f}" for v in got_lo) + ") to (" +
                            ", ".join(f"{v:.2f}" for v in got_hi) + ") mm, not (" + ", ".join(f"{v:.2f}" for v in lo) +
                            ") to (" + ", ".join(f"{v:.2f}" for v in hi) + ")")
        if problems:
            raise ModelRetry("The mesh does not match the part: " + "; ".join(problems) + ". Find what went wrong in "
                             "FreeCAD, fix the part, export it again and answer again.")
        target = ctx.deps.repo / "cad" / "gripper"
        target.mkdir(parents=True, exist_ok=True)
        for src, suffix in ((out.fcstd, ".FCStd"), (out.mesh, ".stl")):
            shutil.copyfile(cad.host_path(ctx.deps, src), target / f"{DOCS[part]}{suffix}")
        return out

    return agent


def build_part(agent: Agent[cad.Workspace, cad.Part], repo: Path, kdb: Path, part: str) -> cad.Part:
    task = f"Model the gripper's {part} described on {GRIPPER}, as one box. {placement(kdb, part)}"
    return agent.run_sync(task, deps=cad.Workspace(repo, kdb, "", time.time() - 1.0), usage_limits=UsageLimits(request_limit=60)).output
