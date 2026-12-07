# AR4 digital twin

A simulation twin of the Annin AR4 robot arm, built only from its documents, for the NJIT robotics course. The course's own README
(the task, the grading and the tools) is in [docs/COURSE_README.md](docs/COURSE_README.md). This file describes this submission.
Source decisions and history are in [NOTES.md](NOTES.md); every number below has its evidence in [docs/results/](docs/results/README.md)
or the log named beside it.

## Overview

Agents written for this project read the manual, the motor and gearbox datasheets, the product pages and Annin's workbook into a
**kDB** (`kdb/`: 28 pages and 203 quantities, each citing the sentence or cell that states it, or a formula over cited quantities),
then drew the arm in **FreeCAD over MCP** (`cad/`: links, gripper, motors, one document each, parametric in a spreadsheet bound to the
kDB). `twin/build.py` assembles the **Newton** model from the kDB and the meshes. A pick skill and a place skill were trained with PPO
on it, and a **PDDL** plan run by an executor and a judge decides each episode. A **self-improvement loop** (`twin improve`) feeds the
checks' findings back to an agent that fixes the kDB or the CAD. The twin weighs 4.344 kg against the manual's 12.25 kg
([why](#twin)), and the installed skills pick and place the cube in about 69% of episodes.

![Four chained successes (selected, not a random sample); media/README.md says how it was recorded](media/chain-successes.gif)

More recordings, each a GIF and a 1080p MP4 ([media/README.md](media/README.md)): [the first four worlds, whatever happened](media/chain.mp4)
(one of four succeeded) and [four pick failures, selected](media/pick-failures.mp4).

### Results

Chained success is the judge's rate over episodes in which the executor ran pick then place. 2048 episodes unless stated.
Evidence: [docs/results/](docs/results/README.md).

| | **Installed pair** (pick 1275, place 700; twin with motors) | v1 pair (tag `v1-submission`; twin without motors) | Course reference |
|---|---|---|---|
| Chained, seed 54321 | **69.6%** (a second run: 69.5%) | 72.9% | 63% |
| Chained, seed 77777 (fresh: nothing selected on it) | **68.9%** | 72.3% | |
| Chained, practice seed 30000, 512 episodes, used once | **72.1%** | not kept | |
| Pick hands over (seed 54321 / 77777 / practice) | 72.0% / 71.0% / 73.8% | 76.1% / 75.9% / not kept | |
| Place lands its handover (same seeds) | 96.7% / 97.0% / 97.6% | 95.9% / 95.2% / not kept | |

- The v1 skills on the twin with motors chain **5.6%** (`before-after-seed54321-2048.txt`), which is why the skills were retrained. The
  installed pair scores 3 to 4 points below v1 on the lighter twin the v1 skills were trained for, on both seeds; the tasks differ, so read
  them on the same twin: 5.6% before retraining, 69.6% after.
- The course's reference chain is 63% ([docs/pipeline-guide.md](docs/pipeline-guide.md), "the 63% skill"). GPU contacts are not
  deterministic: the same skills on the same episodes differ by 2 to 3 points between runs, so smaller differences are noise.
- The merge rule was fixed before the retraining result: 65% or more on seed 54321 merges the motor version. It met it
  ([NOTES.md, section 1](NOTES.md#1-the-installed-pair-and-how-it-was-chosen)). On the installed pair, 512 episodes of the two validation seeds
  give 70.7% and 67.2% (`docs/motor-cad/chain-512.txt`).

## Quick start

Needs Docker, [uv](https://docs.astral.sh/uv/) and (for training) an NVIDIA GPU. Nothing below writes a key into a file.

```bash
docker build -f docker/Dockerfile -t ar4-twin .                   # the course image: FreeCAD, the blwfish server, Newton, the checks
docker build -f docker/Dockerfile.train -t ar4-train .            # plus torch, rsl_rl, pddl and the video writer
cd starter && uv sync && export OPENROUTER_API_KEY=...            # kdb.toml names the variable; it never holds the key
```

**1. The kDB** (from `starter/`; each command is one agent run or a deterministic derivation):

```bash
T="uv run twin --kdb ../kdb --repo .."
$T ingest ../kdb/documents/j3-17HS15-1684D-EG50-AR4-product-page.pdf --pages 4   # one document (or some pages) into the kDB, cited
$T links --material materials/aluminum-6061-t6.md                                # the link pages and each joint's parent and child
$T limits ../kdb/documents/ar4-dh.xlsm --sheet Sheet1 A4 A9                      # joint ranges parsed from their cells
$T dh-offsets; $T link-dims; $T gripper-derive; $T effort-limits                 # derived quantities, as formulas over cited ones
```

The motor bodies (`motors.derive_motor_bodies`) have no command of their own: `twin improve` runs them when a motor page lacks its body.

**2. The CAD** (the agent starts the FreeCAD server itself through `docker/run.sh twin-blwfish`):

```bash
uv run twin --kdb ../kdb --repo .. cad links/link-2.md             # a link; cad-gripper base|jaw1|jaw2; cad-motor j1..j6
cd .. && docker/run.sh freecadcmd /work/starter/twinagent/assemble.py && docker/run.sh twin-guisave
docker/run.sh freecadcmd /work/starter/twinagent/assemble_motors.py   # then: twin-guisave cad/motors; twin-guisave cad/with-motors
```

**3. The checks**, and all of them together (`scripts/precheck.sh` exits non-zero on any error; it passes on this tree):

```bash
docker/run.sh okf-validate kdb; docker/run.sh okf-ground kdb      # the kDB: structure, formulas, every quote on its page
docker/run.sh twin-sync                                           # cad/ against the kDB (also: twin-sync cad/gripper, cad/motors)
docker/run.sh twin-check twin/build.py                            # the twin builds, reads the kDB, grasps
docker/run.sh python scripts/motor_cad_check.py                   # the motor documents against the values build.py uses
scripts/precheck.sh                                               # the course's five checks, check_skill on both skills, ours
```

**4. The self-improvement loop** (`--findings-only` runs the checks and changes nothing):

```bash
cd starter && uv run twin --kdb ../kdb --repo .. improve --rounds 3 --min-credit 0.5
```

**5. Skills** (from the repository root; checkpoints go to `runs/`, which git ignores):

`--resume` continues a checkpoint inside its own run folder, which needs an `eval.json` (`[]` for a fresh history): copy the start checkpoint into a new
`runs/<name>/` first. `--iterations` counts cumulatively, so 1300 from a checkpoint at 700 is 600 more iterations.

```bash
export TWIN_IMAGE=ar4-train
scripts/run-gpu.sh python -m pickplace.train pick --seed 3 --iterations 1300 --no-estimate --resume runs/pick-motors/model_700.pt
scripts/run-gpu.sh python -m pickplace.rescore runs/pick-motors --vary pick --place skills/place.pt --top 3      # choose by chained score
scripts/run-gpu.sh python -m pickplace.handover_bank --skill skills/pick.pt --seed 777                           # place's resets
scripts/run-gpu.sh python -m pickplace.train place --seed 2 --iterations 1000 --no-estimate --pick-skill skills/pick.pt --resume runs/place-motors/model_575.pt
scripts/run-gpu.sh python scripts/chain_pair.py seed=54321 episodes=2048 skills/pick.pt+skills/place.pt          # score a pair
scripts/run-gpu.sh python -m pickplace.watch --seed 77777 --successes --video media/chain-successes.mp4 --gif media/chain-successes.gif
```

**Tests:** `cd starter && uv run pytest` (agent code, 75 tests) and `docker/run.sh python -m pytest -q tests` (the course's checks and
`pickplace/`, 119 passed, 2 skipped).

## Pipeline

```mermaid
flowchart LR
    D["documents<br/>manual, datasheets, product pages,<br/>workbook, STEP files"] --> K["kDB agent<br/>twin ingest + derive<br/>cited values, formulas"]
    K --> V["okf-validate<br/>okf-ground"]
    K --> C["CAD agent (MCP)<br/>twin cad, cad-gripper, cad-motor<br/>FreeCAD documents + STL"]
    C --> S["twin-sync<br/>motor drift check"]
    K --> B["twin/build.py<br/>Newton model"]
    C -- meshes --> B
    B --> T["twin-check"]
    V --> L["twin improve<br/>findings to a fix agent"]
    S --> L
    T --> L
    L -. fixes the kDB or the CAD .-> K
    L -.-> C
    B --> E["pickplace/ environment<br/>pick, place, handover bank"]
    E --> P["PPO skills<br/>pick.pt, place.pt"]
    P --> X["executor + judge<br/>PDDL plan, predicates"]
    X --> R["chained success"]
```

## Knowledge base

`kdb/` is an OKF bundle: pages for 6 joints, 8 links (the base, 6 links and the shared tube profile), 6 motors, 5 gearboxes, the gripper
and 2 materials, with `documents/` (sources), `annotated/` (highlighted copies) and `log.md` (every ingest). Quantities cite a quote with
its page and bounding box, or a spreadsheet cell, or are formulas over cited quantities that `okf-validate` recomputes. Every source decision:

- **Derived copies** of datasheets. J1, J4, J5 and J6's motor datasheets are rotated pages `okf-ground` cannot match, so `twin ingest` cites a
  straightened copy (`*-upright.pdf`). J2's and J3's have their text drawn as outlines, so the kDB cites an OCR'd copy (`*.ocr.pdf`), checked
  against the rendered drawing. The originals sit beside them.
- **Product pages as datasheets.** The six StepperOnline product pages (web pages printed to PDF) give weight, frame size, lengths and shafts.
  The aluminum density is from a material-property page, PETG's from a filament seller's data sheet, and the servo's torque and speed from the maker.
- **J2's mass is a formula**: the mean bulk density of the geared units with stated weights (J1, J3, J4, J6) times J2's envelope, 1.611 kg,
  because J2's page states no weight. StepperOnline support later wrote that it is "approximately 1.65 kg"; that agrees within 2.4% and is an
  **external cross-check only**: the email is not a kDB document, so the formula stays.
- **J5's part names differ.** The manual's parts list (p48) and the product page are `17LS19-1684E-200G-AR4`, a lead-screw motor Stepperonline
  marks discontinued; Stepperonline's AR4 package lists `17E19S1684MB4-200RS-AR4`, whose datasheet gave the holding torque. J5's mass, size and shafts
  come from the manual's own part. J5's effort limit has no efficiency factor (a lead screw has no rated value), so it is an upper bound.
- **Chosen or derived values:** d6 = 41 mm from the workbook where the manual's image shows 36.25; DH theta offsets derived from the workbook's
  example pose; joint limits parsed from the workbook's range strings in code; link material aluminum 6061-T6 (the manual names no alloy);
  J6's max torque from the "MAX PERMISSIBLE TORQUE" row.
- **The gripper** is measured from Annin's STEP files (used for the gripper only, as the course allows); its stroke is the driver's 14 mm per jaw,
  a stand-in the STEP parts cannot confirm, and its force is the servo's 126.6 N stall figure.
- **Links are placeholder tubes** (next section's twin): the only citable cross-section is the J4 shaft tube, in inches, converted by a formula.

Details and the reasons: [NOTES.md section 2](NOTES.md#2-source-decisions).

## CAD

Every document was drawn by the project's CAD agent (Pydantic AI, FreeCAD over MCP, an output validator that measures the exported mesh against
the kDB and refuses a mismatch); none was edited by hand. Each has a `kDB` spreadsheet with one row per quantity, and every sketch dimension,
pad length and offset is an expression over those rows.

| Documents | Where | Made by |
|---|---|---|
| base and links 1 to 6, with STLs | `cad/*.FCStd` (graded by `twin-sync`) | `twin cad links/<link>.md` |
| the whole arm and gripper, rigid copies at q = 0 | `cad/ar4.FCStd` | `starter/twinagent/assemble.py` |
| gripper base and two jaws | `cad/gripper/` | `twin cad-gripper` |
| one motor per joint (body, gearbox, **shaft**) | `cad/motors/j1.FCStd` ... `j6.FCStd` | `twin cad-motor jN` |
| the arm with each motor at its joint | `cad/with-motors/ar4-with-motors.FCStd` | `assemble_motors.py` |

- **J5's long rod is its lead screw**, not an output shaft: J5 is the linear actuator that drives the joint, and its page states a lead screw
  of Φ8 × 200 mm (and a rear shaft of Φ5 × 13 mm). The document's pad is named `Pad_lead_screw` (the check requires it). In the assembly it
  sticks out a long way and passes through no other part; J6's 8 mm shaft goes 892 mm³ into the gripper's base block. None of this is in the
  simulation ([docs/motor-cad/assembly.txt](docs/motor-cad/assembly.txt)).
- **Why the motor documents are in subfolders.** The grader's `twin-sync` reads every document in `cad/`; with one that is neither a link nor
  the assembly (such as `cad/ar4-with-motors.FCStd`) it reports three findings. Subfolders are not read, as `cad/gripper/` shows, so `twin-sync`
  on `cad/` stays at 0 findings and 8 documents. `scripts/precheck.sh` checks the subfolders itself.
- **Shafts** are in the kDB (`shaft_diameter`, `shaft_length`: J1 and J3 8 × 21.5 mm, J2 14 × 35, J4 7 × 20, J6 8 × 20; J5 8 × 200) from
  the product pages, each cited to its line. The layout is an assumption: the pages give lengths and diameters, not positions
  ([NOTES.md 2.6](NOTES.md#26-motor-cad-documents-branch-motor-cad-evidence-in-docsmotor-cad)).
- **The drift check** (`scripts/motor_cad_check.py`, also in `twin improve` and `precheck.sh`) reports a motor document whose spreadsheet differs
  from the kDB values `build.py` uses, with a typed number, a wrong mesh, or a misplaced motor in the assembly.
- **MCP calls.** The container logs every FreeCAD message. 515 tool calls, 56 of them failed and retried by the agent: 135 on 1 Dec and 170 on
  2 Dec (the links, the gripper and the improve runs' rebuilds), and 210 on 6 Dec (the motors: 8 to 17 requests and 21 to 45 s each, 31 failed)
  ([docs/results/mcp-calls-by-date.txt](docs/results/mcp-calls-by-date.txt), [docs/motor-cad/](docs/motor-cad/log.md)).

## Twin

`twin/build.py` builds the arm from the kDB (`si(page, name)` for every density, limit and size; 105 reads) and the link meshes, each in its
DH frame, with the gripper on link 6. `twin-check` passes: 10 bodies, 10 joints, a full DH chain, the grasp test.

- **Mass: 4.344 kg against the manual's 12.25 kg** ([twin-facts.json](docs/results/twin-facts.json)): motor bodies 4.075 kg (J1 0.602, J2 1.611, J3 0.694,
  J4 0.338, J5 0.450, J6 0.380), placeholder tubes about 0.150 kg, gripper 0.118 kg. The 7.9 kg gap is what no allowed document states: the real arm has
  machined aluminum housings and arms where the twin has 1 in tubes with 0.889 mm walls, and bearings, fasteners, belts and pulleys, the J5 housing,
  wiring and the 3D-printed covers are not modeled. Reach 0.6328 m against the manual's 0.629 m.
- **Motor bodies** are kDB-bound boxes in `build.py` (`_add_motors`): frame × frame × envelope length, each on the link its housing is bolted to (cited
  from the manual: base p73, link-1 p117, link-2 p130, link-3 p162, link-4 p161, link-5 p192), at a density from that link's page so density × volume is the
  motor's cited net weight. They carry mass and inertia only, with **no collision shape**, and are **centred on the axis of the joint they drive**
  (the manual says which part a motor bolts to, not where). The shafts and J5's lead screw are in the CAD only: the stated net weights are used as they are.
- **Layout assumptions** (CAD): the twin's box is centred on the driven joint's axis frame, the drawn body is flush against its +z face and the shaft
  leaves it; J1's extra 4.5 mm and J4's 6.5 mm of body length stay undrawn at the rear. J4's mount is the agent's reading (the sentence names the block, not
  the housing).
- The added load sags the shoulder about 1° under the position gains, which the grader's gains share, so the skills were retrained, not the gains changed.

## Self-improvement loop

`twin improve` (`starter/twinagent/improve.py`) closes the loop from the checks back to the agents:

1. **Findings:** okf-validate, okf-ground, twin-sync and twin-check (`--json`, errors only), our own checks (every cited value is in its quote or cell; a
   motor with a product page but no body; the motor documents' drift), and the twin's mass and reach against the manual's p360 figures.
2. **Fix:** a Pydantic AI agent gets the findings and the tools that made the twin: re-ingest a document, the derive commands, cite a manual sentence for a
   motor's mount, rebuild a link, gripper or motor document in FreeCAD, assemble and GUI-save. It never types a number into the kDB, and it applies one fix
   per finding or says what source it would need. **The tools depend on the finding, in code:** FreeCAD findings (twin-sync, motor-cad) get only the FreeCAD
   tools; every other finding gets only the kDB tools. A rebuilt link must match its own page's tube volume, goes only to the link asked for, and is put
   back if twin-sync then fails.
3. **Re-check and repeat** up to `--rounds`; it stops when no findings remain, when only findings judged not fixable remain, or when the key's credit is low.
4. **Log:** `logs/improve/` (kept per run in `docs/`).

- **Fault-injection demo** (branch `improve-demo`, [docs/improve-demo/](docs/improve-demo/log.md)): three faults in one commit (aluminum density 27 g/cm³,
  J3's `upper_limit` deleted, link-2's spreadsheet length 300 mm) gave five findings; round 1 fixed all five (8 requests, 56 k input tokens): it re-read the
  density from its page, re-parsed the limits from the workbook cell, and rebuilt link-2 in FreeCAD. Round 2 judged the mass gap not fixable; round 3 stopped.
- **A real fix, the mass gap** ([docs/improve-main/](docs/improve-main/log.md), [docs/improve-motors/](docs/improve-motors/log.md)): with no motor pages the one
  finding (0.269 kg against 12.25 kg) was judged not fixable. With the six product pages added, one round fixed six of seven findings (22 requests, 457 k input
  tokens): it re-read each product page, found where each motor is bolted and cited that sentence, and derived the bodies, taking the twin to 4.344 kg; the
  remaining 7.9 kg was judged not fixable, with the sources it would need.
- **Two failed attempts** before that run changed the code ([NOTES.md section 7](NOTES.md#7-mistakes-found-and-fixed-and-what-was-dropped)): a mass fix that
  rebuilt link CAD and returned link-5 with link-4's size, and parallel tool calls that corrupted the annotated manual.

## Skills and evaluation

- **Task:** `pddl/domain.pddl` has two actions, `pick` (precondition `on`, `gripper-empty`) and `place` (precondition `holding`), and the goal `(in cube box)`;
  `pickplace/plan.py` plans it. The cube is a 25 mm cube of 0.05 kg and the box has an 80 mm opening (`src/twin_tools/task.py`).
- **Predicates** (`pickplace/predicates.py`, the guide's tolerances): `on` (within 3 mm of the table, slow), `holding` (each jaw within 2 mm of the cube and at
  most 2 mm into it, the cube 1 cm up), `inside`, `gripper_empty`. The same functions reset worlds, gate the executor and let the judge decide.
- **Environment:** 4096 vectorized worlds on the GPU at 50 Hz (20 solver steps of 1 ms), SolverMuJoCo, the guide's contact settings
  ([NOTES.md section 4](NOTES.md#4-environment-and-training-decisions)); 5 s per action; pick starts from one fixed pose with the tool straight down.
- **Executor and judge** (`pickplace/executor.py`, `judge.py`): the executor runs the plan, refuses an action whose precondition is false and logs the state;
  the judge decides each episode from that log alone: cube inside the box, gripper empty, held 0.5 s, no action over 5 s, cube within 1 m.
- **Training protocol:** PPO (rsl_rl 5.5.1); a checkpoint every 25 iterations screened on 512 episodes of validation seed 12345; the top checkpoints re-scored on
  2048 episodes of seed 54321, where the choice is made; the practice seed (30000) used once on the final pair; seed 77777 scored after the decision. Place resets
  from a bank of recorded handovers (19022 handovers from 25785 pick episodes, 74%; `handover-bank.txt`).
- **Warm starts:** both skills continue from the v1 checkpoints. Pick: iteration 700 to 1300 on the motor twin, seed 3: screens rose from 27.3% (iteration 725)
  to 72.9% (1275). Place: iteration 575 to 1000, seed 2, scored on the chained rate with pick 1275 (best screens 72.5% at 850, 72.1% at 700); its top three
  re-scored on seed 54321 gave 700 69.6%, 850 68.8%, 950 68.3%, and 700 was installed. Retraining place on the new bank raised place's rate on its handovers
  from 92.7% to 97.4% (`before-after-seed54321-2048.txt`); pick, at about 72%, caps the chain.
- **A second pick seed on Colab** (`colab/train_pick.ipynb`, seed 4, 700 to 1300): its screens reached 80.3% against seed 3's 72.9%, but chained with place 575 it
  scored 57.3% against 67.9% (place 575 lands only 67 to 70% of its handovers: place learned the grasps pick 700 hands over), so seed 3 was chosen by the rule.
- **Failure analysis:** of the installed pair's 2048 episodes (seed 54321), 416 are pick timeouts, 158 cubes out of range and 48 place timeouts: the failures are
  almost all in pick. The detailed v1 breakdown (about a third of held-then-failed episodes are the `holding` predicate's 2 mm penetration bound being exceeded
  under the 126.6 N jaw force while the cube is still held; the failures are more tilted grasps, not faster arms) is in [NOTES.md section 5](NOTES.md#5-failure-analysis);
  it was measured on the v1 pair and not repeated.

## Shortcuts and assumptions

- **Links are placeholder tubes:** every link is the one citable cross-section (1 in OD, 0.035 in wall), as long as its DH offset; links with no offset and the base
  are short stubs; link-1 is cut back 6 mm so it clears the table. Real link shapes are not modeled.
- **Motor bodies** are boxes centred on the driven joint's axis with no collision (above); the motors' CAD and shafts are not simulated; J2's mass is a formula;
  J4's mount is the agent's reading; J5's lead screw is in its stated weight but in no box.
- **The twin weighs 4.344 kg against 12.25 kg** (above).
- **Simplified gripper:** three boxes; each jaw is half the measured part's thickness, both jaws use jaw 1's size, the closed jaws are 2 mm apart (a placeholder typed
  in `build.py`), and its mounting at link 6's flange is an assumption. Its stroke is the driver's 14 mm, which the course allows only for force and speed. Its force
  is the servo's stall figure with a 1:1 pinion drive assumed; under it the `holding` predicate's 2 mm bound lapses in some episodes while the cube is held.
- **Derived copies** of datasheets (straightened, OCR'd) and **product pages as datasheets**, cited in place of the originals beside them.
- **Chosen or derived values:** d6 = 41 mm; theta offsets; joint limits parsed in code; aluminum 6061-T6; PETG solid (its 50% infill is not modeled, so its mass is an
  upper bound); J5's effort limit without an efficiency factor; the other motor-bound limits use holding torque, which overstates torque at speed.
- **Training is simplified, scoring is not:** every pick starts from one fixed pose; place resets from a bank of handovers made by one pick skill, so a place skill is tied
  to that pick's grasps; both skills warm-start from v1; checkpoints are chosen on validation seeds.
- **The CAD assemblies do not articulate** (rigid copies at q = 0, which is all `twin-sync` checks); the CAD layout of the motors is an assumption.
- **The installed pair is below v1** on seed 54321 and 77777 (the twin is heavier); the table compares like with like.
- **The videos show selected episodes** where stated, and their colours (the gripper's PETG blue is assumed: the kDB states PETG's density, not a colour) are display-only.

## Not implemented, and open questions

- The live browser viewer (`watch.py --live`); videos are recorded instead.
- Real link shapes, bearings and hardware (masses not stated in the allowed documents); housings; the motors' true positions on their links; a gearbox cross-section
  other than the motor's frame; the rear 4.5 mm (J1) and 6.5 mm (J4) of body length.
- An articulated CAD assembly.
- **A second pick seed with its own retrained place.** Seed 4 hands over more often (79 to 82% against 70 to 74%), so a place retrained on a seed-4 bank could chain higher;
  it was not tried because the pick was chosen first by the rule fixed in advance.
- **A better grasp:** about 30% of episodes still fail, almost all in pick.
- **Questions for course staff:** may the kDB cite a straightened or an OCR'd copy of a datasheet? How are image-only dimensions (manual p359, chapters 1 and 2) to be
  cited? How is a jaw stroke to be measured from STEP parts with no assembly pose? Is a stall-torque grip force expected, and what penetration does the course's `holding`
  allow (the **2 mm bound** lapses in some episodes under 126.6 N)? How should the repository be shared for grading?

## How it was built

The kDB and every CAD document were made by this project's own **Pydantic AI agents** (`starter/twinagent/`) running **DeepSeek V4.1 Flash**
(`deepseek/deepseek-v4.1-flash-1017`) through **OpenRouter** (`starter/kdb.toml`); no kDB page or CAD document was written by hand, and where a value could not be
read reliably by a model the agent's code derives it as a formula over cited values. OpenRouter reports **$0.336 of credit used** on the key those agents ran on, of its
$10 limit (`docs/results/openrouter-credit.json`, 6 Dec 2026: kDB ingest, CAD, the improve runs and the motor documents together).
The non-agent code (the agent harness and validators, the derive commands, `twin/build.py`, `pickplace/`, the checks and scripts, the tests) was written with the help of
Claude Code, Anthropic's coding assistant. Claude Code did not write the kDB or the CAD.

## Repository layout

```
README.md  NOTES.md        this file; source decisions, assumptions and history
docs/                      COURSE_README.md (the course text), pipeline-guide.md, results/ (evidence), improve-*/ and motor-cad/ (agent run logs)
kdb/                       the knowledge base: joints, links, motors, gearboxes, grippers, materials, documents/, annotated/, log.md
cad/                       base and link documents + STLs, ar4.FCStd; gripper/, motors/, with-motors/ (not read by the grader's twin-sync)
twin/build.py             the Newton model, from the kDB and the meshes
pddl/                      the pick-place domain and problem
pickplace/                 environments, predicates, executor, judge, training, rescoring, handover bank, video recorder
skills/                    pick.pt, place.pt (the installed skills)
starter/                   the agents: twinagent/ (ingest, cad, gripper_cad, motor_cad, improve, derive commands), tests/
scripts/                   precheck.sh, motor_cad_check.py, twin_facts.py, chain_pair.py, run-gpu.sh
src/ docker/ tests/        the course's tools (twin_tools, the checks), images and tests, with ours added (`tests/test_kin.py`, `test_plan_judge.py`)
colab/                     train_pick.ipynb (the second pick seed)
media/                     the three recordings (GIF and 1080p MP4 each) and the notes on how they were made
```
