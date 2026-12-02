"""twin improve: the self-improvement loop. The checks' findings go back to the agent, which fixes the kDB or the CAD.

    cd starter && uv run twin --kdb ../kdb --repo .. improve --rounds 3 --min-credit 0.5

Each round:
1. Gather findings: okf-validate, okf-ground, twin-sync and twin-check (their --json reports, errors only), and this
   project's own checks against cited facts: every cited value appears in its own quote or cell, the twin's total mass
   against the manual's robot weight (p360, 12.25 kg) and its reach against the manual's (p360, 62.9 cm), measured by
   scripts/twin_facts.py in the container, which also confirms both quotes are on that page.
2. If there are none, stop. If the OpenRouter key has less credit left than --min-credit (USD), stop.
3. Give the findings to the fix agent (Pydantic AI, the model in kdb.toml). Its tools are the ones the project already
   uses to make the kDB and the CAD: re-reading a document into the kDB (twin ingest, with citations), the derive commands
   (formulas over cited values), rebuilding a link or gripper document in FreeCAD over MCP (twin cad), re-assembling and
   GUI-saving the CAD. It never types a number into the kDB. It applies one fix per finding, or says why it cannot and what
   source would be needed, and reports each with its reason.
4. Re-check, and log the round to logs/improve/round-N.json and logs/improve/log.md: each finding, the agent's change and
   reason, and whether the finding is gone afterwards.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Literal

import yaml
from kdb_tools.config import Config, model_from
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.usage import UsageLimits

from . import cad, dh, dims, effort, freecad, gripper, gripper_cad, ingest, limits, pages
from .settings import settings

MASS_RATIO = 0.5          # the twin's mass below this share of the manual's robot weight is a finding
REACH_TOLERANCE = 0.05    # relative
EFFORT_RULES = {5: "motor_direct"}                                   # as first derived: J5 is a lead screw (NOTES.md)
LIMITS = ("ar4-dh.xlsm", "Sheet1", "A4", "A9")                       # the workbook cells the joint ranges are parsed from


class Finding(BaseModel):
    id: str
    source: str
    rule: str
    where: str
    message: str
    evidence: str = ""

    def key(self) -> tuple[str, str, str]:
        return (self.source, self.rule, self.where)


class Fix(BaseModel):
    finding_id: str = Field(description="the id of the finding this fix is for")
    status: Literal["applied", "not_fixable"]
    action: str = Field(description="the tools you called and what they changed, or nothing")
    reason: str = Field(description="why this fix, or why the finding cannot be fixed and what source would be needed")


class Fixes(BaseModel):
    fixes: list[Fix]


# -- findings -----------------------------------------------------------------------------------------------------------
def _json_report(repo: Path, args: list[str]) -> dict:
    out = subprocess.run(["docker/run.sh", *args], cwd=repo, capture_output=True, text=True)
    text = out.stdout
    start = text.find("{")
    try:
        return json.loads(text[start:]) if start >= 0 else {"findings": [], "error": out.stderr[-400:]}
    except json.JSONDecodeError:
        return {"findings": [], "error": f"unreadable report: {text[-300:]}"}


def _tool_findings(repo: Path) -> list[Finding]:
    out = []
    for tool, args in (("okf-validate", ["okf-validate", "kdb", "--json"]), ("okf-ground", ["okf-ground", "kdb", "--json"]),
                       ("twin-sync", ["twin-sync", "cad", "--json"]), ("twin-check", ["twin-check", "twin/build.py", "--json"])):
        rep = _json_report(repo, args)
        if rep.get("error"):
            out.append(Finding(id="", source=tool, rule="tool.failed", where="", message=rep["error"]))
        for f in rep.get("findings", []):
            if f.get("level", "error") != "error":
                continue
            out.append(Finding(id="", source=tool, rule=str(f.get("rule", "")), where=str(f.get("path", "")),
                               message=str(f.get("message", "")), evidence=json.dumps(f)[:500]))
    return out


def _numbers(text: str) -> list[float]:
    """The numbers a quote states (".035" included); a percentage also as its fraction (96% is 0.96)."""
    text = text.replace(",", "")
    out = []
    for m in re.finditer(r"-?(?:\d+(?:\.\d+)?|\.\d+)(\s*%)?", text):
        v = float(m.group(0).rstrip("% ").strip())
        out.append(v)
        if m.group(1):
            out.append(v / 100.0)
    return out


def _quote_findings(kdb: Path) -> list[Finding]:
    """A cited value must be one of the numbers in its own quote, or its cell's value (okf-ground checks that the quote is
    in the document; this checks that the value is the quote's)."""
    out = []
    for page in sorted(kdb.rglob("*.md")):
        if page.parent.name in ("documents", "annotated") or page.name in ("index.md", "log.md"):
            continue
        text = page.read_text()
        if not text.startswith("---"):
            continue
        fm = yaml.safe_load(text.split("---", 2)[1]) or {}
        sources = {s.get("id"): s for s in fm.get("sources", []) if isinstance(s, dict)}
        for name, q in (fm.get("quantities") or {}).items():
            if not isinstance(q, dict) or "source" not in q or not isinstance(q.get("value"), (int, float)):
                continue
            src = sources.get(q["source"], {})
            stated = _numbers(str(src.get("quote", ""))) if "quote" in src else _numbers(str(src.get("value", "")))
            if stated and not any(abs(v - q["value"]) <= 1e-6 * max(1.0, abs(v)) for v in stated):
                rel = page.relative_to(kdb).as_posix()
                out.append(Finding(id="", source="sanity", rule="value.not-in-quote", where=f"{rel}#{name}",
                                   message=f"{name} is {q['value']} but its source {q['source']} states {stated}",
                                   evidence=json.dumps(src)[:400]))
    return out


def _fact_findings(repo: Path) -> list[Finding]:
    out = subprocess.run(["docker/run.sh", "python", "scripts/twin_facts.py"], cwd=repo, capture_output=True, text=True)
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        return [Finding(id="", source="sanity", rule="tool.failed", where="scripts/twin_facts.py", message=out.stderr[-400:])]
    d = json.loads(lines[-1])
    facts = {f["name"]: f for f in d["facts"]}
    found = []
    for f in d["facts"]:
        if not f["quote_found"]:
            found.append(Finding(id="", source="sanity", rule="fact.not-on-page", where=f"{f['document']} p{f['page']}",
                                 message=f"the quote for {f['name']} is not on its page", evidence=f["quote"]))
    w, mass = facts["robot_weight"], d["mass"]["total_kg"]
    if mass < MASS_RATIO * w["value"]:
        found.append(Finding(id="", source="sanity", rule="mass.gap", where="twin/build.py (all bodies)",
                             message=f"the twin weighs {mass:.3f} kg; the manual states {w['value']} kg "
                                     f"({w['document']} p{w['page']}: \"{w['quote']}\")",
                             evidence=json.dumps(d["mass"]["bodies"])))
    r, reach = facts["reach"], d["reach_m"]
    if abs(reach - r["value"]) > REACH_TOLERANCE * r["value"]:
        found.append(Finding(id="", source="sanity", rule="reach.mismatch", where="joints/*.md (DH rows)",
                             message=f"the twin reaches {reach:.3f} m; the manual states {r['value']} m "
                                     f"({r['document']} p{r['page']}: \"{r['quote']}\")"))
    return found


def gather(repo: Path, kdb: Path) -> list[Finding]:
    found = _tool_findings(repo) + _quote_findings(kdb) + _fact_findings(repo)
    for i, f in enumerate(found, 1):
        f.id = f"F{i}"
    return found


# -- the fix agent ------------------------------------------------------------------------------------------------------
INSTRUCTIONS = """\
You maintain the AR4 digital twin's kDB (kdb/, every value cited) and its FreeCAD documents (cad/). You are given findings
from the checks. For each finding, choose one fix and apply it with your tools, then report it with its reason.

Rules:
- Never type a number into the kDB. A value may come only from re-reading its cited document (reingest), from a derive
  command (formulas over cited values), or, for CAD, from rebuilding a document from the kDB.
- A wrong or missing cited value: reingest the document its source names, on the page or cells it cites (read the page
  first to see the source). A missing joint limit: rewrite_joint_limits. A wrong formula quantity: the matching derive.
- A CAD document out of sync with the kDB (twin-sync sync.value, sync.free, sync.export): rebuild_link_cad for that link
  (or rebuild_gripper_cad), then assemble_and_guisave. A document saved without the GUI: assemble_and_guisave.
- If no tool can fix a finding from the allowed sources (for example the twin's mass against the manual's weight, which
  needs bodies and masses no allowed document gives), report it as not_fixable and say what source would be needed.
- Fix each finding once. Afterwards you may call recheck to see whether your fixes took.
"""


class Deps(BaseModel):
    repo: Path
    kdb: Path
    config_path: Path
    model_config = {"arbitrary_types_allowed": True}


def make_agent(cfg: Config) -> Agent[Deps, Fixes]:
    agent = Agent(model_from(cfg), deps_type=Deps, output_type=Fixes, instructions=INSTRUCTIONS, retries=3,
                  model_settings=settings(cfg) or None)

    @agent.tool
    def read_page(ctx: RunContext[Deps], page: str) -> str:
        """A kDB page's text, such as materials/aluminum-6061-t6.md (pages only: not documents or CAD files)."""
        path = ctx.deps.kdb / page.lstrip("/")
        if path.suffix != ".md" or not path.is_file():
            return f"no kDB page {page}: give a page such as joints/j3.md (documents and CAD files are not readable here)"
        return path.read_text(errors="replace")

    @agent.tool
    def list_documents(ctx: RunContext[Deps]) -> list[str]:
        """The source documents in kdb/documents/."""
        return sorted(p.name for p in (ctx.deps.kdb / "documents").iterdir() if p.is_file())

    @agent.tool
    async def reingest(ctx: RunContext[Deps], document: str, pdf_pages: str | None = None, cells: str | None = None) -> str:
        """Re-read one document into the kDB with citations: a PDF's pages (such as "1" or "2-3") or a spreadsheet's or CSV's
        cells (such as "Sheet1!A4:A9"). Values already on the pages are replaced by what the document states."""
        doc = ctx.deps.kdb / "documents" / document
        if not doc.is_file():
            return f"no document {document}"
        cfg = _config(ctx.deps.config_path)
        try:
            found = await _in_thread(lambda: ingest.ingest(ctx.deps.kdb, doc, cfg,
                                                           pages=pages.parse_pages(pdf_pages) if pdf_pages else None,
                                                           cells=pages.parse_cells(cells) if cells else None))
        except Exception as e:                                       # a failed tool is an answer for the agent, not a crash
            return f"reingest failed: {type(e).__name__}: {str(e)[:300]}"
        return f"{len(found.from_text)} quantities from text, {len(found.from_cells)} from cells"

    @agent.tool
    def rewrite_joint_limits(ctx: RunContext[Deps]) -> list[str]:
        """Re-parse every joint's lower and upper limit from the DH workbook's range strings, cited per cell."""
        doc, sheet, first, last = LIMITS
        try:
            return limits.write_ranges(ctx.deps.kdb, ctx.deps.kdb / "documents" / doc, sheet, first, last)
        except Exception as e:
            return [f"rewrite_joint_limits failed: {type(e).__name__}: {str(e)[:300]}"]

    @agent.tool
    def derive(ctx: RunContext[Deps], what: Literal["dh-offsets", "link-dims", "gripper-derive", "effort-limits"]) -> list[str]:
        """Re-write derived quantities as formulas over cited values."""
        k = ctx.deps.kdb
        try:
            return {"dh-offsets": lambda: dh.derive_theta_offsets(k), "link-dims": lambda: dims.derive_link_dims(k),
                    "gripper-derive": lambda: gripper.derive_gripper(k),
                    "effort-limits": lambda: effort.derive_effort_limits(k, EFFORT_RULES)}[what]()
        except Exception as e:
            return [f"derive {what} failed: {type(e).__name__}: {str(e)[:300]}"]

    @agent.tool
    async def rebuild_link_cad(ctx: RunContext[Deps], link: str) -> str:
        """Rebuild one link's FreeCAD document and mesh from its kDB page with the CAD agent (FreeCAD over MCP), such as
        "link-2". Run assemble_and_guisave afterwards."""
        cfg = _config(ctx.deps.config_path)
        page = f"links/{link.removesuffix('.md').split('/')[-1]}.md"

        def build():
            tools = freecad.toolset(_freecad_command(ctx.deps.config_path), cwd=str(ctx.deps.repo))
            return cad.build_part(cad.make_agent(model_from(cfg), tools, settings(cfg)), ctx.deps.repo, ctx.deps.kdb, page)

        try:
            return (await _in_thread(build)).model_dump_json()
        except Exception as e:
            return f"rebuild_link_cad failed: {type(e).__name__}: {str(e)[:300]}"

    @agent.tool
    async def rebuild_gripper_cad(ctx: RunContext[Deps], part: Literal["base", "jaw1", "jaw2"]) -> str:
        """Rebuild one gripper part's document in cad/gripper/ from the Gripper page."""
        cfg = _config(ctx.deps.config_path)

        def build():
            tools = freecad.toolset(_freecad_command(ctx.deps.config_path), cwd=str(ctx.deps.repo))
            return gripper_cad.build_part(gripper_cad.make_agent(model_from(cfg), tools, part, settings(cfg)), ctx.deps.repo,
                                          ctx.deps.kdb, part)

        try:
            return (await _in_thread(build)).model_dump_json()
        except Exception as e:
            return f"rebuild_gripper_cad failed: {type(e).__name__}: {str(e)[:300]}"

    @agent.tool
    def assemble_and_guisave(ctx: RunContext[Deps]) -> str:
        """Re-assemble cad/ar4.FCStd from the link documents and save every document with GUI FreeCAD."""
        a = subprocess.run(["docker/run.sh", "freecadcmd", "/work/starter/twinagent/assemble.py"], cwd=ctx.deps.repo,
                           capture_output=True, text=True)
        g = subprocess.run(["docker/run.sh", "twin-guisave"], cwd=ctx.deps.repo, capture_output=True, text=True)
        return f"assemble exit {a.returncode}; guisave exit {g.returncode}: {g.stdout[-300:]}"

    @agent.tool
    def recheck(ctx: RunContext[Deps]) -> list[dict]:
        """Run every check again and return the findings that remain."""
        return [f.model_dump(exclude={"evidence"}) for f in gather(ctx.deps.repo, ctx.deps.kdb)]

    return agent


async def _in_thread(fn):
    """Run a function that starts its own agent run (the ingest and CAD agents) in a fresh worker thread. A tool may not call
    run_sync inside an agent run; a plain thread pool does not copy the run's context, so the inner run is its own."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return await asyncio.get_running_loop().run_in_executor(pool, fn)


def _config(path: Path) -> Config:
    from kdb_tools import config

    return config.load(path)


def _freecad_command(path: Path) -> list[str]:
    import tomllib

    return list(tomllib.loads(Path(path).read_text()).get("freecad", ["docker/run.sh", "twin-blwfish"]))


def credit_left(cfg: Config) -> float | None:
    """USD left on the OpenRouter key, when it has a limit; None when unknown (no limit, or not OpenRouter)."""
    if "openrouter.ai" not in cfg.base_url:
        return None
    req = urllib.request.Request(cfg.base_url.rstrip("/") + "/key", headers={"Authorization": f"Bearer {cfg.api_key}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r).get("data", {})
    except Exception:
        return None
    return data.get("limit_remaining")


# -- the loop -----------------------------------------------------------------------------------------------------------
def improve(repo: Path, kdb: Path, config_path: Path, rounds: int = 3, min_credit: float = 0.5,
            request_limit: int = 40) -> list[dict]:
    cfg = _config(config_path)
    logs = repo / "logs" / "improve"
    logs.mkdir(parents=True, exist_ok=True)
    md = logs / "log.md"
    if not md.exists():
        md.write_text("# twin improve\n\nEach round: the findings, the agent's fix for each, and whether it is gone afterwards.\n")
    history = []
    findings = gather(repo, kdb)
    unfixable: set[tuple[str, str, str]] = set()                       # findings the agent has judged not fixable
    for r in range(1, rounds + 1):
        record = {"round": r, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "findings": [f.model_dump() for f in findings]}
        credit = credit_left(cfg)
        record["credit_left_usd"] = credit
        if not findings:
            record["result"] = "no findings"
        elif all(f.key() in unfixable for f in findings):
            record["result"] = "stopped: only findings the agent has already judged not fixable remain"
        elif credit is not None and credit < min_credit:
            record["result"] = f"stopped: {credit:.2f} USD left, under --min-credit {min_credit}"
        else:
            agent = make_agent(cfg)
            prompt = "Findings:\n" + "\n".join(json.dumps(f.model_dump()) for f in findings)
            try:
                run = agent.run_sync(prompt, deps=Deps(repo=repo, kdb=kdb, config_path=config_path),
                                     usage_limits=UsageLimits(request_limit=request_limit))
                record["fixes"] = [f.model_dump() for f in run.output.fixes]
                usage = run.usage() if callable(run.usage) else run.usage      # a method or a property, by version
                record["usage"] = {k: getattr(usage, k, None) for k in ("requests", "input_tokens", "output_tokens")}
            except Exception as e:                                     # logged, and the round is still re-checked
                record["fixes"], record["error"] = [], f"{type(e).__name__}: {str(e)[:400]}"
            (logs / f"round-{r}.json").write_text(json.dumps(record, indent=1, default=str))   # kept even if the re-check fails
            by_id = {f.id: f for f in findings}
            unfixable |= {by_id[x["finding_id"]].key() for x in record["fixes"]
                          if x.get("status") == "not_fixable" and x.get("finding_id") in by_id}
            after = gather(repo, kdb)
            gone = {f.key() for f in findings} - {f.key() for f in after}
            record["after"] = [f.model_dump(exclude={"evidence"}) for f in after]
            record["resolved"] = [f.id for f in findings if f.key() in gone]
            record["result"] = f"{len(record['resolved'])} of {len(findings)} findings resolved, {len(after)} remain"
            findings = after
        (logs / f"round-{r}.json").write_text(json.dumps(record, indent=1, default=str))
        _append_md(md, record)
        history.append(record)
        if record["result"] == "no findings" or record["result"].startswith("stopped"):
            break
        if findings and all(f.key() in unfixable for f in findings):   # nothing left the agent can act on: say so, stop
            history.append({"round": r + 1, "result": "stopped: only findings the agent judged not fixable remain"})
            _append_md(md, {"round": r + 1, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "result": "stopped: only findings the agent judged not fixable remain",
                            "findings": [f.model_dump() for f in findings]})
            break
    return history


def _append_md(md: Path, record: dict) -> None:
    lines = [f"\n## Round {record['round']} ({record['started']})\n", f"Result: {record['result']}.\n"]
    fixes = {f["finding_id"]: f for f in record.get("fixes", [])}
    resolved = set(record.get("resolved", []))
    for f in record["findings"]:
        fix = fixes.get(f["id"])
        lines.append(f"- **{f['id']}** `{f['source']}` `{f['rule']}` at `{f['where']}`: {f['message']}")
        if fix:
            lines.append(f"  - fix ({fix['status']}): {fix['action']}. Reason: {fix['reason']}")
        lines.append(f"  - afterwards: {'gone' if f['id'] in resolved else 'still there' if 'after' in record else 'not run'}")
    with md.open("a") as fh:
        fh.write("\n".join(lines) + "\n")
