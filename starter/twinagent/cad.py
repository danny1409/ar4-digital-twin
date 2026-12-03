"""cad <link page>: model one link in FreeCAD from the numbers in its kDB page.

What the starter does: an agent with the FreeCAD MCP server's tools and a tool that reads kDB
pages. It must save the FreeCAD document, export a mesh, and state the volume, size and number of
through holes it expects, worked out from the page's quantities. The output validator measures
the mesh, sends the agent back with the measurements when they differ from what it expected, and
copies the files into cad/ only when they agree. The check cannot catch a part whose expectation
is wrong in the same way as its geometry. What is yours: instructions that make the part
parametric (a spreadsheet of dimensions bound to the sketches), stronger checks against the kDB,
and the links' frames and joint axes.
"""

from __future__ import annotations

import math
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.usage import UsageLimits
from twin_tools import kdb as K

from . import solid

CONTAINER_REPO = Path("/work")  # where docker/run.sh mounts this repository
VOLUME_TOLERANCE = 0.01  # relative; a mesh's flat facets cut a little off every curved face
SIZE_TOLERANCE = 0.5  # mm on each side of the bounding box
RETRIES = 5  # FreeCAD calls fail often while a model learns the tools


class Part(BaseModel):
    link: str = Field(description="the kDB Link page you modeled, such as links/link-2.md")
    fcstd: str = Field(description="the FreeCAD document you saved, as a path inside the container")
    mesh: str = Field(description="the STL mesh you exported, as a path inside the container")
    expected_volume_mm3: float = Field(description="the part's volume worked out from the page's quantities, in mm^3")
    expected_size_mm: list[float] = Field(min_length=3, max_length=3,
                                          description="the part's bounding box lengths along x, y and z, from the quantities, in mm")
    expected_through_holes: int = Field(ge=0, description="the number of holes that go all the way through the part")


@dataclass
class Workspace:
    repo: Path  # this repository on the host
    kdb: Path
    link: str = ""  # the Link page this run was asked to model; the files go to cad/<its stem> and nowhere else
    started: float = 0.0  # when the run started: older files in .home/out/ are another run's and are refused


# How to work with the blwfish tools. These rules come from the model-driven runs on 2026-10-24, where every
# model lost most of its calls to these mistakes. The server's own advice is added to them at the start of a run.
WORKFLOW = """\
Working with the FreeCAD tools:
1. Call spawn_freecad_instance(gui=false) once, first. No other FreeCAD tool works before it. Never call it
   again: a new instance starts empty and everything built so far is lost.
2. Create the document with view_control(operation="create_document") in a call of its own. When a call
   answers "No active document", create the document; do not spawn another instance.
3. Pass only the parameters a tool's schema lists. When you are unsure how a tool is called, call
   api_introspection or get_usage_guidance(operation="find", problem="...") instead of guessing.
4. Prefer sketch_operations, partdesign_operations and part_operations to execute_python. If you do use
   execute_python, never assign a new Shape to a parametric object such as a Part::Box and then recompute:
   the recompute rebuilds it from its own parameters and your change is lost. Add a Part::Feature instead.
5. Do not use partdesign hole, fillet or chamfer: they wait for a click in the 3D view. Make a hole as a
   circle in a sketch and a pocket at least as deep as the part.
6. Save the document with view_control(operation="save_document", filename=...) and export with
   mesh_operations(operation="export_mesh", object_name=..., file_path=...), both under /work/.home/out/.
7. Before you answer, measure the solid you built with measurement_operations (get_volume and
   get_bounding_box), and when something fails use operation="find_root_cause" on it."""
GUIDANCE_TOPICS = ("document", "measurement")  # the server's tactics worth reading for building one part

INSTRUCTIONS = (
    "You model one link of the AR4 robot arm in FreeCAD through its tools. Read the link's page with "
    "read_page() and use no numbers but its quantities. Before you build, work out from the quantities the part's "
    "volume, its bounding box size and its number of through holes. Save the document and export an STL mesh under "
    "/work/.home/out/, the only place FreeCAD may write, and return their paths with what you expect. The mesh is "
    "measured, and you are sent back if it does not match.\n"
    "The part must be parametric, or the checks reject it. (1) The document has a Spreadsheet whose Label is "
    "exactly 'kDB'. Each quantity you use is one row: column A holds its reference, such as /links/link-2.md#length, "
    "column B its value as a plain number with an alias named after the quantity (length, tube_od, tube_wall), "
    "column C its unit. (2) Every sketch dimension and every Pad or Pocket length is bound to an alias by an "
    "expression, such as kDB.length or kDB.tube_od - 2 * kDB.tube_wall; a number typed into a sketch or pad is a "
    "second copy of the kDB value and is rejected. (3) The document's origin is the link's DH frame, and the "
    "placement below says where the part sits in it."
)  # yours to improve

# A pattern that avoids the blwfish pitfalls above: build the sketch with execute_python, not add_circle.
RECIPE = """\
A tube, built in execute_python (adapt it; check the result with measurement_operations):
    import FreeCAD as App, Part, Sketcher
    doc = App.ActiveDocument
    sheet = doc.addObject('Spreadsheet::Sheet', 'kDB'); sheet.Label = 'kDB'
    for i, (ref, val, unit, alias) in enumerate([('/links/link-2.md#length', 305, 'mm', 'length'), ...], 1):
        sheet.set(f'A{i}', ref); sheet.set(f'B{i}', str(val)); sheet.set(f'C{i}', unit); sheet.setAlias(f'B{i}', alias)
    doc.recompute()
    body = doc.addObject('PartDesign::Body', 'Body')
    plane = [o for o in body.Origin.OriginFeatures if o.Role == 'YZ_Plane'][0]
    sk = body.newObject('Sketcher::SketchObject', 'Sketch'); sk.AttachmentSupport = [(plane, '')]; sk.MapMode = 'FlatFace'
    for k, (r, alias_expr, name) in enumerate([(12.7, 'kDB.tube_od', 'od'), (11.8, 'kDB.tube_od - 2 * kDB.tube_wall', 'id')]):
        sk.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), r))
        sk.addConstraint(Sketcher.Constraint('Coincident', k, 3, -1, 1))
        c = sk.addConstraint(Sketcher.Constraint('Diameter', k, 2 * r)); sk.renameConstraint(c, name)
        sk.setExpression(f'Constraints.{name}', alias_expr)
    pad = body.newObject('PartDesign::Pad', 'Pad'); pad.Profile = sk; pad.Length = 305; pad.Reversed = True
    pad.setExpression('Length', 'kDB.length'); doc.recompute()
The sketch plane is YZ, whose normal is +x, so Reversed = True extrudes from x = 0 to x = -length."""

def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _dh_step(theta, alpha, d, a):
    """A_n = Rz(theta) Tz(d) Tx(a) Rx(alpha), a 4x4 matrix."""
    ct, st, ca, sa = math.cos(theta), math.sin(theta), math.cos(alpha), math.sin(alpha)
    return [[ct, -st * ca, st * sa, a * ct], [st, ct * ca, -ct * sa, a * st], [0, sa, ca, d], [0, 0, 0, 1]]


def link_start(kdb: Path, n: int) -> list[float]:
    """Where the previous frame's origin lies in link n's own DH frame at q = 0, in mm: the far end of the link's tube.

    Computed from the kDB's DH rows (theta offset, alpha, d, a of joints j1 to jn)."""
    K.use(kdb)
    frames = [[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]]
    for j in range(1, n + 1):
        p = f"joints/j{j}.md"
        frames.append(_mul(frames[-1], _dh_step(K.si(p, "dh_theta_offset"), K.si(p, "dh_alpha"), K.si(p, "dh_d"), K.si(p, "dh_a"))))
    here, before = frames[n], frames[n - 1]
    delta = [before[i][3] - here[i][3] for i in range(3)]
    return [1000 * sum(here[r][c] * delta[r] for r in range(3)) for c in range(3)]  # R^T (p_{n-1} - p_n)


def placement(kdb: Path, link: str) -> str:
    """Where the link's tube sits in its own DH frame, worked out from the kDB's DH rows."""
    stem = Path(link).stem
    bore = " The tube is hollow: its bore is one through hole."
    if stem == "base":  # frame 0 is the world: a stub standing on the origin
        return ("Placement: the base is a stub. Its axis is the z axis, running from z = 0 to z = length, with its circular "
                "cross-section in the XY plane centered on the axis (sketch on XY_Plane, not reversed)." + bore)
    start = link_start(kdb, int(stem.split("-")[1]))
    big = [abs(v) for v in start]
    if max(big) < 1e-6:  # no DH offset: a stub, laid along -x like the others
        return ("Placement: this link has no DH offset, so it is a stub. Its axis is the x axis, running from x = -length "
                "to x = 0, with its circular cross-section in the YZ plane centered on the axis (sketch on YZ_Plane, "
                "Reversed = True)." + bore)
    axis = big.index(max(big))
    if sorted(big)[1] < 1e-6:  # all the offset lies along one axis
        name = "xyz"[axis]
        plane = {"x": "YZ_Plane", "y": "XZ_Plane", "z": "XY_Plane"}[name]
        sign = "+" if start[axis] > 0 else "-"
        return (f"Placement: the tube's axis is the {name} axis, running from {name} = 0 to {name} = {sign}length, with its "
                f"circular cross-section in the {plane[:2]} plane centered on the axis (sketch on {plane}). The sketch "
                f"plane's normal may point either way, so after the pad measure the bounding box: it must lie on the "
                f"{sign}{name} side of the origin, and if it does not, flip the pad's Reversed." + bore)
    if abs(start[2]) < 1e-6:  # a diagonal in the XY plane: build it along -x like the others, then turn it about z
        phi = math.degrees(math.atan2(start[1], start[0])) - 180.0
        phi = phi + 360.0 if phi <= -180.0 else phi
        return (f"Placement: the tube lies in the XY plane, from the frame origin toward the point ({start[0]:.3f}, {start[1]:.3f}, 0) mm, "
                f"along the line through them; its length is the page's length, which is a little less than the distance to "
                f"that point (the far end is cut back so its cap clears the table). "
                f"Build it exactly as the straight tube whose axis is the x axis, running from x = 0 to x = -length (sketch on "
                f"YZ_Plane, Reversed = True), then rotate the Body about the z axis by {phi:.4f} degrees (set the Body's "
                f"Placement rotation, axis (0, 0, 1)) so that the axis points toward that point. The rotated "
                f"tube's bounding box is length*|cos|+tube_od*|sin| along x, length*|sin|+tube_od*|cos| along y and "
                f"tube_od along z, with the angle {phi:.4f} degrees." + bore)
    raise ValueError(f"{link} is not along one axis or in the XY plane (start point {[round(v, 3) for v in start]} mm); "
                     "add its rotation to cad.placement")


def host_path(ws: Workspace, path: str) -> Path:
    p = Path(path)
    return ws.repo / p.relative_to(CONTAINER_REPO) if p.is_relative_to(CONTAINER_REPO) else p


async def server_guidance(freecad) -> str:
    """blwfish's own advice: its strategy and the tactics in GUIDANCE_TOPICS, from get_usage_guidance."""
    call = getattr(freecad, "direct_call_tool", None)
    if call is None:  # not an MCP toolset, as in the tests
        return ""
    parts = []
    for args in [{"operation": "strategy"}] + [{"operation": "tactics", "topic": t} for t in GUIDANCE_TOPICS]:
        try:
            parts.append(str(await call("get_usage_guidance", args)))
        except Exception:  # an older server without the tool: run without its advice
            break
    return "\n\n".join(parts)


def make_agent(model, freecad, settings: dict | None = None) -> Agent[Workspace, Part]:
    agent = Agent(model, deps_type=Workspace, output_type=Part, instructions=[INSTRUCTIONS, WORKFLOW, RECIPE], retries=RETRIES,
                  toolsets=[freecad], model_settings=settings or None)
    fetched: list[str] = []

    @agent.instructions
    async def advice_from_the_server(ctx: RunContext[Workspace]) -> str:
        if not fetched:
            fetched.append(await server_guidance(freecad))
        return f"Advice from the FreeCAD server:\n{fetched[0]}" if fetched[0] else ""

    @agent.tool
    def read_page(ctx: RunContext[Workspace], page: str) -> dict:
        """A kDB page, such as links/link-2.md: its title, its text, and its quantities with their values and units."""
        K.use(ctx.deps.kdb)
        try:
            fm, body = K.page(page)
        except K.KdbError as e:
            raise ModelRetry(str(e)) from e
        quantities = fm.get("quantities") if isinstance(fm.get("quantities"), dict) else {}
        return {"title": fm.get("title"), "text": body, "quantities": quantities}

    @agent.output_validator
    def files_hold_the_part(ctx: RunContext[Workspace], part: Part) -> Part:
        missing = [p for p in (part.fcstd, part.mesh) if not host_path(ctx.deps, p).is_file()]
        if missing:
            raise ModelRetry(f"these files do not exist: {', '.join(missing)}. Save and export them, then answer again.")
        asked = ctx.deps.link
        if asked and Path(part.link).stem != Path(asked).stem:
            raise ModelRetry(f"you were asked to model {asked}, not {part.link}. Model {asked} and answer with it.")
        stale = [p for p in (part.fcstd, part.mesh) if host_path(ctx.deps, p).stat().st_mtime < ctx.deps.started]
        if stale:
            raise ModelRetry(f"these files were written before this run started, so they are another part's: "
                             f"{', '.join(stale)}. Save and export this part now, then answer again.")
        measured = solid.measure(host_path(ctx.deps, part.mesh))
        problems = mismatches(measured, part) + page_mismatch(ctx.deps.kdb, asked or part.link, measured)
        if problems:
            raise ModelRetry("The mesh does not match the part you expected: " + "; ".join(problems) + ". Find what "
                             "went wrong in FreeCAD, fix the part, export it again and answer again.")
        cad = ctx.deps.repo / "cad"
        cad.mkdir(exist_ok=True)
        stem = Path(asked or part.link).stem
        for src, suffix in ((part.fcstd, ".FCStd"), (part.mesh, ".stl")):
            shutil.copyfile(host_path(ctx.deps, src), cad / f"{stem}{suffix}")
        return part

    return agent


def page_mismatch(kdb: Path, link: str, m: solid.Measure) -> list[str]:
    """The mesh's volume against the tube the Link page itself describes (pi/4 (od^2 - id^2) length, whatever its
    rotation), so a mesh of another link, or an expectation worked out from another page, is refused."""
    K.use(kdb)
    try:
        od, wall, length = (K.si(link, n) * 1000 for n in ("tube_od", "tube_wall", "length"))
    except K.KdbError:
        return []                                                     # not a tube page: the agent's own expectation stands
    want = math.pi / 4 * (od ** 2 - (od - 2 * wall) ** 2) * length
    if abs(m.volume - want) > VOLUME_TOLERANCE * want:
        return [f"its volume is {m.volume:.1f} mm^3 but {link} describes a tube of {want:.1f} mm^3 "
                f"(od {od:g}, wall {wall:g}, length {length:g} mm)"]
    return []


def mismatches(m: solid.Measure, part: Part) -> list[str]:
    """What differs between the measured mesh and the part the agent expected."""
    if not m.closed:
        return ["the mesh is not closed, so it is not a solid"]
    out = []
    if m.pieces != 1:
        out.append(f"the mesh is {m.pieces} separate pieces, not one")
    if abs(m.volume - part.expected_volume_mm3) > VOLUME_TOLERANCE * max(part.expected_volume_mm3, 1.0):
        out.append(f"its volume is {m.volume:.1f} mm^3, not {part.expected_volume_mm3:.1f}")
    got, want = sorted(m.size), sorted(part.expected_size_mm)
    if any(abs(g - w) > SIZE_TOLERANCE for g, w in zip(got, want)):
        out.append(f"its bounding box is {' x '.join(f'{v:.1f}' for v in m.size)} mm, not "
                   f"{' x '.join(f'{v:.1f}' for v in part.expected_size_mm)}")
    if m.through_holes is not None and m.through_holes != part.expected_through_holes:
        out.append(f"it has {m.through_holes} through holes, not {part.expected_through_holes}")
    return out


def build_part(agent: Agent[Workspace, Part], repo: Path, kdb: Path, link: str) -> Part:
    try:
        where = placement(kdb, link)
    except K.KdbError as e:  # no DH rows to work the placement out from: the agent gets the page alone
        print(f"cad: no placement for {link}: {e}", file=sys.stderr)
        where = ""
    task = f"Model the link described on {link}. {where}".strip()
    return agent.run_sync(task, deps=Workspace(repo, kdb, link, time.time() - 1.0),
                          usage_limits=UsageLimits(request_limit=60)).output
