"""ingest <document>: read the manual, a datasheet or a spreadsheet and add its numbers to the kDB.

What the starter does: it reads a PDF a few pages at a time, or a spreadsheet one sheet at a time,
with the extraction agent from kdb-tools. Its output is typed quantities, each with a unit from
twin_tools.units. A quantity read from text is a kdb_tools.agent.Quote and one read from a
spreadsheet is a kdb_tools.agent.CellValue, so the agent sends back any quote that is not on its
page and any cell that does not hold its value. What is yours: better instructions, which pages
to read, tables in the PDFs, merging the same part across documents, formulas for derived values
such as a joint's velocity limit, and writing the kDB pages, index, log and highlights.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import shutil
import sys
from pathlib import Path
from typing import Literal

import yaml
from kdb_tools import bundle as B
from kdb_tools import guard
from kdb_tools.annotate import highlight
from kdb_tools.ground import ground
from kdb_tools.locate import find_quote
from kdb_tools.validate import validate
from kdb_tools.agent import CellValue, Chunk, Quote, extraction_agent, pdf_chunks, sheet_chunks
from kdb_tools.config import Config, model_from

from pydantic_ai.usage import UsageLimits

from .pages import pdf_chunks_in, sheet_chunks_in
from .settings import settings
from kdb_tools.sheet import SUFFIXES as SHEETS
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from twin_tools.units import UNITS

Unit = Literal[tuple(UNITS)]


class Stated(BaseModel):
    entity: str = Field(description="the part the number belongs to, named as the document names it, such as J2")
    page_type: Literal["Joint", "Link", "Motor", "Gearbox", "Material", "Gripper"]
    name: str = Field(description="the quantity in snake_case, such as upper_limit, rated_torque, ratio or density")
    number: float = Field(description="the number the document states")
    unit: Unit = Field(description="its unit, written exactly as in the list")


class FromText(Quote, Stated):
    near: str | None = Field(default=None, description=(
        "only when the quoted text occurs more than once on the page: the text of the row label to the left of the "
        "value, such as MAX.PERMISSIBLE TORQUE(Nm), so the right occurrence is cited"))


GEARBOX_QUANTITIES = ("ratio", "efficiency", "max_torque")  # a Gearbox page holds nothing else


class FromCell(CellValue, Stated):
    pass


class Found(BaseModel):
    from_text: list[FromText] = Field(default_factory=list)
    from_cells: list[FromCell] = Field(default_factory=list)


INSTRUCTIONS = (
    "You read part of a document about the Annin Robotics AR4 robot arm and return every number that a simulation "
    "of the arm needs: joint limits, speeds, torques, gear ratios, masses, dimensions and material densities. "
    "Cite each number: from a PDF, one sentence copied word for word and its page; from a spreadsheet, the cell "
    "that holds it and the value exactly as the cell shows it.\n"
    "Naming rules:\n"
    "- The arm has six joints, J1 to J6. Skip J7 and anything about the linear track.\n"
    "- A Gearbox page holds one quantity, ratio: the reduction of the gearbox mounted on the motor, such as "
    "'motor gear box ratio'. Never put a pulley ratio or a total reduction on a Gearbox page.\n"
    "- A joint's pulley ratio and total reduction go on its Joint page, named pulley_ratio and total_reduction.\n"
    "- A joint driven by belts with no gearbox gets no Gearbox value.\n"
    "- Use page_type Gripper only for the servo gripper. Never file a joint or axis as the gripper.\n"
    "- Skip steps per revolution, steps per degree and steps per mm.\n"
    "- Skip per-degree and per-revolution conversion factors.\n"
    "- Joint limits are lower_limit and upper_limit; DH values are dh_alpha, dh_d and dh_a.\n"
    "- In the kinematic-model workbook (ar4-dh), rows 1 to 6 of the DH table are joints J1 to J6. Record each "
    "Theta cell (B13:B18) as dh_theta in rad; it is not an offset. Record the example joint angles C4:C9 as "
    "example_q in rad, rows 4 to 9 being J1 to J6 in order. Record alpha as dh_alpha (rad), d as dh_d (mm) and "
    "a as dh_a (mm), zeros included. Do not record dh_theta_offset and do not record joint limits from it.\n"
    "- For a motor or gearbox datasheet, the entity is the joint it drives (J1 to J6), not the part number. "
    "Name the motor's holding torque holding_torque, and the gearbox's efficiency (unit 1) and max permissible "
    "torque efficiency and max_torque. File only the row 'MAX PERMISSIBLE TORQUE' as max_torque, never 'MOMENT "
    "PERMISSIBLE TORQUE'. A percentage efficiency is a fraction with unit 1 (94% is 0.94). Skip the gear ratio. "
    "In these tables the row label and its value are separate cells, so quote the value cell alone; when the "
    "same number appears in several cells, set near to the row label to its left, such as "
    "MAX.PERMISSIBLE TORQUE(Nm) or EFFICIENCY, so the right cell is cited.\n"
    "- A StepperOnline product page (the document name ends in product-page and starts with the joint, such as "
    "j3-...): entity that joint (J3), page_type Motor. Record only these, each quoting its own line: weight, the "
    "net weight from the line 'Weight: ...' (unit g or kg exactly as written: 'Weight: 694g' is 694 g, 'Weight: "
    "0.38kg' is 0.38 kg; never a Gross Weight, a package or shipping weight); frame_size in mm, the side of the "
    "square frame ('Frame Size: 42 x 42mm' or 'Frame Size(mm) Nema 17 (42 x 42)' is 42 mm); body_length in mm from "
    "'Body Length: ...'; motor_length and gearbox_length in mm from 'Motor Length: ...' and 'Gearbox Length: ...'; "
    "shaft_diameter and shaft_length in mm, the motor's output shaft, from 'Front Shaft Diameter: Φ8mm' and "
    "'Front Shaft Length: 21.5mm' (or 'Shaft Diameter: Φ14mm' and 'Shaft Length: 35mm'; the number after Φ is the "
    "diameter). For the lead-screw motor the output shaft is its lead screw: shaft_diameter from 'Lead Screw Diameter: "
    "Φ8mm(0.315\")' and shaft_length from 'Lead Screw Length: 200mm(7.874\")', in mm, ignoring the inches in "
    "brackets. Where the page has a rear shaft, rear_shaft_diameter and rear_shaft_length in mm from 'Rear Shaft "
    "Diameter: ...' and 'Rear Shaft Length: ...'. Quote each value's own line. Skip key-way, lead (pitch) and cable "
    "lengths, torques and currents, and every row of the tables comparing other models.\n"
    "- For a material datasheet, the entity is the alloy and temper, such as Aluminum 6061-T6, and page_type "
    "Material. Record only its density, in g/cm^3 (g/cc is the same unit). A property table's row label and value "
    "sit in separate cells, so quote the value cell alone, such as 2.7 g/cc.\n"
    "- The manual's note on the J4 main shaft (page 27) states an aluminum tube's outer diameter and wall thickness "
    "in inches. Record them as inch counts, not millimetres: entity profile, page_type Link, names tube_od_inches "
    "(1) and tube_wall_inches (0.035), unit 1, quoting '1” OD aluminum tube' and '.035” wall thickness'. Record "
    "nothing else from that page.\n"
    "- In driver-values.csv, column A names the joint and quantity; record column B as that quantity, with the "
    "unit in column C. Never record the commit, line or key columns.\n"
    "- Rows named gripper_<quantity>, in driver-values.csv and in gripper-measurements.csv, are about the servo "
    "gripper: entity gripper, page_type Gripper, the quantity named as in column A without the gripper_ prefix "
    "(pinion_teeth, pinion_tip_radius, jaw1_size_x, jaw_travel, open_servo_angle, ...), the number in column B and "
    "the unit in column C. Never record the other columns.\n"
    "- The DS3225 servo datasheet (page 2) is the gripper's servo: entity gripper, page_type Gripper. The gripper "
    "runs from 5 V, so use only the 5 V column: record servo_time_per_60deg in s from '0.16 sec/60°' and "
    "servo_stall_torque in kg cm from '24.5 kg-cm', each quoting its value cell. Never use the 6.8 V column.\n"
    "- A PETG filament datasheet: entity PETG, page_type Material, density only, quoting the value cell such as "
    "'1.27 g/cm3' (the unit is g/cm^3).\n"
    "Tools: the document you are reading is named on the first line of the prompt. Extract only from the text "
    "in the prompt, and use the tools only to check a citation you have already chosen, in that document. "
    "Never search other documents."
)  # yours to improve


REQUESTS_PER_CHUNK = 8  # a confused chunk fails fast instead of looping


def make_agent(model, root: Path | None = None, settings: dict | None = None) -> Agent[Chunk, Found]:
    """The chunk agent. Given the kDB root, it can also call find_quote, find_value, find_cell and check_pages."""
    return extraction_agent(model, Found, INSTRUCTIONS, root=root, settings=settings)


def chunks(document: Path, pages_per_chunk: int = 3, pages: list[int] | None = None, cells: dict | None = None):
    if document.suffix.lower() in SHEETS:
        if cells:
            return sheet_chunks_in(document, cells)
        return sheet_chunks(document)
    if pages:
        return pdf_chunks_in(document, pages, pages_per_chunk)
    return pdf_chunks(document, pages_per_chunk)


def ingest(root: Path, document: Path, cfg: Config, pages: list[int] | None = None,
           cells: dict | None = None) -> Found:
    document = upright(document)  # a rotated PDF is read, quoted and highlighted as its upright copy
    agent = make_agent(model_from(cfg), root, settings(cfg))
    found = Found()
    for chunk, prompt in chunks(document, pages=pages, cells=cells):
        prompt = f"Document: {document.stem}\n{prompt}"  # the name the tools know it by
        guard.check(prompt, cfg.context)
        out = agent.run_sync(prompt, deps=chunk, usage_limits=UsageLimits(request_limit=REQUESTS_PER_CHUNK)).output
        found.from_text += out.from_text
        found.from_cells += out.from_cells
    write_pages(root, document, found)
    return found


FOLDERS = {"Joint": "joints", "Link": "links", "Motor": "motors", "Gearbox": "gearboxes",
           "Material": "materials", "Gripper": "grippers"}
INDEX_ORDER = ["joints", "links", "motors", "gearboxes", "materials", "grippers"]
ACTOR = "twinagent ingest"


def _slug(text: str) -> str:
    """A file or id fragment: lower case, letters, digits and dashes."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"


def _page_rel(item: Stated) -> str:
    """kDB path of the page a quantity belongs on, such as gearboxes/j1.md for the J1 gearbox."""
    return f"{FOLDERS[item.page_type]}/{_slug(item.entity)}.md"


def _in_bundle(root: Path, document: Path) -> Path:
    """The document inside the kDB: as it is, or copied into documents/ when it lies outside."""
    if document.resolve().is_relative_to(root.resolve()):
        return document
    copy = root / "documents" / document.name
    copy.parent.mkdir(parents=True, exist_ok=True)
    if not copy.exists():
        shutil.copy2(document, copy)
    return copy


def _resource(root: Path, document: Path) -> str:
    """The document's path from the bundle root, with a leading /, as a source's resource."""
    return "/" + document.resolve().relative_to(root.resolve()).as_posix()


def _read(path: Path) -> tuple[dict, str]:
    """An existing page's frontmatter and body, or empty ones."""
    if not path.is_file():
        return {}, ""
    fm, body = B.split_frontmatter(path.read_text(encoding="utf-8"))
    return fm or {}, body


def _number(x: float) -> int | float:
    return int(x) if float(x).is_integer() else float(x)


def _cell_source(resource: str, document: Path, item: FromCell) -> dict:
    sid = _slug(f"{document.stem}-{item.sheet or ''}-{item.cell}")
    src = {"id": sid, "resource": resource}
    if item.sheet:
        src["sheet"] = item.sheet
    src.update(cell=item.cell.upper(), value=str(item.value))
    return src


def upright(document: Path) -> Path:
    """The document itself, or for a PDF with rotated pages a copy beside it, named <stem>-upright.pdf, with the
    rotation applied to the page content. A rotated page makes the highlights miss their quotes in okf-ground."""
    from pypdf import PdfReader, PdfWriter

    if document.suffix.lower() != ".pdf":
        return document
    reader = PdfReader(document)
    if not any((page.get("/Rotate") or 0) % 360 for page in reader.pages):
        return document
    out = document.with_name(f"{document.stem}-upright.pdf")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page).transfer_rotation_to_content()
    with open(out, "wb") as fh:
        writer.write(fh)
    return out


def _span_on_row(page, spans: list, label: str) -> list | None:
    """Of several occurrences of a quote, the one on the same row as the label and to its right, nearest first."""
    best = None
    for label_box in find_quote(page, label):
        for span in spans:
            if abs(span[1] - label_box[1]) <= 2 and span[0] >= label_box[2] - 1:
                gap = span[0] - label_box[2]
                if best is None or gap < best[0]:
                    best = (gap, span)
    return best[1] if best else None


def _quote_source(resource: str, document: Path, item: FromText, pdf) -> dict | str:
    """A sentence source with the quote's bbox on its page, or the reason there is none."""
    if not 1 <= item.page <= len(pdf.pages):
        return f"the document has no page {item.page}"
    if not any(ch.isdigit() for ch in item.quote):  # a row label states no number
        return f"quote {item.quote!r} holds no digit, so it cannot support the number; quote the value cell"
    page = pdf.pages[item.page - 1]
    spans = find_quote(page, item.quote)
    if not spans:
        return f"quote not found on page {item.page}"
    span = spans[0]
    if len(spans) > 1:
        span = _span_on_row(page, spans, item.near) if item.near else None
        if span is None:
            return (f"quote {item.quote!r} occurs {len(spans)} times on page {item.page} and "
                    + (f"none is on the row of {item.near!r}" if item.near else "no row label (near) was given"))
    digest = hashlib.sha1(item.quote.encode()).hexdigest()[:6]
    return {"id": _slug(f"{document.stem}-p{item.page}-{digest}"), "resource": resource, "page": item.page,
            "quote": item.quote, "bbox": [round(v, 2) for v in span]}


def _footnote(src: dict) -> str:
    if "cell" in src:
        where = f"sheet {src['sheet']}, cell {src['cell']}" if src.get("sheet") else f"cell {src['cell']}"
        return f"[^{src['id']}]: {src['resource']}, {where}: {src['value']}"
    return f"[^{src['id']}]: {src['resource']}, page {src['page']}: \"{src['quote']}\""


def _body(fm: dict) -> str:
    """A body that cites every source once: one list line per quantity, then the footnotes."""
    sources = {s["id"]: s for s in fm.get("sources", []) if isinstance(s, dict) and "id" in s}
    lines = [f"# {fm.get('title', '')}", ""]
    cited: list[str] = []
    for name, q in (fm.get("quantities") or {}).items():
        if "source" in q:
            mark = f"[^{q['source']}]"
            cited.append(q["source"])
        else:
            mark = f" = `{q.get('formula', '')}`"
        lines.append(f"- {name}: {q.get('value')} {q.get('unit')}{mark}")
    for sid in sources:  # sources no quantity uses still get cited, so none is left unused
        if sid not in cited:
            if sid == fm.get("mount_source") and fm.get("mount"):     # a motor's mount: the manual sentence that says it
                lines.append(f"- mounted on [{fm['mount'].split('/')[-1].removesuffix('.md')}]({fm['mount']})[^{sid}]")
            else:
                lines.append(f"- also stated in[^{sid}]")
            cited.append(sid)
    lines.append("")
    lines += [_footnote(sources[sid]) for sid in dict.fromkeys(cited) if sid in sources]
    return "\n".join(lines) + "\n"


def _write(path: Path, fm: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, default_flow_style=None, width=1000)
    path.write_text(f"---\n{text}---\n\n{body}", encoding="utf-8")


def _write_index(root: Path) -> None:
    """index.md at the bundle root, linking every concept page by folder."""
    b = B.load(root)
    by_folder: dict[str, list[B.Page]] = {}
    for page in b.concepts:
        by_folder.setdefault(page.rel.split("/")[0] if "/" in page.rel else "", []).append(page)
    folders = [f for f in INDEX_ORDER if f in by_folder] + sorted(f for f in by_folder if f not in INDEX_ORDER)
    lines = ["# AR4 kDB", ""]
    for folder in folders:
        lines += [f"## {folder or 'pages'}", ""]
        for page in sorted(by_folder[folder], key=lambda p: p.rel):
            title = (page.frontmatter or {}).get("title") or page.rel
            lines.append(f"- [{title}](/{page.rel})")
        lines.append("")
    (root / "index.md").write_text("\n".join(lines), encoding="utf-8")


def _append_log(root: Path, entries: list[str]) -> None:
    """Add entries to log.md under today's date heading."""
    log = root / "log.md"
    text = log.read_text(encoding="utf-8") if log.is_file() else "# Log\n"
    today = f"## {dt.date.today().isoformat()}"
    headings = re.findall(r"^## .+$", text, re.MULTILINE)
    if not headings or headings[-1].strip() != today:
        text = text.rstrip("\n") + f"\n\n{today}\n"
    text = text.rstrip("\n") + "\n" + "\n".join(f"- {e}" for e in entries) + "\n"
    log.write_text(text, encoding="utf-8")


def write_pages(root: Path, document: Path, found: Found) -> list[str]:
    """Write found into the kDB: one page per part, merged with what the page already holds.

    Each quantity cites a source on its page. A quote gets its bbox from the PDF and a highlight in
    annotated/<document name>. index.md and log.md are rewritten. Returns the pages written, after
    printing the okf-validate and okf-ground findings on them."""
    root = Path(root)
    document = _in_bundle(root, Path(document))
    resource = _resource(root, document)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    pages: dict[str, tuple[dict, str]] = {}
    log: list[str] = []
    marks: list[tuple] = []

    def page_for(item: Stated) -> dict:
        rel = _page_rel(item)
        if rel not in pages:
            pages[rel] = _read(root / rel)
        fm = pages[rel][0]
        fm.setdefault("type", item.page_type)
        fm.setdefault("title", item.entity if item.page_type == "Joint" else f"{item.entity} {item.page_type.lower()}")
        fm.setdefault("quantities", {})
        fm.setdefault("sources", [])
        return fm

    def put(item: Stated, src: dict) -> bool:
        """Record the quantity and its source; False if it was left out."""
        if item.page_type == "Gearbox" and item.name not in GEARBOX_QUANTITIES:
            log.append(f"skipped {item.entity} {item.name}: a Gearbox page holds only {', '.join(GEARBOX_QUANTITIES)}")
            return False
        fm = page_for(item)
        old = fm["quantities"].get(item.name)
        new = {"value": _number(item.number), "unit": item.unit, "source": src["id"]}
        if old:
            old_src = next((s for s in fm["sources"] if s.get("id") == old.get("source")), None)
            if (old.get("value"), old.get("unit")) == (new["value"], new["unit"]):
                if old_src and old_src.get("resource") != src["resource"]:  # same number from another document
                    log.append(f"{_page_rel(item)}#{item.name}: {src['resource']} states the same value; "
                               f"kept the citation of {old_src['resource']}")
                    return False
            else:
                log.append(f"{_page_rel(item)}#{item.name}: {old.get('value')} {old.get('unit')} replaced by "
                           f"{new['value']} {new['unit']} from {src['id']}")
        if src["id"] not in {s.get("id") for s in fm["sources"]}:
            fm["sources"].append(src)
        fm["quantities"][item.name] = new
        return True

    for item in found.from_cells:
        put(item, _cell_source(resource, document, item))

    if found.from_text:
        import pdfplumber

        with pdfplumber.open(document) as pdf:
            for item in found.from_text:
                src = _quote_source(resource, document, item, pdf)
                if isinstance(src, str):
                    log.append(f"skipped {item.entity} {item.name}: {src}")
                    continue
                if put(item, src):
                    marks.append((src["page"], src["quote"], src["id"], src["bbox"]))
    if marks:
        hits = highlight(document, root / "annotated" / document.name, marks)
        log += [f"no highlight drawn for {m[2]}" for m, ok in zip(marks, hits) if not ok]

    for rel, (fm, _) in pages.items():
        fm["generated"] = {"by": ACTOR, "at": now}
        _write(root / rel, fm, _body(fm))
    _write_index(root)
    n = len(found.from_cells) + len(found.from_text)
    _append_log(root, [f"ingested {resource}: {n} quantities into {len(pages)} pages "
                       f"({', '.join(sorted(pages)) or 'none'})"] + log)

    for line in log:
        if line.startswith("skipped"):
            print(f"ingest {line}", file=sys.stderr)
    written = sorted(pages)
    for report in (validate(root, pages=written), ground(root, pages=written)):
        for f in report.findings:
            where = f"{f.path} [{f.source_id}]" if f.source_id else f.path
            print(f"{report.tool} {f.level.upper()} {f.rule} {where}: {f.message}", file=sys.stderr)
    return written
