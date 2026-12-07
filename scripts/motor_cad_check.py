"""The motor CAD documents against the kDB: can they drift from the twin? Run in the course container (or anywhere twin_tools
imports):

    docker/run.sh python scripts/motor_cad_check.py            # prints findings; exits 1 if there is an error
    docker/run.sh python scripts/motor_cad_check.py --json     # {"findings": [...]}, for `twin improve`

cad/motors/jN.FCStd is the CAD drawing of the box twin/build.py adds for joint N's motor (frame_size x frame_size x
envelope_length, from motors/jN.md). Each document must keep that box tied to the kDB, so a motor page that changes cannot
leave an old drawing behind. This reads the saved documents (a zip with a Document.xml, no FreeCAD needed) and reports:

- motor-cad.missing    a motor page that names its mount has no document, or no STL beside it
- motor-cad.no-sheet   the document has no spreadsheet labeled kDB
- motor-cad.foreign    a row cites something other than the document's own motor page
- motor-cad.drift      a row's value is not the kDB's value (in mm), or its reference does not resolve
- motor-cad.unused     a quantity that build.py or the parts need (frame_size, envelope_length, and the lengths and
                       diameters of the motor, gearbox and shafts the page has) has no row
- motor-cad.typed      a sketch dimension, pad length or sketch offset is a typed number, not an expression over the rows
- motor-cad.name       a lead-screw motor's (J5) document does not call its output Pad_lead_screw
- motor-cad.mesh       the STL's bounding box is not the one the page's parts give (plan(): the twin's box centred on the
                       origin, the body flush to its +z face, the shafts beyond it)
- motor-cad.assembly   cad/with-motors/ar4-with-motors.FCStd, when present, does not place each motor where build.py puts
                       its box (the driven joint's DH frame at q = 0), or lacks one

Only twin/build.py's own values count: frame_size and envelope_length are what it reads (`si(page, ...)`).
"""

from __future__ import annotations

import json
import math
import re
import struct
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
USED_BY_BUILD = ("frame_size", "envelope_length")        # what twin/build.py's _add_motors reads for the box
DIMENSIONAL = {6, 7, 8, 9, 11, 18, 19}                    # Sketcher constraint types that carry a number (Distance .. Weight)
TOLERANCE = 1e-6                                          # relative, for a row against the kDB
MESH_TOLERANCE = 0.5                                      # mm on each face of the STL's bounding box
PLACE_TOLERANCE = 0.01                                    # mm and radians for the assembly's placements


def _finding(rule: str, path: str, message: str) -> dict:
    return {"level": "error", "rule": rule, "path": path, "message": message}


def kdb_values(kdb: Path, n: int) -> dict[str, float]:
    """The motor page's quantities in mm, as twin_tools.kdb.si reads them (it is what build.py uses)."""
    from twin_tools import kdb as K

    K.use(kdb)
    out = {}
    for name in ("frame_size", "envelope_length", "motor_length", "gearbox_length", "body_length", "shaft_diameter", "shaft_length",
                 "rear_shaft_diameter", "rear_shaft_length"):
        try:
            out[name] = K.si(f"motors/j{n}.md", name) * 1000.0
        except Exception:                                  # the page does not have that quantity
            pass
    return out


def is_lead_screw(kdb: Path, n: int) -> bool:
    """The motor's output is a lead screw, not a plain shaft: its shaft quantities cite 'Lead Screw ...' lines (J5, the linear
    actuator that drives the joint). Its document must call it that, so a 200 mm rod is not mistaken for an error."""
    page = kdb / "motors" / f"j{n}.md"
    return page.is_file() and re.search(r"quote:\s*['\"]?Lead Screw", page.read_text(errors="replace")) is not None


def plan(v: dict[str, float], lead_screw: bool = False) -> list[dict]:
    """The parts of one motor document, from the page's quantities in mm: boxes (frame x frame x length) and cylinders (a shaft).

    The Motor page gives lengths, not positions, so the layout is an assumption, made once here: the twin's box (frame_size x
    frame_size x envelope_length) is centred on the origin, the drawn body is flush against its +z face (the output face), and
    whatever length the page's envelope has beyond motor_length + gearbox_length stays undrawn at the -z end; the output shaft
    leaves the +z face, and a rear shaft, where the page has one, the body's -z end. A page with no shaft is drawn from the
    box's -z face: motor, gearbox and, when the envelope is longer than both, an output end for the rest (a block, not a shaft).
    Each part: name, kind ('box' or 'cylinder'), z_expr and h_expr (expressions over the sheet's aliases), z0 and h in mm,
    and for a cylinder d_expr and d."""
    f, length = v["frame_size"], v["envelope_length"]
    top = "kDB.envelope_length / 2"
    has_shaft = "shaft_diameter" in v and "shaft_length" in v
    if "motor_length" in v and "gearbox_length" in v:
        m, g = v["motor_length"], v["gearbox_length"]
        if m + g > length + 1e-6:
            raise ValueError("motor_length + gearbox_length is longer than envelope_length")
        if has_shaft:
            start_expr, start = f"{top} - kDB.motor_length - kDB.gearbox_length", length / 2 - m - g
            parts = [dict(name="motor", kind="box", z_expr=start_expr, h_expr="kDB.motor_length", z0=start, h=m),
                     dict(name="gearbox", kind="box", z_expr=f"{top} - kDB.gearbox_length", h_expr="kDB.gearbox_length",
                          z0=length / 2 - g, h=g)]
        else:
            start_expr, start = f"-{top}", -length / 2
            parts = [dict(name="motor", kind="box", z_expr=start_expr, h_expr="kDB.motor_length", z0=start, h=m),
                     dict(name="gearbox", kind="box", z_expr=f"{start_expr} + kDB.motor_length", h_expr="kDB.gearbox_length",
                          z0=start + m, h=g)]
            if length - m - g > 1e-6:
                parts.append(dict(name="output_end", kind="box", z_expr=f"{start_expr} + kDB.motor_length + kDB.gearbox_length",
                                  h_expr="kDB.envelope_length - kDB.motor_length - kDB.gearbox_length", z0=start + m + g,
                                  h=length - m - g))
    elif "motor_length" in v:                              # no gearbox (J5): one box, flush to the output face
        start_expr, start = f"{top} - kDB.motor_length", length / 2 - v["motor_length"]
        parts = [dict(name="body", kind="box", z_expr=start_expr, h_expr="kDB.motor_length", z0=start, h=v["motor_length"])]
    else:
        start_expr, start = f"-{top}", -length / 2
        parts = [dict(name="body", kind="box", z_expr=start_expr, h_expr="kDB.envelope_length", z0=start, h=length)]
    if has_shaft:
        parts.append(dict(name="lead_screw" if lead_screw else "shaft", kind="cylinder", z_expr=top, h_expr="kDB.shaft_length", z0=length / 2, h=v["shaft_length"],
                          d_expr="kDB.shaft_diameter", d=v["shaft_diameter"]))
    if "rear_shaft_diameter" in v and "rear_shaft_length" in v:
        parts.append(dict(name="rear_shaft", kind="cylinder", z_expr=f"{start_expr} - kDB.rear_shaft_length",
                          h_expr="kDB.rear_shaft_length", z0=start - v["rear_shaft_length"], h=v["rear_shaft_length"],
                          d_expr="kDB.rear_shaft_diameter", d=v["rear_shaft_diameter"]))
    return parts


def rows_needed(v: dict[str, float]) -> list[str]:
    """The sheet rows a document needs: the two build.py reads, and every quantity the parts' expressions use."""
    used = {"frame_size", "envelope_length"}
    for p in plan(v):
        for expr in (p["z_expr"], p["h_expr"], p.get("d_expr", "")):
            used |= set(re.findall(r"kDB\.(\w+)", expr))
    return sorted(used, key=lambda q: ("frame_size", "envelope_length", "motor_length", "gearbox_length", "shaft_diameter",
                                       "shaft_length", "rear_shaft_diameter", "rear_shaft_length").index(q))


def expected_solid(v: dict[str, float]) -> tuple[list[float], list[float], float]:
    """(min corner, max corner, volume) of the drawn motor, in mm, in its axis frame."""
    f, parts = v["frame_size"], plan(v)
    z0, z1 = min(p["z0"] for p in parts), max(p["z0"] + p["h"] for p in parts)
    volume = sum(f * f * p["h"] if p["kind"] == "box" else math.pi / 4 * p["d"] ** 2 * p["h"] for p in parts)
    return [-f / 2, -f / 2, z0], [f / 2, f / 2, z1], volume


def has_mount(kdb: Path, n: int) -> bool:
    page = kdb / "motors" / f"j{n}.md"
    return page.is_file() and bool(re.search(r"^mount:\s*\S", page.read_text(errors="replace"), re.M))


def _objects(fcstd: Path) -> dict[str, tuple[str, dict[str, ET.Element]]]:
    root = ET.fromstring(zipfile.ZipFile(fcstd).read("Document.xml"))
    types = {o.get("name"): o.get("type") for o in root.find("Objects").findall("Object")}
    out = {}
    for obj in root.find("ObjectData").findall("Object"):
        props = {p.get("name"): p for p in obj.find("Properties").findall("Property")}
        out[obj.get("name")] = (types.get(obj.get("name"), ""), props)
    return out


def _expressions(props: dict[str, ET.Element]) -> dict[str, str]:
    ee = props.get("ExpressionEngine")
    return {e.get("path").lstrip("."): e.get("expression") for e in ee.iter("Expression")} if ee is not None else {}


def sheet_rows(fcstd: Path) -> list[dict] | None:
    """The kDB spreadsheet's rows: {ref, value, alias, unit}; None when the document has no sheet labeled kDB."""
    for name, (kind, props) in _objects(fcstd).items():
        label = props.get("Label")
        if kind == "Spreadsheet::Sheet" and label is not None and label.find("String").get("value") == "kDB":
            cells = {c.get("address"): c for c in props["cells"].iter("Cell")}
            rows, i = [], 1
            while f"A{i}" in cells:
                text = lambda col: (cells[f"{col}{i}"].get("content") or "").lstrip("'") if f"{col}{i}" in cells else ""
                b = cells.get(f"B{i}")
                rows.append({"ref": text("A"), "value": (b.get("content") if b is not None else ""), "alias": (b.get("alias") if b is not None else ""),
                             "unit": text("C")})
                i += 1
            return rows
    return None


def check_document(fcstd: Path, kdb: Path, n: int) -> list[dict]:
    """Every problem with one motor document, against motors/jN.md as twin/build.py reads it."""
    where = fcstd.as_posix()
    rows = sheet_rows(fcstd)
    if rows is None:
        return [_finding("motor-cad.no-sheet", where, "the document has no spreadsheet labeled kDB")]
    page = f"/motors/j{n}.md"
    want = kdb_values(kdb, n)
    out, have = [], set()
    aliases = {r["alias"] for r in rows if r["alias"]}
    for r in rows:
        m = re.fullmatch(r"(/[\w/.-]+\.md)#(\w+)", r["ref"])
        if not m or m.group(1) != page:
            out.append(_finding("motor-cad.foreign", where, f"row {r['ref']!r} is not a quantity of {page}"))
            continue
        q = m.group(2)
        have.add(q)
        if q not in want:
            out.append(_finding("motor-cad.drift", where, f"{r['ref']} is not on the page now (the document still draws it)"))
            continue
        try:
            value = float(r["value"])
        except ValueError:
            out.append(_finding("motor-cad.drift", where, f"{r['ref']}: the row's value {r['value']!r} is not a number"))
            continue
        if abs(value - want[q]) > TOLERANCE * max(1.0, abs(want[q])):
            out.append(_finding("motor-cad.drift", where, f"{r['ref']} is {value:g} mm in the document but {want[q]:g} mm in the kDB"))
        if r["alias"] != q:
            out.append(_finding("motor-cad.typed", where, f"the row for {q} has alias {r['alias']!r}, not {q!r}"))
    if "frame_size" not in want or "envelope_length" not in want:
        return out + [_finding("motor-cad.drift", where, f"{page} has no frame_size and envelope_length, which build.py reads")]
    for q in rows_needed(want):
        if q not in have:
            out.append(_finding("motor-cad.unused", where, f"no row for {page}#{q}, which the box in twin/build.py or the parts need"))
    objects = _objects(fcstd)
    if is_lead_screw(kdb, n) and not any(o.startswith("Pad_lead_screw") for o in objects):
        out.append(_finding("motor-cad.name", where, "this motor's output is a lead screw (the page's Lead Screw Diameter and Length): "
                            "its pad must be named Pad_lead_screw, not shaft, so the 200 mm rod is not mistaken for an error"))
    for name, (kind, props) in objects.items():
        exprs = _expressions(props)
        if kind == "Sketcher::SketchObject":
            for c in props["Constraints"].iter("Constrain"):
                if int(c.get("Type")) in DIMENSIONAL and c.get("IsDriving", "1") == "1":
                    cname = c.get("Name") or ""
                    if not cname or f"Constraints.{cname}" not in exprs:
                        out.append(_finding("motor-cad.typed", where, f"{name}: a dimension ({cname or 'unnamed'}, "
                                            f"{float(c.get('Value')):g}) is a typed number, not an expression over the kDB rows"))
            off = props.get("AttachmentOffset")
            if off is not None:
                pl = off.find("PropertyPlacement")
                for axis in "xyz":
                    if abs(float(pl.get("P" + axis))) > 1e-9 and f"AttachmentOffset.Base.{axis}" not in exprs:
                        out.append(_finding("motor-cad.typed", where, f"{name}: the sketch offset along {axis} is a typed number"))
        elif kind == "PartDesign::Pad" and "Length" not in exprs:
            out.append(_finding("motor-cad.typed", where, f"{name}: the pad length is a typed number, not an expression"))
        for path, expr in exprs.items():
            bad = [a for a in re.findall(r"\bkDB\.(\w+)", expr) if a not in aliases]
            if bad:
                out.append(_finding("motor-cad.typed", where, f"{name}: {path} uses {', '.join(bad)}, which are not aliases in the kDB sheet"))
            if not re.search(r"\bkDB\.\w+", expr):
                out.append(_finding("motor-cad.typed", where, f"{name}: {path} = {expr!r} does not use the kDB sheet"))
    return out


def stl_bounds(path: Path) -> tuple[list[float], list[float]]:
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        pts = [[float(v) for v in ln.split()[1:4]] for ln in data.decode().splitlines() if ln.strip().startswith("vertex")]
    else:
        count = struct.unpack("<I", data[80:84])[0]
        pts = [list(struct.unpack_from("<3f", data, 84 + 50 * i + 12 + 12 * k)) for i in range(count) for k in range(3)]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def check_mesh(stl: Path, kdb: Path, n: int) -> list[dict]:
    want = kdb_values(kdb, n)
    if "frame_size" not in want or "envelope_length" not in want:
        return []
    wlo, whi, _ = expected_solid(want)
    lo, hi = stl_bounds(stl)
    if any(abs(a - b) > MESH_TOLERANCE for a, b in zip(lo + hi, wlo + whi)):
        return [_finding("motor-cad.mesh", stl.as_posix(),
                         f"its bounding box is ({', '.join(f'{v:.2f}' for v in lo)}) to ({', '.join(f'{v:.2f}' for v in hi)}) mm, "
                         f"not ({', '.join(f'{v:.2f}' for v in wlo)}) to ({', '.join(f'{v:.2f}' for v in whi)})")]
    return []


def _quat_to_matrix(q0: float, q1: float, q2: float, q3: float) -> list[list[float]]:   # FreeCAD stores x, y, z, w
    x, y, z, w = q0, q1, q2, q3
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def check_assembly(fcstd: Path, kdb: Path) -> list[dict]:
    """Each motor in the assembly sits at the DH frame of the joint it drives at q = 0 (frames[n-1]), where build.py puts it."""
    from twin_tools import dh, kdb as K

    K.use(kdb)
    frames = dh.frames([dh.row(f"joints/j{n}.md") for n in range(1, 7)], [0.0] * 6)
    objs, out = _objects(fcstd), []
    for n in range(1, 7):
        if not has_mount(kdb, n):
            continue
        entry = objs.get(f"j{n}_motor")
        if entry is None:
            out.append(_finding("motor-cad.assembly", fcstd.as_posix(), f"no object j{n}_motor"))
            continue
        pl = entry[1]["Placement"].find("PropertyPlacement")
        pos = [float(pl.get(k)) for k in ("Px", "Py", "Pz")]
        rot = _quat_to_matrix(*(float(pl.get(k)) for k in ("Q0", "Q1", "Q2", "Q3")))
        T = frames[n - 1]
        want_pos = [1000.0 * T[i][3] for i in range(3)]
        if any(abs(a - b) > PLACE_TOLERANCE for a, b in zip(pos, want_pos)):
            out.append(_finding("motor-cad.assembly", fcstd.as_posix(), f"j{n}_motor is at {[round(v, 2) for v in pos]} mm, "
                                f"not {[round(v, 2) for v in want_pos]} (DH frame {n - 1} at q = 0)"))
        if any(abs(rot[i][j] - T[i][j]) > PLACE_TOLERANCE for i in range(3) for j in range(3)):
            out.append(_finding("motor-cad.assembly", fcstd.as_posix(), f"j{n}_motor is turned differently from DH frame {n - 1} at q = 0"))
    return out


def check_all(repo: Path = REPO, kdb: Path | None = None) -> list[dict]:
    kdb = kdb or repo / "kdb"
    out = []
    for n in range(1, 7):
        if not has_mount(kdb, n):
            continue                                       # a motor with no mount is not in the twin, so it has no box to draw
        doc = repo / "cad" / "motors" / f"j{n}.FCStd"
        if not doc.is_file() or not doc.with_suffix(".stl").is_file():
            out.append(_finding("motor-cad.missing", doc.relative_to(repo).as_posix(),
                                f"motors/j{n}.md names its mount, so build.py adds its box, but {doc.relative_to(repo)} or its STL is missing"))
            continue
        out += check_document(doc, kdb, n) + check_mesh(doc.with_suffix(".stl"), kdb, n)
    asm = repo / "cad" / "with-motors" / "ar4-with-motors.FCStd"
    if asm.is_file():
        out += check_assembly(asm, kdb)
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    findings = check_all()
    if "--json" in args:
        print(json.dumps({"findings": findings}))
    else:
        for f in findings:
            print(f"{f['level']} {f['rule']} {f['path']}: {f['message']}")
        print(f"{len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
