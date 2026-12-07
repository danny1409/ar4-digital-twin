# Motor CAD documents (branch `motor-cad`)

The project's own agent drew the physical motors in FreeCAD: `twin cad-motor jN` (`starter/twinagent/motor_cad.py`), the same
kind of run as the links (`twin cad`) and the gripper (`twin cad-gripper`): a Pydantic AI agent on the model in
`starter/kdb.toml` (DeepSeek through OpenRouter) with the FreeCAD MCP tools (`docker/run.sh twin-blwfish`), a tool that reads kDB
pages, and an output validator. No FreeCAD was written by hand. The motors are **CAD only**: `twin/build.py`, `skills/` and every
mass the twin uses are unchanged (checks below).

## What the agent was given, and what it had to do

- The motor page's cited quantities (`motors/jN.md`), through `read_page`, and a task built from them by `motor_cad.task()`:
  the parts to draw (a box per motor and gearbox section, a cylinder per shaft), each with its sketch offset and pad length as
  **expressions over the sheet's aliases**, and the bounding box and volume the whole must have.
- Each document must hold a spreadsheet labeled `kDB` with one row per quantity (`/motors/jN.md#frame_size`, ...), and every sketch
  dimension, pad length and offset along z bound to those rows by an expression. A typed number is rejected.
- The validator (`motor_cad.make_agent`, the same code as the later drift check, `scripts/motor_cad_check.py`) measures the exported
  STL (closed, one piece, volume and bounding box from the page) and audits the saved document (rows equal the kDB values, no typed
  number, J5's output named `Pad_lead_screw`). It sends the agent back with the problems, and copies the files to `cad/motors/`
  only when both pass.

## Step 1: the shaft quantities, ingested with citations

The product pages list the shafts, so the project's ingest agent re-read the page that carries them (`twin ingest <page> --pages N`,
rule extended in `starter/twinagent/ingest.py`). Each value is cited to its own line, with a bounding box and a highlight in
`kdb/annotated/`:

| Motor | Quote (product page) | Recorded |
|---|---|---|
| J1 | `Front Shaft Diameter: Φ8mm`, `Front Shaft Length: 21.5mm` (p4) | shaft_diameter 8 mm, shaft_length 21.5 mm |
| J2 | `Shaft Diameter: Φ14mm`, `Shaft Length: 35mm` (p2) | 14 mm, 35 mm |
| J3 | `Front Shaft Diameter: Φ8mm`, `Front Shaft Length: 21.5mm` (p4) | 8 mm, 21.5 mm |
| J4 | `Front Shaft Diameter: Φ7mm`, `Front Shaft Length: 20mm` (p4) | 7 mm, 20 mm |
| J5 | `Lead Screw Diameter: Φ8mm(0.315")`, `Lead Screw Length: 200mm(7.874")` (p2) | shaft_diameter 8 mm, shaft_length 200 mm (the **lead screw**) |
| J5 | `Rear Shaft Diameter: Φ5mm(0.197")`, `Rear Shaft Length: 13mm(0.512")` (p2) | rear_shaft_diameter 5 mm, rear_shaft_length 13 mm |
| J6 | `Front Shaft Diameter: Φ8mm`, `Front Shaft Length: 20mm` (p4) | 8 mm, 20 mm |

The ingest rewrote each motor page's body and dropped the "mounted on" sentence (a bug in `ingest._body`, found by the diff). It is
fixed there (rendered from the page's own `mount` and `mount_source`), with a regression test, and the six bodies were regenerated
with that code. Result against `main`: the 75 quantities that existed on the motor and link pages are identical, 14 are new (the
shaft rows), and the body masses are the same (every quantity on those pages compared with `git show main:<page>`).

## Step 2: the agent's runs

A first batch drew only boxes (motor, gearbox, and an unlabelled output end where the page's body length is longer: no shaft data
was in the kDB yet). It was replaced after Step 1 (requests 9 to 17, 21 to 53 s each, all accepted; not kept). The final runs
(`usage.json`, the agent's answers in `j1.json` ... `j6.json`):

| Motor | Parts drawn | Whole motor (mm) | Requests | Input / output tokens | Seconds |
|---|---|---|---|---|---|
| J1 | motor 39, gearbox 56, shaft Φ8 x 21.5 | 42 x 42 x 116.5 | 8 | 175 k / 2.5 k | 21 |
| J2 | motor 55, gearbox 73, shaft Φ14 x 35 | 57 x 57 x 163 | 13 | 295 k / 4.0 k | 35 |
| J3 | motor 39, gearbox 67, shaft Φ8 x 21.5 | 42 x 42 x 127.5 | 12 | 274 k / 3.3 k | 28 |
| J4 | motor 51, gearbox 41.5, shaft Φ7 x 20 | 28 x 28 x 112.5 | 15 | 347 k / 4.2 k | 35 |
| J5 | body 48, **lead screw** Φ8 x 200, rear shaft Φ5 x 13 | 42 x 42 x 261 | 17 | 416 k / 5.1 k | 45 |
| J6 | motor 28, gearbox 49.5, shaft Φ8 x 20 | 35 x 35 x 97.5 | 12 | 271 k / 3.1 k | 26 |

`mcp-calls-summary.txt` is the course's `twin-mcp-log summary` of the FreeCAD calls of all the motor runs since 22:10 (both batches
and J5's redraw): 210 tool calls, 31 of them failed and were retried by the agent (an attribute that does not exist on a
FreeCAD object, a cell address, a mesh call on a Body), the usual cost of the tools.

**J5's output is the lead screw.** The first final J5 document named its pad `Pad_shaft`. The check (`motor-cad.name`) reported it
(`scripts/motor_cad_check.py` before the redraw: one finding), the task text now says the output is a lead screw (a linear actuator
that drives the joint, long on purpose) and to name it `lead_screw`, and the agent redrew J5 (17 requests, 45 s): `Pad_lead_screw`,
0 findings.

## Step 3: the arm with the motors

`starter/twinagent/assemble_motors.py` (run with `freecadcmd`, then GUI-saved) opens `cad/ar4.FCStd` read-only, copies its parts, and
adds each `cad/motors/jN.FCStd` at the DH frame of the joint it drives at q = 0, which is where `twin/build.py` puts the motor's box.
It is saved to `cad/with-motors/ar4-with-motors.FCStd`: **not in `cad/`**, because the grader's `twin-sync` reads every document in
`cad/` and reports three findings for one that is not a link (checked with a throwaway copy, removed at once). Subfolders are not read
(`cad/gripper/` is the precedent). `assembly.txt` has the placements and an overlap report, nothing of which is in the simulation:

- What lies outside the twin's box (the shafts) passes through no other part, for J1 to J5: the links are thin placeholder tubes. This
  includes J5's 200 mm lead screw and its rear shaft (10 308 mm3 in all).
- J6's shaft goes 892 mm3 into the gripper's base block. The motor boxes have no collision shape and the shafts are not in the twin
  at all, so this is only what the drawing shows.

## Checks on the branch

- `git diff main -- twin/ skills/`: empty. Graded CAD (`cad/ar4.FCStd`, the links, the base, the gripper, their STLs): empty.
- Motor and link pages: 75 existing quantities identical to `main`, 0 changed, 14 new; body masses J1 to J6 0.602, 1.6114, 0.694,
  0.338, 0.45, 0.38 kg; the twin's mass (`scripts/twin_facts.py`) 4.344 kg and reach 0.6328 m, as on `main`.
- `docker/run.sh twin-sync` on `cad/`: 0 findings, 8 documents (the grader's check, with `cad/motors/` and `cad/with-motors/` present).
  `twin-sync cad/motors`: 0 findings, 6 documents.
- `scripts/precheck.sh`: passed, all steps, including okf-validate (0 errors) and okf-ground (0 errors) with the shaft citations and
  the restored mount sentences, twin-check unchanged, `check_skill` on both skills, and the three motor steps (`precheck.txt`).
- The installed skills on this branch, 512 episodes each (`chain-512.txt`): 70.7% on validation seed 12345, 67.2% on 54321, against
  69.6% on 2048 episodes of 54321.
- Tests: `starter/tests/test_motor_cad.py` (the plan for each motor from the kDB, the shaft sizes, the lead-screw naming, and the drift
  check on fixtures: a changed value, a typed number, a missing or foreign row, a missing sheet), `test_improve_tools.py` (the
  `motor-cad` findings get the FreeCAD tools only), `test_motors.py` (the mount sentence survives a body rebuild).
