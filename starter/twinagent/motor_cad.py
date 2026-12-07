"""cad-motor <jN>: model one joint's motor in FreeCAD from its Motor page, into cad/motors/.

The drawing of the motor whose box twin/build.py adds (frame_size x frame_size x envelope_length from motors/jN.md, centred on
the axis of the joint it drives). The document has the motor's parts from the page, in one Body: the motor body (frame x frame x
motor_length), where the page has a gearbox length the gearbox section (frame x frame x gearbox_length), and the output shaft, a
cylinder of shaft_diameter x shaft_length (for the lead-screw motor, J5, its lead screw; and its rear shaft, which that page also
lists). The page gives lengths and diameters, not positions, so the layout is an assumption, made once in
scripts/motor_cad_check.py's plan(): the twin's box is centred on the origin, the drawn body is flush against its +z face, the
output shaft leaves that face, and what the page's body length has beyond motor + gearbox (J1 4.5 mm, J4 6.5 mm) stays undrawn at
the -z end. The gearbox's cross-section is the motor's frame, as the twin's box has it. Only a page with no shaft would get the
labelled output-end block instead (none of the six pages lacks one).

The document's origin is the driven joint's axis frame (DH frame n-1): z along the axis. Each document is parametric: a
spreadsheet labeled kDB with one row per quantity, bound to the motor page's cited quantities, and every sketch dimension, pad
length and offset an expression over those rows. The output validator measures the exported mesh against the page, and audits the
saved document with scripts/motor_cad_check.py, the same check that reports drift later (precheck.sh and `twin improve`), and
copies the files to cad/motors/ only when both agree. The grader does not look at cad/motors/; the tests and precheck.sh do.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.usage import UsageLimits
from twin_tools import kdb as K

from . import cad, gripper_cad, solid

JOINTS = tuple(f"j{n}" for n in range(1, 7))
POSITION_TOLERANCE = 0.5  # mm on each face of the bounding box
_CHECKER = None


def checker(repo: Path):
    """scripts/motor_cad_check.py, loaded by path: the one check the validator, the tests, precheck.sh and `twin improve` share."""
    global _CHECKER
    if _CHECKER is None:
        spec = importlib.util.spec_from_file_location("motor_cad_check", Path(repo) / "scripts" / "motor_cad_check.py")
        _CHECKER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_CHECKER)
    return _CHECKER


def plan(repo: Path, kdb: Path, joint: str) -> dict:
    """What to draw, in mm, from the page: {parts, rows, values, lo, hi, volume}. A part is a box or a cylinder with its
    z offset and length (as a number and as an expression over the sheet's aliases); see scripts/motor_cad_check.plan."""
    c = checker(repo)
    v = c.kdb_values(kdb, int(joint.lstrip("j")))
    if "frame_size" not in v or "envelope_length" not in v:
        raise ValueError(f"motors/{joint}.md has no frame_size and envelope_length: derive motor-bodies first")
    lo, hi, volume = c.expected_solid(v)
    return {"parts": c.plan(v, c.is_lead_screw(kdb, int(joint.lstrip("j")))), "rows": c.rows_needed(v), "values": v, "lo": lo,
            "hi": hi, "volume": volume}


def expected_box(repo: Path, kdb: Path, joint: str) -> tuple[list[float], list[float]]:
    p = plan(repo, kdb, joint)
    return p["lo"], p["hi"]


INSTRUCTIONS = (
    "You model one motor of the AR4 robot arm in FreeCAD through its tools, from its kDB Motor page. Read the page with "
    "read_page('motors/jN.md') and use no numbers but its quantities. Save the document and export an STL mesh of the "
    "whole motor as one solid under /work/.home/out/, the only place FreeCAD may write, and return their paths with the "
    "volume, bounding box size and number of through holes (0) you expect, and the page you modeled in `link` (such as "
    "motors/j3.md). The mesh is measured against the page and the saved document is audited, and you are sent back if "
    "either differs.\n"
    "The part must be parametric, or the checks reject it. (1) The document has a Spreadsheet whose Label is exactly 'kDB'. "
    "Each quantity you use is one row: column A its reference, such as /motors/j3.md#frame_size, column B its value as a "
    "plain number in mm with an alias named after the quantity (frame_size), column C its unit (mm). Use only the rows the "
    "task lists, with the values the page gives. (2) Every sketch dimension (a box's width and depth, a shaft's diameter), "
    "every pad length and every sketch offset along z is bound to the rows by an expression, such as kDB.frame_size or "
    "kDB.envelope_length / 2 - kDB.motor_length; a number typed into a sketch or a pad is rejected. Use constraints without "
    "a value (Coincident, Horizontal, Vertical, PointOnObject) for anything at zero. (3) The origin is the axis frame of the "
    "joint the motor drives: z along the motor's axis. (4) Name each part's sketch and pad after the part, Sketch_<name> and "
    "Pad_<name>, with the names the task lists (a lead screw is lead_screw, not shaft). The task says what to draw and where."
)

SECTION_RECIPE = """\
One Body, one part at a time (adapt it; check the result with measurement_operations). A box part is a square of frame_size x
frame_size centred on the z axis and a shaft part is a circle on the z axis, each padded along +z from its own offset:
    import FreeCAD as App, Part, Sketcher
    V = App.Vector
    doc = App.ActiveDocument
    sheet = doc.addObject('Spreadsheet::Sheet', 'kDB'); sheet.Label = 'kDB'
    for i, (ref, val, alias) in enumerate([('/motors/j3.md#frame_size', 42, 'frame_size'), ...], 1):
        sheet.set(f'A{i}', ref); sheet.set(f'B{i}', str(val)); sheet.set(f'C{i}', 'mm'); sheet.setAlias(f'B{i}', alias)
    doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    xy = [o for o in body.Origin.OriginFeatures if o.Role == 'XY_Plane'][0]
    def dim(sk, c, name, expr):
        n = sk.addConstraint(c); sk.renameConstraint(n, name); sk.setExpression(f'Constraints.{name}', expr)
    def new_sketch(name):
        sk = body.newObject('Sketcher::SketchObject', 'Sketch_' + name); sk.AttachmentSupport = [(xy, '')]; sk.MapMode = 'FlatFace'
        return sk
    def pad(sk, name, z0, h, z_expr, h_expr):          # z0, h: the page's values in mm; z_expr, h_expr: the expressions
        sk.AttachmentOffset = App.Placement(V(0, 0, z0), App.Rotation()); sk.setExpression('.AttachmentOffset.Base.z', z_expr)
        p = body.newObject('PartDesign::Pad', 'Pad_' + name); p.Profile = sk; p.Length = h
        p.setExpression('Length', h_expr); doc.recompute()
    def box(name, z0, h, z_expr, h_expr):
        f = 42                                         # frame_size, mm (the page's value)
        sk = new_sketch(name)
        pts = [(-f / 2, -f / 2), (f / 2, -f / 2), (f / 2, f / 2), (-f / 2, f / 2)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(V(*pts[i], 0), V(*pts[(i + 1) % 4], 0)))
        for i in range(4):
            sk.addConstraint(Sketcher.Constraint('Coincident', i, 2, (i + 1) % 4, 1))
        for i, kind in enumerate(('Horizontal', 'Vertical', 'Horizontal', 'Vertical')):
            sk.addConstraint(Sketcher.Constraint(kind, i))
        dim(sk, Sketcher.Constraint('DistanceX', 0, 1, 0, 2, f), 'width', 'kDB.frame_size')
        dim(sk, Sketcher.Constraint('DistanceY', 1, 1, 1, 2, f), 'depth', 'kDB.frame_size')
        dim(sk, Sketcher.Constraint('DistanceX', -1, 1, 0, 1, -f / 2), 'x0', '-kDB.frame_size / 2')
        dim(sk, Sketcher.Constraint('DistanceY', -1, 1, 0, 1, -f / 2), 'y0', '-kDB.frame_size / 2')
        pad(sk, name, z0, h, z_expr, h_expr)
    def shaft(name, z0, h, d, z_expr, h_expr, d_expr):  # d: the page's diameter in mm
        sk = new_sketch(name)
        sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), d / 2))
        sk.addConstraint(Sketcher.Constraint('Coincident', 0, 3, -1, 1))               # its centre on the origin
        dim(sk, Sketcher.Constraint('Diameter', 0, d), 'd', d_expr)
        pad(sk, name, z0, h, z_expr, h_expr)
    A DistanceX from the origin (-1, 1) to a vertex is signed: negative when the vertex is on -x. The parts touch face to
    face, and the Body fuses them into one solid: measure the Body's volume and bounding box after the last pad."""


def parts_text(p: dict) -> str:
    lines = []
    for part in p["parts"]:
        z = f"sketch offset along z `{part['z_expr']}` (= {part['z0']:.3f} mm), pad length `{part['h_expr']}` (= {part['h']:.3f} mm)"
        if part["kind"] == "box":
            lines.append(f"  - {part['name']}: a square frame_size x frame_size (dimensions `kDB.frame_size`), {z}")
        else:
            lines.append(f"  - {part['name']}: a circle on the z axis, diameter `{part['d_expr']}` (= {part['d']:g} mm), {z}")
    return "\n".join(lines)


def task(repo: Path, kdb: Path, joint: str) -> str:
    p = plan(repo, kdb, joint)
    lo, hi = p["lo"], p["hi"]
    page = f"motors/{joint}.md"
    lead = ("This motor's output is a lead screw (a linear actuator that drives the joint; the page's Lead Screw Diameter "
            "and Length, in the sheet as shaft_diameter and shaft_length), not a plain shaft: it is long on purpose. Name its "
            "sketch and pad lead_screw, as listed below.\n" if any(x["name"] == "lead_screw" for x in p["parts"]) else "")
    return (f"Model the {joint.upper()} motor described on {page}. {lead}Rows of the kDB sheet, one per quantity, aliases as "
            f"named, in mm: {', '.join(f'/motors/{joint}.md#{r}' for r in p['rows'])}.\n"
            f"Parts, in this order, each padded along +z (the parts touch face to face and fuse into one solid; the twin's "
            f"box, frame_size x frame_size x envelope_length, is centred on the origin and the body is flush against its +z "
            f"face, the output face, with the shaft leaving it):\n{parts_text(p)}\n"
            f"The whole motor therefore has bounding box ({lo[0]:.3f}, {lo[1]:.3f}, {lo[2]:.3f}) to "
            f"({hi[0]:.3f}, {hi[1]:.3f}, {hi[2]:.3f}) mm, volume {p['volume']:.1f} mm^3, no through holes. "
            f"Answer with link = {page}.")


def make_agent(model, freecad, joint: str, settings: dict | None = None) -> Agent[cad.Workspace, cad.Part]:
    agent = Agent(model, deps_type=cad.Workspace, output_type=cad.Part,
                  instructions=[INSTRUCTIONS, cad.WORKFLOW, SECTION_RECIPE], retries=cad.RETRIES, toolsets=[freecad],
                  model_settings=settings or None)
    fetched: list[str] = []

    @agent.instructions
    async def advice_from_the_server(ctx: RunContext[cad.Workspace]) -> str:
        if not fetched:
            fetched.append(await cad.server_guidance(freecad))
        return f"Advice from the FreeCAD server:\n{fetched[0]}" if fetched[0] else ""

    @agent.tool
    def read_page(ctx: RunContext[cad.Workspace], page: str) -> dict:
        """A kDB page, such as motors/j3.md: its title, its text, and its quantities with their values and units."""
        K.use(ctx.deps.kdb)
        try:
            fm, body = K.page(page)
        except K.KdbError as e:
            raise ModelRetry(str(e)) from e
        quantities = fm.get("quantities") if isinstance(fm.get("quantities"), dict) else {}
        return {"title": fm.get("title"), "text": body, "quantities": quantities}

    @agent.output_validator
    def files_hold_the_motor(ctx: RunContext[cad.Workspace], out: cad.Part) -> cad.Part:
        missing = [p for p in (out.fcstd, out.mesh) if not cad.host_path(ctx.deps, p).is_file()]
        if missing:
            raise ModelRetry(f"these files do not exist: {', '.join(missing)}. Save and export them, then answer again.")
        stale = [p for p in (out.fcstd, out.mesh) if cad.host_path(ctx.deps, p).stat().st_mtime < ctx.deps.started]
        if stale:
            raise ModelRetry(f"these files were written before this run started, so they are another part's: "
                             f"{', '.join(stale)}. Save and export this motor now, then answer again.")
        if Path(out.link).stem != joint:
            raise ModelRetry(f"you were asked to model motors/{joint}.md, not {out.link}. Answer with link = motors/{joint}.md.")
        fcstd, mesh = cad.host_path(ctx.deps, out.fcstd), cad.host_path(ctx.deps, out.mesh)
        n = int(joint.lstrip("j"))
        problems = cad.mismatches(solid.measure(mesh), out)
        p = plan(ctx.deps.repo, ctx.deps.kdb, joint)                       # the page decides, not the agent's expectation
        lo, hi, want = p["lo"], p["hi"], p["volume"]
        m = solid.measure(mesh)
        if abs(m.volume - want) > cad.VOLUME_TOLERANCE * want:
            problems.append(f"its volume is {m.volume:.1f} mm^3 but the page's parts give {want:.1f}")
        got_lo, got_hi = gripper_cad.bounds(mesh)
        if any(abs(g - w) > POSITION_TOLERANCE for g, w in zip(got_lo + got_hi, lo + hi)):
            problems.append("its bounding box is (" + ", ".join(f"{v:.2f}" for v in got_lo) + ") to (" +
                            ", ".join(f"{v:.2f}" for v in got_hi) + ") mm, not (" + ", ".join(f"{v:.2f}" for v in lo) +
                            ") to (" + ", ".join(f"{v:.2f}" for v in hi) + ")")
        try:
            audit = checker(ctx.deps.repo).check_document(fcstd, ctx.deps.kdb, n)
        except Exception as e:                                           # an unreadable document is the agent's to fix
            audit = [{"rule": "motor-cad.unreadable", "message": f"{type(e).__name__}: {e}"}]
        problems += [f"{a['rule']}: {a['message']}" for a in audit]
        if problems:
            raise ModelRetry("The motor does not match its page: " + "; ".join(problems) + ". Find what went wrong in "
                             "FreeCAD, fix the document, save and export it again and answer again.")
        target = ctx.deps.repo / "cad" / "motors"
        target.mkdir(parents=True, exist_ok=True)
        for src, suffix in ((out.fcstd, ".FCStd"), (out.mesh, ".stl")):
            shutil.copyfile(cad.host_path(ctx.deps, src), target / f"{joint}{suffix}")
        return out

    return agent


def build_part(agent: Agent[cad.Workspace, cad.Part], repo: Path, kdb: Path, joint: str) -> cad.Part:
    result = agent.run_sync(task(repo, kdb, joint), deps=cad.Workspace(repo, kdb, "", time.time() - 1.0),
                            usage_limits=UsageLimits(request_limit=60))
    usage = result.usage() if callable(result.usage) else result.usage
    print("USAGE " + json.dumps({"joint": joint, **{k: getattr(usage, k, None) for k in ("requests", "input_tokens", "output_tokens")}}),
          file=sys.stderr, flush=True)
    return result.output
