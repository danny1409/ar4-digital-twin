"""The twin command: ingest, cad and links."""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

from kdb_tools import config, guard
from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded

from . import cad, dh, dims, effort, freecad, gripper, gripper_cad, ingest, limits, links, motor_cad, pages
from .settings import settings

DEFAULT_FREECAD = ["docker/run.sh", "twin-blwfish"]


def freecad_command(path: Path) -> list[str]:
    raw = tomllib.loads(Path(path).read_text())
    return list(raw.get("freecad", DEFAULT_FREECAD))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="twin")
    p.add_argument("--kdb", type=Path, default=Path("kdb"), help="the kDB bundle")
    p.add_argument("--config", type=Path, default=Path("kdb.toml"))
    p.add_argument("--repo", type=Path, default=Path("."), help="the project repository, mounted at /work in the container")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest", help="add the numbers in one document to the kDB")
    i.add_argument("document", type=Path)
    i.add_argument("--pages", help="PDF pages to read, such as 30-45,60 (default: every page)")
    i.add_argument("--cells", help="spreadsheet ranges to read, such as Sheet1!A4:A9,Sheet1!A12:E18 (default: every cell)")
    c = sub.add_parser("cad", help="model one link in FreeCAD from its kDB page")
    c.add_argument("link", help="the Link page, such as links/link-2.md")
    im = sub.add_parser("improve", help="the self-improvement loop: check findings go to the agent, which fixes them")
    im.add_argument("--rounds", type=int, default=3)
    im.add_argument("--min-credit", type=float, default=0.5, help="stop when the OpenRouter key has less USD left")
    im.add_argument("--findings-only", action="store_true", help="gather and print the findings; change nothing")
    cg = sub.add_parser("cad-gripper", help="model one gripper part in FreeCAD from the Gripper page, into cad/gripper/")
    cg.add_argument("part", choices=["base", "jaw1", "jaw2"])
    cm = sub.add_parser("cad-motor", help="model one joint's motor in FreeCAD from its Motor page, into cad/motors/")
    cm.add_argument("joint", choices=[f"j{n}" for n in range(1, 7)])
    lk = sub.add_parser("links", help="write the Link pages and connect each joint to its parent and child")
    lk.add_argument("--material", required=True, help="the Material page every link names, such as materials/aluminum.md")
    sub.add_parser("dh-offsets", help="derive dh_theta_offset = dh_theta - example_q on every joint page")
    lm = sub.add_parser("limits", help="read joint ranges written as text in one spreadsheet column")
    lm.add_argument("document", type=Path)
    lm.add_argument("--sheet", required=True)
    lm.add_argument("first")
    lm.add_argument("last")
    sub.add_parser("link-dims", help="write the placeholder link geometry as formulas over cited values")
    sub.add_parser("gripper-derive", help="write the gripper's pitch radius, stroke, force and speed as formulas")
    ef = sub.add_parser("effort-limits", help="derive each joint's effort_limit from its motor and gearbox pages")
    ef.add_argument("--rule", action="append", default=[], metavar="JN=RULE",
                    help="such as J3=gearbox; rules are auto, motor, gearbox, skip")
    args = p.parse_args(argv)
    try:
        if args.cmd == "links":  # structure only: needs no model
            for rel in links.write_links(args.kdb, args.material):
                print(rel)
            return 0
        if args.cmd == "limits":  # parsed from the cells' own text: needs no model
            for rel in limits.write_ranges(args.kdb, args.document, args.sheet, args.first, args.last):
                print(rel)
            return 0
        if args.cmd == "gripper-derive":  # formulas over cited values: needs no model
            for rel in gripper.derive_gripper(args.kdb):
                print(rel)
            return 0
        if args.cmd == "link-dims":  # formulas over cited values: needs no model
            for rel in dims.derive_link_dims(args.kdb):
                print(rel)
            return 0
        if args.cmd == "effort-limits":  # a formula over cited values: needs no model
            rules = {}
            for r in args.rule:
                joint, eq, rule = r.partition("=")
                if not eq:
                    raise ValueError(f"'{r}' is not a rule such as J3=gearbox")
                rules[int(joint.strip().upper().lstrip("J"))] = rule.strip()
            for rel in effort.derive_effort_limits(args.kdb, rules):
                print(rel)
            return 0
        if args.cmd == "dh-offsets":  # a formula over cited values: needs no model
            for rel in dh.derive_theta_offsets(args.kdb):
                print(rel)
            return 0
        if args.cmd == "improve" and args.findings_only:  # the checks alone: needs no model
            from . import improve

            for f in improve.gather(args.repo.resolve(), args.kdb.resolve()):
                print(json.dumps(f.model_dump()))
            return 0
        cfg = config.load(args.config)
        if args.cmd == "improve":
            from . import improve

            for r in improve.improve(args.repo.resolve(), args.kdb.resolve(), args.config.resolve(), args.rounds, args.min_credit):
                print(f"round {r['round']}: {r['result']}")
            return 0
        if args.cmd == "ingest":
            page_list = pages.parse_pages(args.pages) if args.pages else None
            cell_ranges = pages.parse_cells(args.cells) if args.cells else None
            found = ingest.ingest(args.kdb, args.document, cfg, pages=page_list, cells=cell_ranges)
            print(f"{len(found.from_text)} quantities from text, {len(found.from_cells)} from cells")
        elif args.cmd == "cad-motor":
            tools = freecad.toolset(freecad_command(args.config), cwd=str(args.repo))
            agent = motor_cad.make_agent(config.model_from(cfg), tools, args.joint, settings(cfg))
            part = motor_cad.build_part(agent, args.repo.resolve(), args.kdb.resolve(), args.joint)
            print(part.model_dump_json(indent=1))
        elif args.cmd == "cad-gripper":
            tools = freecad.toolset(freecad_command(args.config), cwd=str(args.repo))
            agent = gripper_cad.make_agent(config.model_from(cfg), tools, args.part, settings(cfg))
            part = gripper_cad.build_part(agent, args.repo.resolve(), args.kdb.resolve(), args.part)
            print(part.model_dump_json(indent=1))
        else:
            tools = freecad.toolset(freecad_command(args.config), cwd=str(args.repo))
            agent = cad.make_agent(config.model_from(cfg), tools, settings(cfg))
            part = cad.build_part(agent, args.repo.resolve(), args.kdb.resolve(), args.link)
            print(part.model_dump_json(indent=1))
    except NotImplementedError as e:
        print(f"twin {args.cmd}: not written yet: {e}", file=sys.stderr)
        return 2
    except ModelHTTPError as e:  # the model server refused: say why in one line, not as a traceback
        body = e.body.get("message", e.body) if isinstance(e.body, dict) else e.body
        print(f"twin {args.cmd}: the model server answered {e.status_code}: {str(body)[:300]}", file=sys.stderr)
        return 1
    except (guard.PromptTooLong, config.ConfigError, ValueError, UsageLimitExceeded) as e:
        print(f"twin {args.cmd}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
