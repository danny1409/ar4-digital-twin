"""Motor bodies: where each motor bolts on (cited from the manual) and its mass and density, as formulas over cited values.

Two steps, both used by twin improve's fix agent:

cite_mount   motors/jN.md gets `mount: /links/<link>.md`, the link the motor's housing is bolted to (not the link the
             joint drives), with the manual sentence that says so as its source. The quote must be on that page of the
             manual and name a motor; the link must have a page. The motor's position inside that link is not in any
             text source (only in the photos), so the twin places it on the axis of the joint it drives (NOTES.md).

derive       on each motors/jN.md, from the product page's cited values (frame_size, and body_length, or motor_length
             plus gearbox_length, or, for the lead-screw motor, motor_length alone):
               envelope_length  the box's length along the joint axis (mm)
               bulk_density     weight / (frame_size^2 * envelope_length), for a geared unit (one with a Gearbox page)
                                whose page states a net weight (kg/m^3)
               body_mass        the stated weight (kg); where the page states none, the mean bulk_density of the geared
                                units times this motor's envelope (kg)
             and on the mount link's page (twin-check traces a link body's shape density to its own page):
               jN_motor_density body_mass / (frame_size^2 * envelope_length) (kg/m^3), so density x box volume is the mass
It invents no number: okf-validate recomputes every formula.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path

from kdb_tools.annotate import highlight

from .ingest import ACTOR, _append_log, _body, _number, _read, _slug, _write

JOINTS = 6
MANUAL = "documents/AR4-MK4-Robot-Manul-1.1.pdf"
MASS_UNITS = {"g": 0.001, "kg": 1.0}
_manual_text: dict[int, str] = {}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("–", "-").replace("—", "-").replace("’", "'").replace("”", '"')).strip().lower()


def manual_pages(root: Path) -> dict[int, str]:
    """The manual's text by page (read once per process)."""
    if not _manual_text:
        import pdfplumber

        with pdfplumber.open(Path(root) / MANUAL) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                _manual_text[i] = page.extract_text() or ""
    return _manual_text


def search_manual(root: Path, pattern: str, limit: int = 40) -> list[str]:
    """Lines of the manual matching a regular expression (case-insensitive), as 'p<page>: <line>'."""
    rx = re.compile(pattern, re.I)
    out = []
    for n, text in manual_pages(root).items():
        for line in text.splitlines():
            if rx.search(line):
                out.append(f"p{n}: {line.strip()}")
                if len(out) >= limit:
                    return out
    return out


def _with_mount_line(fm: dict) -> str:
    body = _body(fm)
    src = fm.get("mount_source")
    if not src:
        return body
    line = f"- mounted on [{fm['mount'].split('/')[-1].removesuffix('.md')}]({fm['mount']})[^{src}]"
    body = body.replace(f"- also stated in[^{src}]\n", "")
    head, sep, rest = body.partition("\n\n")
    lines = rest.split("\n")
    at = next((i for i, ln in enumerate(lines) if ln.startswith("[^")), len(lines))  # before the footnotes
    while at > 0 and lines[at - 1] == "":
        at -= 1
    lines.insert(at, line)
    return head + sep + "\n".join(lines)


def _highlight_atomic(root: Path, page: int, quote: str, sid: str, bbox: list[float]) -> bool:
    """Add the highlight to the manual's annotated copy through a temporary file that replaces it only once written and
    readable, so a failed or overlapping write never leaves a damaged copy (okf-ground reads every page through it)."""
    import os
    import shutil

    import pdfplumber

    dst = root / "annotated" / Path(MANUAL).name
    tmp = dst.with_name(dst.name + ".tmp")
    if dst.exists():
        shutil.copyfile(dst, tmp)
    try:
        ok = highlight(root / MANUAL, tmp, [(page, quote, sid, bbox)])[0]
        with pdfplumber.open(tmp) as pdf:                         # it must still read, and hold the new highlight
            ok = ok and len(pdf.pages) == len(manual_pages(root)) and bool(pdf.pages[page - 1].annots)
        if ok:
            os.replace(tmp, dst)
        return ok
    finally:
        tmp.unlink(missing_ok=True)


def cite_mount(root: Path, joint: int, link: str, page: int, quote: str) -> str:
    """Write the motor's mount link with its manual citation. Raises ValueError saying what is wrong."""
    from kdb_tools.locate import find_quote

    root = Path(root)
    if joint not in range(1, JOINTS + 1):
        raise ValueError("joint is 1 to 6")
    link = link.removesuffix(".md").split("/")[-1]
    if not (root / f"links/{link}.md").is_file():
        raise ValueError(f"there is no page links/{link}.md; links are base and link-1 to link-6")
    if "motor" not in quote.lower():
        raise ValueError("the quote must be the sentence that says where the motor (or its mount) is bolted, so it names the motor")
    text = manual_pages(root).get(page)
    if text is None:
        raise ValueError(f"the manual has no page {page}")
    if _norm(quote) not in _norm(text):
        raise ValueError(f"the quote is not on page {page} of the manual; copy it word for word (search_manual shows the lines)")
    import pdfplumber

    with pdfplumber.open(root / MANUAL) as pdf:
        spans = find_quote(pdf.pages[page - 1], quote)
    if not spans:
        raise ValueError(f"the quote is on page {page} but could not be located; quote one line or sentence exactly")
    path = root / f"motors/j{joint}.md"
    fm, _ = _read(path)
    if not fm:
        raise ValueError(f"motors/j{joint}.md does not exist; ingest the motor's product page first")
    sid = _slug(f"manual-p{page}-{hashlib.sha1(quote.encode()).hexdigest()[:6]}")
    old = fm.get("mount_source")
    fm["sources"] = [s for s in fm.get("sources", []) if s.get("id") != old or old == sid]
    if sid not in {s.get("id") for s in fm["sources"]}:
        fm["sources"].append({"id": sid, "resource": f"/{MANUAL}", "page": page, "quote": quote,
                              "bbox": [round(v, 2) for v in spans[0]]})
    previous = fm.get("mount")
    fm["mount"], fm["mount_source"] = f"/links/{link}.md", sid
    fm["generated"] = {"by": ACTOR, "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    _write(path, fm, _with_mount_line(fm))
    bbox = next(s["bbox"] for s in fm["sources"] if s.get("id") == sid)
    if not _highlight_atomic(root, page, quote, sid, bbox):
        raise ValueError(f"the mount is written but no highlight could be drawn for the quote on page {page}")
    _append_log(root, [f"motors/j{joint}.md: mounted on links/{link}.md, manual p{page}"
                       + (f" (was {previous})" if previous and previous != fm["mount"] else "")])
    return f"motors/j{joint}.md: mount /links/{link}.md, cited from manual p{page}"


def _q(fm: dict, name: str):
    q = (fm.get("quantities") or {}).get(name)
    return q if isinstance(q, dict) and isinstance(q.get("value"), (int, float)) else None


def _eval(formula: str, values: dict[str, float]) -> float:
    """The formula's value, computed the way kdb_tools.formula does (left to right, Python floats)."""
    expr = re.sub(r"(/[\w./-]+\.md)#(\w+)", lambda m: repr(float(values[f"{m.group(1)}#{m.group(2)}"])), formula)
    return float(eval(expr, {"__builtins__": {}}, {}))  # numbers and + - * / ** only, built here


def derive_motor_bodies(root: Path) -> list[str]:
    """Write envelope_length, bulk_density and body_mass on every motor page, and jN_motor_density on its mount link.
    Raises ValueError naming everything missing, before any page is changed."""
    root = Path(root)
    motors = {n: _read(root / f"motors/j{n}.md")[0] for n in range(1, JOINTS + 1)}
    problems: list[str] = []
    values: dict[str, float] = {}
    length: dict[int, str] = {}
    for n, fm in motors.items():
        m = f"/motors/j{n}.md"
        if not fm:
            problems.append(f"motors/j{n}.md does not exist")
            continue
        for name in ("frame_size", "body_length", "motor_length", "gearbox_length", "weight"):
            if (q := _q(fm, name)) is not None:
                values[f"{m}#{name}"] = q["value"]
        if _q(fm, "frame_size") is None or (_q(fm, "frame_size") or {}).get("unit") != "mm":
            problems.append(f"motors/j{n}.md has no frame_size in mm")
        if (w := _q(fm, "weight")) is not None and w.get("unit") not in MASS_UNITS:
            problems.append(f"motors/j{n}.md: weight is in '{w.get('unit')}', not g or kg")
        if _q(fm, "body_length"):
            length[n] = f"{m}#body_length"
        elif _q(fm, "motor_length") and _q(fm, "gearbox_length"):
            length[n] = f"{m}#motor_length + {m}#gearbox_length"
        elif _q(fm, "motor_length") and not (root / f"gearboxes/j{n}.md").is_file():
            length[n] = f"{m}#motor_length"                          # a motor with no gearbox, such as J5's lead screw
        else:
            problems.append(f"motors/j{n}.md has no body_length, nor motor_length and gearbox_length")
        if not fm.get("mount"):
            problems.append(f"motors/j{n}.md has no mount (cite the manual page it bolts on with cite_motor_mount)")
        elif not (root / fm["mount"].lstrip("/")).is_file():
            problems.append(f"motors/j{n}.md: mount {fm['mount']} is not a page")
    geared = [n for n in range(1, JOINTS + 1) if motors[n] and _q(motors[n], "weight") and n in length
              and (root / f"gearboxes/j{n}.md").is_file()]
    unweighed = [n for n in range(1, JOINTS + 1) if motors[n] and not _q(motors[n], "weight")]
    if unweighed and not geared:
        problems.append("no geared motor states a net weight, so there is no bulk density for "
                        + ", ".join(f"J{n}" for n in unweighed))
    if problems:
        raise ValueError("cannot derive the motor bodies: " + "; ".join(problems))

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    plan: dict[str, tuple[dict, list]] = {}                           # page -> (front matter, log lines)

    def put(rel: str, fm: dict, name: str, unit: str, formula: str, note: str):
        value = _eval(formula, values)
        key = f"/{rel}#{name}"
        values[key] = value
        fm.setdefault("quantities", {})[name] = {"value": _number(value), "unit": unit, "formula": formula}
        plan.setdefault(rel, (fm, []))[1].append(f"{rel}#{name}: {value:.6g} {unit} ({note})")

    vol = lambda m: f"({m}#frame_size * 0.001) ** 2 * (({length_of(m)}) * 0.001)"
    length_of = lambda m: f"{m}#envelope_length"
    for n in range(1, JOINTS + 1):
        rel, m = f"motors/j{n}.md", f"/motors/j{n}.md"
        put(rel, motors[n], "envelope_length", "mm", length[n], "box length along the joint axis")
    for n in geared:
        rel, m = f"motors/j{n}.md", f"/motors/j{n}.md"
        w = _q(motors[n], "weight")
        put(rel, motors[n], "bulk_density", "kg/m^3", f"{m}#weight * {MASS_UNITS[w['unit']]!r} / ({vol(m)})",
            "net weight over the frame x frame x length envelope")
    mean = "(" + " + ".join(f"/motors/j{k}.md#bulk_density" for k in geared) + f") / {len(geared)}"
    for n in range(1, JOINTS + 1):
        rel, m = f"motors/j{n}.md", f"/motors/j{n}.md"
        w = _q(motors[n], "weight")
        if w:
            put(rel, motors[n], "body_mass", "kg", f"{m}#weight * {MASS_UNITS[w['unit']]!r}", "the stated net weight")
        else:
            put(rel, motors[n], "body_mass", "kg", f"{mean} * {vol(m)}",
                "no weight stated: mean bulk density of " + ", ".join(f"J{k}" for k in geared) + " times the envelope")
    links: dict[str, dict] = {}
    for n in range(1, JOINTS + 1):
        m = f"/motors/j{n}.md"
        lrel = motors[n]["mount"].lstrip("/")
        lfm = links.setdefault(lrel, _read(root / lrel)[0])
        put(lrel, lfm, f"j{n}_motor_density", "kg/m^3", f"{m}#body_mass / ({vol(m)})",
            f"the J{n} motor box, mounted on this link")

    for rel, (fm, _) in plan.items():
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / rel, fm, _with_mount_line(fm) if rel.startswith("motors/") else _body(fm))
    _append_log(root, [f"derived motor bodies on {len(plan)} pages"] + [ln for _, (_, lines) in plan.items() for ln in lines])
    return sorted(plan)
