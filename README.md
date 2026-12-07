# AR4 digital twin

## Submission status

This section describes this submission. The course's own README follows it, unchanged, from
[the course text](#course-readme). Details, numbers and every source decision are in [NOTES.md](NOTES.md).

### What is implemented

| Stage | Where | How to run |
|---|---|---|
| kDB, every value cited or a formula over cited values | `kdb/` | `cd starter && uv run twin --kdb ../kdb --repo .. ingest <document>`, then the derive commands (`links`, `dh-offsets`, `limits`, `effort-limits`, `link-dims`, `gripper-derive`); checked by `docker/run.sh okf-validate kdb` and `okf-ground kdb` |
| The agent (Pydantic AI) that writes the kDB and drives FreeCAD | `starter/twinagent/` | as above; `twin cad links/<link>.md`, `twin cad-gripper base\|jaw1\|jaw2` |
| Parametric FreeCAD links and meshes, the assembly | `cad/*.FCStd`, `cad/*.stl`, `cad/ar4.FCStd` (`starter/twinagent/assemble.py`) | `docker/run.sh twin-guisave`, `docker/run.sh twin-sync` |
| Gripper documents (checked by us; the grader does not) | `cad/gripper/` | `docker/run.sh twin-sync cad/gripper` |
| Motor documents, one per joint, and the arm with the motors (checked by us; the grader does not) | `cad/motors/j1.FCStd` ... `j6.FCStd` with their STLs; `cad/with-motors/ar4-with-motors.FCStd` (`starter/twinagent/motor_cad.py`, `assemble_motors.py`); the drift check `scripts/motor_cad_check.py` | `twin cad-motor j3`; `docker/run.sh freecadcmd /work/starter/twinagent/assemble_motors.py`; `docker/run.sh twin-sync cad/motors` |
| Newton twin | `twin/build.py` | `docker/run.sh twin-check twin/build.py` |
| PDDL task, as in the pipeline guide, and the plan | `pddl/domain.pddl`, `pddl/problem.pddl`, `pickplace/plan.py` (parsed with `pddl` 0.5.1, planned by search) | `tests/test_plan_judge.py` |
| Predicates on Newton state | `pickplace/predicates.py`, read through `pickplace/state.py` | used by the environments, the executor and the judge |
| Vectorized environments | `pickplace/sim.py`, `env.py` (pick), `place_env.py` (place: IK grid `place_grid.py`, handover bank `handover_bank.py`) | used by training |
| PPO training (rsl_rl 5.5.1), checkpoint selection | `pickplace/train.py`, `pickplace/rescore.py` | `TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.train pick` (or `place`) |
| Skills | `skills/pick.pt`, `skills/place.pt` | `check_skill` in `scripts/precheck.sh` |
| Plan executor (refuses an action whose precondition is false, logs the state every step) | `pickplace/executor.py` | through `pickplace/chain.py` |
| Judge (decides each episode from the log alone) | `pickplace/judge.py` | `python -m pickplace.judge <saved log>` |
| Chained evaluation | `pickplace/chain.py` | `evaluate_chain(..., log_path=...)` |
| Diagnostics and videos | `pickplace/pick_failures.py`, `pickplace/watch.py`, `media/` | `python -m pickplace.watch --video media/chain.mp4` |
| All five grader pre-checks, plus the gripper documents | `scripts/precheck.sh` | `scripts/precheck.sh` (exits non-zero on any error) |
| Self-improvement loop: check findings go back to the agent, which fixes the kDB or the CAD | `starter/twinagent/improve.py`, `scripts/twin_facts.py` | `cd starter && uv run twin --kdb ../kdb --repo .. improve --rounds 3 --min-credit 0.5` (see below) |

The training image is `docker/Dockerfile.train` (the course image plus torch, rsl_rl, pddl and the viewer's packages);
`scripts/run-gpu.sh` is `docker/run.sh` with `--gpus all`.

### The self-improvement loop (`twin improve`)

This is the README diagram's "findings to fix" arrow, run by the project's own agent:

1. **Findings.** okf-validate, okf-ground, twin-sync and twin-check (`--json`, errors), plus our checks against cited
   facts: every cited value must appear in its own quote or cell; the twin's total mass against the manual's robot weight
   and its reach against the manual's reach (both p360, quotes confirmed on the page by `scripts/twin_facts.py`).
2. **Fix.** The findings go to a Pydantic AI agent on the model in `starter/kdb.toml` (DeepSeek through OpenRouter). Its
   tools are the ones that made the twin: re-ingesting a document into the kDB with citations, the derive commands
   (formulas over cited values), citing a manual sentence for where a motor is bolted, rebuilding a link or gripper
   document in FreeCAD over MCP, re-assembling and GUI-saving. It never types a number into the kDB. It applies one fix
   per finding, or marks it not fixable and says what source would be needed. **The tools depend on the finding**, in
   code, not only in the prompt: each round runs the agent once per group, and FreeCAD findings (twin-sync, motor-cad) get only the
   FreeCAD tools while every other finding (kDB, twin-check, mass, motors) gets only the kDB tools, so a mass or motor
   fix cannot write a CAD document. A rebuilt link document must also match its own page's tube volume, must be written
   during that run, goes only to the link that was asked for, and is put back if twin-sync then finds it out of sync.
   Tools that write the same files run one at a time.
3. **Re-check and repeat** up to `--rounds` (default 3); it stops when no findings remain, when only findings it has
   judged not fixable remain, or when the OpenRouter key has less than `--min-credit` USD left.
4. **Log.** `logs/improve/round-N.json` and `logs/improve/log.md`: each finding, the agent's change and reason, and
   whether the finding is gone afterwards. `--findings-only` runs the checks alone.

**Demo** (branch `improve-demo`, log in [docs/improve-demo/](docs/improve-demo/log.md)): three faults were injected in one
commit: the aluminum density changed to 27 g/cm³, J3's `upper_limit` deleted, and link-2's FreeCAD spreadsheet length
changed to 300 mm. The checks reported five findings (the deleted limit also broke `twin-check` and the facts script).
In round 1 the agent re-read the density from its cited page (back to 2.7, quote "2.7 g/cc"), re-parsed the joint limits
from the workbook cell, and rebuilt link-2 in FreeCAD from the kDB, then re-assembled and GUI-saved: all five findings were
gone. Round 2 judged the remaining mass gap not fixable; round 3 stopped. The repaired kDB is the original one, and
`scripts/precheck.sh` passes on it. The rounds cost under one cent of credit.

**On this twin, before motors** ([docs/improve-main/](docs/improve-main/log.md)) the one finding was the mass gap:
0.269 kg against the manual's 12.25 kg, judged not fixable.

**Motor bodies** ([docs/improve-motors/](docs/improve-motors/log.md), branch `motor-bodies`). With the six motors'
StepperOnline product pages in `kdb/documents/`, the checks report each motor missing from the twin. In one round the
agent re-read each product page (net `Weight`, frame size, body length or motor plus gearbox length; never a gross
weight), found in the manual where each motor's housing is bolted and cited that sentence, then derived the bodies. The
J1, J3, J4, J5 and J6 masses are the stated net weights (602, 694, 338, 450 and 380 g). J2's page states no weight, so its
mass is a kDB formula: the mean bulk density of the geared units with weights (J1, J3, J4, J6: weight / (frame² ×
length), 3875 kg/m³) times J2's 57 × 57 × 128 mm envelope, **1.611 kg**. As an external cross-check only, J2's derived
mass (1.611 kg) agrees within 2.4% with StepperOnline support's statement of approximately 1.65 kg (email, 2026-12-02);
the kDB keeps the formula, which is reproducible from published pages. Each motor sits on the link its housing is
bolted to (manual p73 base, p117 link-1, p130 link-2, p162 link-3, p161 link-4, p192 link-5). The twin went from
0.269 kg to **4.344 kg against 12.25 kg**; the agent judged the rest not fixable (see Shortcuts). No CAD document
changed (`git diff --stat cad` is empty, twin-sync has no findings) and `scripts/precheck.sh` passes. The round cost
about 0.46 M input tokens. The heavier arm sags the shoulder about 1° under the position gains, so the skills were
retrained on this twin rather than the gains changed (see [Results](#results)).

**Motor CAD** ([docs/motor-cad/](docs/motor-cad/log.md), branch `motor-cad`). The same project agent that drew the links and the
gripper (Pydantic AI, FreeCAD over MCP, an output validator; no FreeCAD written by hand) drew each motor as its own document in
`cad/motors/` (`j1.FCStd` ... `j6.FCStd`, with STLs): the motor body (frame × frame × motor length), the gearbox section where
the page gives a gearbox length, and the output **shaft** as a cylinder (J1 Φ8 × 21.5 mm, J2 Φ14 × 35, J3 Φ8 × 21.5, J4 Φ7 × 20,
J6 Φ8 × 20). The shaft diameters and lengths are in the kDB, ingested by the project's ingest agent from the product pages, each
cited to its own line. **J5's long rod is its lead screw, not an output shaft**: J5 is the linear actuator that drives the joint,
and its page states `Lead Screw Diameter: Φ8mm` and `Lead Screw Length: 200mm`, so the document's pad is named `Pad_lead_screw`
(the check requires it); the same page's rear shaft (Φ5 × 13 mm) is drawn too. Every dimension is in the document's `kDB`
spreadsheet, bound to the motor page's cited quantities (`/motors/jN.md#frame_size`, ...), and every sketch dimension, pad length
and offset is an expression over those rows: no typed numbers. `cad/with-motors/ar4-with-motors.FCStd` is `cad/ar4.FCStd`'s arm
with each motor document placed at the DH frame of the joint it drives, which is where `twin/build.py` puts the motor's box. Its
document is not in `cad/` because the grader's `twin-sync` reads every document in `cad/`: with a document there that is neither a
link nor the assembly it reports three findings, so `cad/motors/` and `cad/with-motors/` are subfolders (as `cad/gripper/` is) and
`twin-sync` on `cad/` still reports 0 findings and 8 documents. **None of this is in the simulation**: `twin/build.py`, the skills
and every mass the twin uses are unchanged (the twin still weighs 4.344 kg; the drawn shafts are not in it, and the box is still
the cited net weight over frame × frame × envelope length). Layout is an assumption, since the pages give lengths and diameters
but not positions: the drawing's origin is the driven joint's axis frame, the twin's box is centred on it, the drawn body sits flush
against the box's output (+z) face and the shaft leaves that face, so the 4.5 mm (J1) and 6.5 mm (J4) by which the product page's
body length exceeds motor + gearbox stay undrawn at the rear; the gearbox's cross-section is the motor's frame. In the assembly the
shafts pass through no other part except J6's, which goes 892 mm³ into the gripper's base block (the links are thin placeholder
tubes); that is only what the drawing shows. `scripts/motor_cad_check.py` keeps the documents from drifting from the twin: it reads
each saved document and reports a finding if a spreadsheet row differs from the kDB value `build.py` uses (`frame_size`,
`envelope_length`) or any quantity a part needs, a number is typed into a sketch or pad, the STL's bounding box is wrong, a motor
is missing, or a motor in the assembly is misplaced. `twin improve` gathers those findings (source `motor-cad`, which unlocks only
the FreeCAD tools, not the kDB's) and its `rebuild_motor_cad` tool redraws the motor and keeps the old files if the new one still
fails; `scripts/precheck.sh` runs the same check, `twin-sync cad/motors` and the GUI-save check.

**What it can fix:** a cited value that differs from its quote or cell, a missing or wrong quantity its document states, a
derived quantity (limits, DH offsets, link dimensions, gripper values, effort limits, motor bodies), a motor without a
body when its product page is present, a CAD document out of sync with the kDB or saved without the GUI, a motor document that
drifted from the kDB values the twin uses. **What it cannot fix:** anything that needs a source the project does not have (the mass gap,
real link shapes), errors in `twin/build.py` or in our own code, and a wrong value whose wrong quote was cited (the quote
check only compares a value with its own source).

### Results

**Read these on the same twin.** Adding the motor bodies made the task harder: the arm went from 0.269 kg to 4.344 kg
and the shoulder sags about 1° under the same position gains, so the v1 skills fall from 73.0% to 5.6% chained. v1's
73.0% was measured on the lighter twin and is not comparable with the numbers below. On the twin that is submitted, each
step of the loop is measured on the same 2048 episodes of the second validation seed (54321), with the executor and
judge:

| Pair, on the twin with motor bodies | Chained | Pick hands over | Place given handover |
|---|---|---|---|
| v1 skills (pick 700, place 575), trained without motors | 5.6% | 6.3% | 88.4% |
| Pick retrained (1275), place not yet (575) | 67.7% (67.9, 67.5) | 73.5% | 92.1% |
| **Both retrained (pick 1275, place 700): installed** | **69.6%** (69.6, 69.5) | 71.7% | **97.1%** |
| Pipeline guide's reference chain | 63% | | |

Two-run rows are averages; runs of the same skills on the same episodes differ by up to 2-3 points (GPU contacts are not
deterministic). Retraining pick did most of the recovery. Retraining place on a handover bank re-recorded with the new
pick raised place from 92% to 97% of handovers (place timeouts from about 107 to 37 per 2048 episodes); the chained gain
is smaller (+1.9 points, both runs above both of the earlier pair's) because pick, at about 72%, now caps the chain.

**Fresh seed, run after the decision.** Seed 54321 was also a selection seed, so after the merge both submissions were
scored on seed 77777, which nothing was selected or trained on (2048 episodes, executor and judge, each pair on its own
twin): the installed motor pair **68.9%** and the v1 pair (tag `v1-submission`, lighter twin) **72.3%**. The decision rule
(65% or more merges) holds on both seeds.

- **72.1% chained on the practice seed** (512 episodes, used once for the installed pair). The merge into `main` was
  decided by a rule written before any retraining result: 65% or more on seed 54321 (2048 episodes) merges the motor
  version, otherwise the v1 version is submitted. For reference, the v1 pair on the lighter twin it was trained on
  scored 73.0% on seed 54321 and 71.7% on the practice seed (tag `v1-submission`).
- Installed: **pick** is iteration 1275 of `runs/pick-motors` (warm-started from v1's pick, iteration 700, seed 3),
  **place** iteration 700 of `runs/place-motors` (warm-started from v1's place, iteration 575, on a handover bank
  re-recorded with the new pick), both chosen by chained score. Pick hands over in about 71-74% of episodes; place lands
  about 97% of handovers. A second pick seed (seed 4, trained on Colab) screened higher on its own (80% against 73%) but
  chained at 53-57% with place 575, against 68% for seed 3, so seed 3 was used. Seed 4 with a place retrained on its
  own handovers was not tried; it is listed as future work in [NOTES.md](NOTES.md).
- Main failure causes, measured on the v1 pair (share of all episodes): `holding` lapsing while the cube is still lifted, about 10% (penetration
  over the 2 mm bound 6.4%, cube off the jaw faces 3.3%; the lapses come with a tilted grasp); cube dropped 6%; cube
  ejected beyond 1 m 6%; cube knocked away before the grasp 3%; place timing out on about 5% of handovers.

### Shortcuts

- **Links are placeholder tubes**: every link is the one citable cross-section (the J4 shaft tube, 1 in OD, 0.035 in
  wall), as long as its DH offset; links with no offset and the base are short stubs; link-1 is cut back 6 mm so it
  clears the table. Real link shapes are not modeled.
- **Motor bodies are kDB-bound primitives in `build.py`**: one box per motor, frame × frame × length, with a density from
  the mount link's page (`jN_motor_density`) so density × volume is the motor's cited mass. The motors are also drawn as CAD
  documents (Motor CAD above), but those are separate drawings (`cad/motors/`): the simulation uses the boxes, not the documents
  or the shafts. twin-sync compares only the link documents, so the links' CAD is untouched. The manual says which part each
  motor bolts to but not where on it (that is only in the photos), so each box is **centred on the axis of the joint it
  drives**, its length along that axis, and it **carries mass and inertia only, with no collision shape**. J5's box is
  its 48 mm motor; its 200 mm lead screw is in the stated weight but not in the box (it is drawn in J5's CAD document, not
  simulated). The shafts are in no mass either: the stated net weights are used as they are. J2's mass is the bulk-density
  formula above, not a stated weight.
- **The twin weighs 4.344 kg against the manual's 12.25 kg** (arm and base 4.226 kg, gripper 0.118 kg). The 7.9 kg
  left is what has no allowed source: the link structure is the placeholder 1 in aluminium tube (about 0.15 kg in all)
  where the real arm has machined aluminium housings and arms; and bearings, fasteners, belts and pulleys, the J5
  housing, wiring and the 3D-printed covers are not modeled. Bearings and hardware are a later step.
- **Simplified gripper**: three boxes; each simulated jaw is half the measured part's thickness, both jaws use jaw 1's
  size, and the closed jaws are **2 mm apart** (a placeholder typed in `twin/build.py`). The gripper's mounting at link
  6's flange is an assumption. The gripper documents in `cad/gripper/` carry the measured sizes.
- **Gripper stroke** is the driver's **14 mm** per-jaw travel, which the README allows only for force and speed; the
  STEP parts carry no assembly pose to measure a stroke from.
- **Jaw force is the servo's stall figure, 126.6 N**, with the pinion as the lever and a 1:1 servo-to-pinion drive
  assumed. Under it the `holding` predicate's 2 mm penetration bound lapses in about 6% of episodes while the cube is
  still held.
- **Derived copies of sources**: straightened copies of the J1, J4, J5 and J6 motor datasheets (rotated pages) and
  OCR'd copies of J2 and J3 (text drawn as outlines), cited in place of the originals, which sit beside them.
- **Product and material pages as datasheets**: the aluminum 6061-T6 density is from a material-property page saved as
  PDF; the PETG density from a filament seller's technical data sheet; the servo's torque and speed from the maker's
  product specification. The aluminum alloy itself is a choice (the manual says only "aluminum"); PETG's 50% infill is
  not modeled (solid parts, so its mass is an upper bound).
- **J5's two sources are different parts**: its holding torque is from the datasheet Stepperonline's AR4 package lists
  (`17E19S1684MB4-200RS-AR4`); its mass and size are from the product page of the manual's own part
  (`17LS19-1684E-200G-AR4`, parts list p48), which Stepperonline marks discontinued.
- **Product pages are web pages printed to PDF** (the motors' Description tabs), cited like datasheets.
- **J5's effort limit has no efficiency factor** (a lead screw has no rated efficiency), so it is an upper bound; the
  other motor-bound limits use holding torque, a standstill figure that overstates torque at speed.
- **Chosen or derived values**: d6 = 41 mm from the DH workbook where the manual's image shows 36.25; the DH theta
  offsets derived from the workbook's example pose; joint limits parsed from the workbook's range strings in code.
- **The CAD assembly does not articulate** (rigid copies at q = 0, which is all `twin-sync` checks).
- **J4's motor mount is the agent's reading.** The manual sentence it cites (p162, "Install J4 motor mount / limit switch
  contact block") names the J4 motor mount block but not the housing it bolts to, so link-3 is the agent's reading of the
  assembly order. The other five mounts are stated in the cited sentence.
- **How the skills are trained is simplified** (the scoring is not: the executor and the judge run the full chain).
  Every pick episode starts from one fixed home pose with the tool straight down ([0, 18.86, 33.09, 0, 38.05, 0] deg), not
  from wherever the arm was. Place is not trained after pick, end to end: it resets from a **bank of recorded handover
  states** (`pickplace/handover_bank.py`: the joint, cube and box state at each successful handover of a given pick skill,
  recorded on a training seed), so a place skill is tied to the grasps of the pick skill that made its bank (a second pick
  seed that picked better chained far worse with the old place for this reason). Both installed skills were warm-started
  from the v1 skills' checkpoints rather than trained from scratch on the heavier twin, and were chosen by screening
  checkpoints on validation seeds (12345, then 54321); the practice seed was used once, on the final pair.
- **The installed pair is worse on its own twin than v1 was on the lighter one** (69.6% against 73.0% on seed 54321; see
  Results): pick hands over in about 72% of episodes and no further training was done to close that.
- **The videos show selected episodes** where stated (`chain-successes`, `pick-failures`), and their colours (the gripper's
  PETG blue is assumed, since the kDB states PETG's density but no colour) are display-only; see `media/README.md`.

### Not implemented

- The live browser viewer (`watch.py --live` with ViewerViser); videos are recorded instead.
- Real link shapes, bearings and hardware (masses not stated in the allowed documents); the motors in the simulation are
  boxes (their CAD drawings, with shafts and the J5 lead screw, are in `cad/motors/` and are not simulated).
- An articulated CAD assembly (`cad/ar4.FCStd` and `cad/with-motors/ar4-with-motors.FCStd` are rigid copies at q = 0).
- Motor detail the pages do not give: where each motor sits on its link, which end of the body its output is on (assumed, see
  Motor CAD), a gearbox cross-section other than the motor's frame, and the rear 4.5 mm (J1) and 6.5 mm (J4) of body length. A
  closer fit of the heavier twin to the manual's 12.25 kg is a later step.
- A second pick seed with its own retrained place. Seed 4 (trained on Colab) picked better than the installed seed 3 (80%
  against 73% on validation) but chained worse with place 575; a place retrained on seed 4's handover bank was not tried
  (NOTES.md, "Future work").
- A better grasp than the installed one: about 30% of episodes still fail, almost all in pick (see the failure causes under
  Results); the `holding` predicate's 2 mm penetration bound under the sourced 126.6 N jaw force is an open question for
  course staff.
- The scripted controller's numbers in NOTES.md predate an IK fix and have not been re-measured (marked there).

### How it was built

The kDB and the CAD documents were made by this project's own Pydantic AI agent (`starter/twinagent/`), running on
DeepSeek through OpenRouter (`starter/kdb.toml`); no kDB page or CAD document was edited by hand. Where a value could
not be read reliably by a model, the agent's code derives it as a formula over cited values (see NOTES.md).

<a id="course-readme"></a>

You build a simulation twin of the Annin Robotics AR4 arm using only its documents. Your agent
reads the manual, datasheets and Annin's spreadsheets into a kDB (Knowledge DB). Every number in
the kDB cites the sentence or spreadsheet cell that states it. Your agent then uses those numbers
to model each link in FreeCAD through MCP. You assemble the links into a Newton model. Your model
must pass the checks in this repository.

The [project page](https://aegean.ai/aiml-common/projects/robotics/ar4-digital-twin) describes
the task and its grading. This repository contains the environment, an agent starter and the
tools that check your work. At grading time, the course runs the checks listed in
[How the course grades](#how-the-course-grades).

## Where the tools fit

You build the orange boxes. The course provides the blue boxes. You submit the green boxes with
your code.

```mermaid
graph TB
    docs["AR4 manual, datasheets, spreadsheets<br/>and the few other sources listed below"]
    kdb["kDB of AR4 specs<br/>every value with a cited source"]
    agent["Your agent, on Pydantic AI<br/>reads the documents, drives FreeCAD"]
    kcheck["okf-validate, okf-ground<br/>kdb-tools with the ar4 profile"]
    mcp["twin-blwfish<br/>FreeCAD MCP server, every call logged"]
    freecad["FreeCAD 1.1.3, headless<br/>parametric parts"]
    cad["cad/<br/>one FreeCAD document and mesh per link"]
    build["twin/build.py<br/>Newton ModelBuilder"]
    calllog["logs/mcp-calls.jsonl<br/>the agent's tool calls"]
    check["twin-check<br/>Newton harness checks"]

    docs --> agent -->|"writes"| kdb
    kdb --> agent
    kdb --> kcheck
    kcheck -->|"findings to fix"| agent
    agent <-->|"MCP over stdio"| mcp
    mcp <--> freecad
    mcp -->|"records"| calllog
    freecad -->|"exports"| cad
    cad --> build
    kdb -->|"masses, limits, gear ratios"| build
    build --> check
    check -->|"findings to fix"| agent

    classDef yours fill:#e65100,stroke:#bf360c,color:#fff
    classDef given fill:#0277bd,stroke:#01579b,color:#fff
    classDef data fill:#2e7d32,stroke:#1b5e20,color:#fff
    class agent,build yours
    class docs,mcp,freecad,check,kcheck given
    class kdb,cad,calllog data
```

You cannot use the public AR4 URDF or Annin's CAD files as sources. You must get geometry from the
dimensions in the documents. You must get masses from material densities and datasheets.

You may also use two kinds of software as sources, only for the values named here:

| Source | You may cite it for |
|---|---|
| The lab's AR4 firmware, `annin_ar4_firmware/AR4_teensy/AR4_teensy.ino` in [aegean-ai/ar4_ros_driver](https://github.com/aegean-ai/ar4_ros_driver) | each joint's velocity limit (`JOINT_MAX_SPEED`) |
| The gripper driver: [ar4_ros_driver](https://github.com/ycheng517/ar4_ros_driver) (its gripper driver configuration and code, the gripper firmware `AR4_nano.ino`, and the jaw travel the driver reads as its closed and open positions, which is 14 mm in the driver's `ar_gripper_macro.xacro`) and the [Arduino Servo library](https://github.com/arduino-libraries/Servo) the firmware uses | the gripper's `jaw_force` and `jaw_speed`, and the values you compute them from |

Cite the file, commit and line or key, just as you cite a PDF page. You cannot use anything else
in these repositories as a source. Do not use the URDF or the driver's description package for
geometry, mass or inertia. You may use the jaw travel from that package only to compute
`jaw_force` and `jaw_speed`. You cannot use it to size the gripper.

The gripper is the one exception. You model Annin's servo gripper from Chapter 5 of the AR4 MK4 robot
manual v1.1. The manual does not give the gripper's dimensions. You may use the gripper STEP files in
`AR4-Servo-Gripper-CAD.zip` in the
[Annin-Robotics/downloads](https://github.com/Annin-Robotics/downloads) repository as a source
for the gripper only. Measure the dimensions you need, such as the jaw stroke. Cite each
measurement in your kDB.

## Models and agents you may use

You must build the agent yourself in Python with Pydantic AI. The course does not accept
commercial agent products or hosted agent services. These include the ChatGPT, Claude or Gemini
apps, Claude Code and hosted agent platforms. The course also does not accept a framework that
runs its own agent to write the kDB or drive FreeCAD.

You may get the model behind your agent from one of three places:

1. A local OpenAI-compatible server with an open-weight model, such as Ollama, llama.cpp, vLLM,
   SGLang or LM Studio.
2. A free model on [OpenRouter](https://openrouter.ai/models), whose model ids end in `:free`.
   Free models are rate limited, so your runs are slower.
3. A paid model on OpenRouter, with a strict credit limit set on your API key before you start.

You cannot use another hosted model API. Keep your OpenRouter key in an environment variable.
Never put it in a file you commit. The starter reads it from the variable named in `kdb.toml`.

## Set up

You need Docker. Build the project image once from the repository root:

```bash
docker build -f docker/Dockerfile -t ar4-twin .
```

The image contains FreeCAD 1.1.3, the blwfish server, Newton 1.7.0 and the tools below. Their
versions are pinned. `docker/run.sh` runs any command in the image with the repository mounted at
`/work`. The container uses `.home/` as its home directory and writes logs to `logs/`. Both
directories stay in your checkout. Git ignores them.

## Run

Start your agent from `starter/`. It runs on your machine with uv. It starts the FreeCAD server
through `docker/run.sh twin-blwfish`. Its README explains what it already does and what you need
to do.

```bash
cd starter && cp kdb.toml.example kdb.toml && uv sync
uv run twin --kdb ../kdb --repo .. ingest ../kdb/documents/ar4-manual.pdf
uv run twin --kdb ../kdb --repo .. cad links/link-2.md
```

Check the kDB, your agent's FreeCAD calls and the twin:

```bash
docker/run.sh okf-validate kdb
docker/run.sh okf-ground kdb
docker/run.sh twin-mcp-log summary logs/mcp-calls.jsonl
docker/run.sh twin-guisave               # save every document in cad/ once with GUI FreeCAD
docker/run.sh twin-sync                   # the FreeCAD documents in cad/ against the kDB
docker/run.sh twin-check twin/build.py
docker/run.sh twin-check twin/build.py --json   # a report your agent can read
```

Each check exits 0 when there are no errors. It exits 1 when there are errors. It exits 2 when it
could not run.

## The kDB

The kDB is an OKF bundle in `kdb/`. Put the documents under `kdb/documents/`. Put highlighted
copies of the PDFs under `kdb/annotated/`. Give each arm part one page. List its numbers under
`quantities`:

```yaml
type: Joint
title: J2
parent: /links/link-1.md
child: /links/link-2.md
quantities:
  upper_limit: {value: 90, unit: deg, source: manual-p37-2}
  velocity_limit: {value: 180, unit: deg/s, formula: "6 * /motors/j2.md#max_speed / /gearboxes/j2.md#ratio"}
```

Each quantity cites a source on its page or gives a formula that uses other quantities. A source
is a sentence in a PDF or a spreadsheet cell. Cite a spreadsheet cell by file, sheet and cell:

```yaml
sources:
  - {id: dh-d1, resource: /documents/ar4-dh.xlsx, sheet: DH, cell: C2, value: "150"}
```

Put values from the firmware or driver in a CSV file under `kdb/documents/`. Use one row for each
value. Include the file, commit and line or key for each value. Then cite the CSV cell in the
source, as in
`{id: j1-speed, resource: /documents/driver-values.csv, cell: B2, value: "60"}`.

The `ar4` profile checks the pages. Every quantity needs a number and a unit from
`twin_tools.units`. It also needs a source or a formula. The check recomputes each formula. The
result must match the stated value. A Joint needs its two limits, a velocity limit, an effort
limit and its four DH quantities. It must connect two Link pages. A Link names its Material page.
A Material needs its density. A Gearbox needs its ratio. A Gripper needs its `jaw_stroke`,
`jaw_force`, `jaw_speed` and `material`.

`twin/build.py` reads every number with `twin_tools.kdb.si`. This function converts each value to
SI units:

```python
from twin_tools.kdb import si
upper = si("joints/j2.md", "upper_limit")   # 90 deg on the page, 1.5708 rad here
```

A Joint states its row of Annin's DH table as `dh_theta_offset` and `dh_alpha` for angles, and
`dh_d` and `dh_a` for lengths. A zero still needs a unit and a source. Use standard DH, as in
Annin's spreadsheet. Frame n is the frame of link n. Joint n turns about the z axis of frame n-1.
The world frame is frame 0. Link n's transform is
`A_n = Rz(theta_offset_n + q_n) Tz(d_n) Tx(a_n) Rx(alpha_n)`.

`twin_tools.dh` builds the frames from these rows. `dh.row("joints/j2.md")` reads a joint's row
with `si`. `dh.frames(rows, q)` returns `[T_00, T_01, ..., T_0n]`. `dh.axes(frames)` returns the
origin and unit z of frame n-1 for each joint n.

`twin-check` finds the arm's joints by their labels `J1` to `J6`. It reads joint n's DH row from
`joints/j<n>.md`. For each pair of labeled joints J(n-1) and J(n), it checks the angle and
distance between their axes against alpha and a of row n-1. When all six labels are present, it
also checks each axis against the frames from the six rows. It does not check a joint with any
other label. If any label from `J1` to `J6` is missing, it skips the full-chain check without a
finding. The summary then says `kinematics pairs only`.

## Train the skills

After your twin passes `twin-check`, build the pipeline that trains the `pick` and `place` skills
on it with PPO from rsl_rl. Then chain the skills and judge the result. Train on your own GPU or
on Colab. Your skills must use the interface in `src/twin_tools/skill.py`. The task constants are
in `src/twin_tools/task.py`. The [pipeline guide](docs/pipeline-guide.md) covers each part. It
includes the settings, rewards and rsl_rl configuration that trained working skills on the
course's reference twin.

## How the course grades

The course grades your twin and your two skills together. It builds your twin from
`twin/build.py`. It loads your `pick` and `place` skills. It runs them in 512 worlds through the
course's pick-and-place environment. Your grade is the fraction of those episodes that succeed.
An episode succeeds when the cube rests in the box and the gripper is empty. Both conditions must
stay true for `HOLD_S` (0.5 s, 25 control steps in a row).

The plan is fixed: `pick`, then `place`. The grader runs `pick` until the cube has been held for
`HOLD_S`. It then hands the world to `place` at once. It restarts the arm targets and the last
action as the skill's start requires. Each action gets 5 s. The episode fails if a skill does not
reach its goal in that time. The episode also fails if the cube moves beyond 1 m of the base or
the world becomes non-finite. The judge decides every episode from the logged state. It does not
use claims from the executor.

You can estimate your grade with the practice seed. The constants are in
`src/twin_tools/task.py`: `EVAL_EPISODES` is 512, `ACTION_TIMEOUT_S` is 5.0, `HOLD_S` is 0.5 and
`PRACTICE_SEED` is 30000. Chain your skills as the [pipeline guide](docs/pipeline-guide.md)
describes. Use `PRACTICE_SEED` wherever the guide asks for a seed your training never used. Draw
512 episodes from it. Your chain is not the course's grader, so your estimate will not
match your grade exactly.

The course trained its own skills on other seeds. Keep `PRACTICE_SEED` out of your training seeds
too. Training a skill on the practice worlds makes your estimate too high.

The practice seed does not decide your grade. The course uses a different, unpublished seed for
evaluation. A skill that works only on the practice worlds loses points. The speed and
self-collision flags in a round's report are informational. They do not change a verdict or the
success rate.

Before each round, the course checks your submission. It refuses to grade your submission if any
of these checks reports an error, and it tells you why:

1. `okf-validate` on `kdb/` with the `ar4` profile. The grader checks the pages only and does not
   open a lake, so the `action.no-lake` warning does not matter.
2. `okf-ground` on `kdb/`.
3. `twin-sync` on `cad/` against `kdb/`.
4. `twin-check` on `twin/build.py`.
5. `check_skill` on your `pick` and `place` skill files.

Warnings do not cause the course to refuse a submission. The grader takes `twin/build.py`, `kdb/`
and `cad/ar4.FCStd` from your one repository. The round's record names that assembly. The grader
refuses a submission if `cad/ar4.FCStd` is missing. It also refuses one if `kdb/` or
`cad/ar4.FCStd` is a symlink to a place outside the repository. `twin-sync` compares only the
documents at the top of `cad/` with the kDB. Grading does not check the gripper's documents in
`cad/gripper/` against the kDB. Check them yourself. Run every check on your submission before
you hand it in.

## Tools

| Tool | What it does |
|---|---|
| `twin-blwfish` | Starts the [blwfish FreeCAD MCP server](https://github.com/blwfish/freecad-mcp) (v8.4.0) on stdio behind the call logger. Point your agent's MCP configuration at it. |
| `twin-mcp-log` | `run` logs every message between an agent and a stdio MCP server. `summary` lists the tool calls in a log and marks the failed ones, including failures the server reports as successes. |
| `twin-check` | Loads `twin/build.py`, builds the Newton model and checks it: every link has mass, every joint has limits, an effort limit and a velocity limit, every one of those values and every shape density was read from the kDB, the gripper built alone matches the one on the arm, the axes of the joints labeled `J1` to `J6` follow the DH rows in the kDB, the arm released at rest under gravity stays finite and inside its limits, and the gripper holds the course cube. |
| `twin-guisave` | Opens every `.FCStd` under `cad/`, `cad/gripper/` included, in GUI FreeCAD on a virtual display, shows the parts, gives each assembly joint its view provider, solves the assembly and saves. Run it in the container after every change to `cad/`. |
| `twin-sync` | Opens the FreeCAD documents in `cad/` with `freecadcmd` and compares them with the kDB: every spreadsheet reference names a quantity, every spreadsheet value matches it (in the assembly's sheet too, if it has one), every sketch constraint and pad length is bound to the spreadsheet, every STL matches its recomputed part, and every link sits at its DH frame in `cad/ar4.FCStd`. Run it in the container. |
| `okf-validate`, `okf-ground` | The [kdb-tools](https://github.com/aegean-ai/kdb-tools) checks, with the `ar4` profile's rules. `okf-ground` checks every source against its document. |

Newton accepts a joint with no limits and a link with no mass without complaint. It uses limits of
1e10 and effort and velocity limits of 1e6. It gives an empty link a mass of 0. It gives a shape
with no density 1000 kg/m³. `twin-check` reports each of these. It also reports any limit, density
or mass that `build.py` types in instead of reading from the kDB with `twin_tools.kdb.si`. The
check follows the exact number object that `si` returned. Pass that number to the builder
unchanged. It reports a typed number even if a read returned the same number. It also reports a
number computed from reads, such as a sum or ratio. If the twin needs a computed value, put it on
a kDB page as a formula quantity and read it. The read must come from the page and quantity that
the value belongs to. Joint `J<n>` reads `lower_limit`, `upper_limit`, `effort_limit` and
`velocity_limit` from `joints/j<n>.md`. A joint with another label reads them from a Joint page.
`JAW1` and `JAW2` read `jaw_stroke` for the open limit, `jaw_force` and `jaw_speed` from your
Gripper page. A shape on a body labeled like a link page, such as `link-2` for
`links/link-2.md`, takes its density from that link's Material page. Any other density must be a
quantity named `density` or ending in `_density`. Any other mass must be a quantity named `mass`
or ending in `_mass`. `twin-check` also reads each of these pages again from disk. Each value
must come from a read of the right kind. A revolute joint's limits, effort limit and velocity
limit come from an angle, torque and angular speed. A prismatic joint's values come from a
length, force and speed. A density comes from a density. A mass comes from a mass. A jaw's closed
limit of 0 needs no page. Findings for the gripper built by `build_gripper()` end in
`(build_gripper)`. Use `--no-trace` while you develop, before your kDB has the values.

`build.py` also defines `build_gripper(builder)`. It builds the gripper alone with its base fixed
to the world and returns the grasp frame. The frame sits midway between the jaws' inner faces. It
also sits halfway along their contact length. Its z axis points out of the gripper. The `gripper`
check builds it and compares its jaws, `JAW1` and `JAW2`, with the jaws on the arm. The `grasp`
check runs last. It runs only when every other check has passed. It places a 25 mm, 50 g cube on
the grasp frame with the jaws open. Gravity pulls along the frame's z axis and out of the
gripper. The cube must fall while the jaws are held open. This confirms that nothing else holds
it. The jaws then close at their effort limit. After they close, neither jaw may sink more than
2 mm into the cube. The summary reports the deeper jaw as `grasp_penetration_m`. The cube may
then slide at most 5 mm in 2 s. The check gives every gripper shape and the cube a friction
coefficient of 0.8 and a stiff contact, regardless of your twin's settings. This includes a
finger or pad on a body welded to a jaw. Such a shape counts toward that jaw's penetration. Use
`--no-grasp` to skip this check.

## Known issues with the FreeCAD server

blwfish v8.4.0 on FreeCAD 1.1.3 has these defects. Your agent will encounter them. It must check
what it built instead of trusting the tool results.

- Many failures come back as a normal result whose text is `{"error": ...}`. `twin-mcp-log summary`
  counts these as failures, and the starter sends them back to the model.
- Some failures come back with no error at all, such as
  `{"result": "No active document. Call view_control(operation='create_document') first."}`.
- `execute_python` can return only a style tip while the code it ran had no effect. Assigning a
  new shape to a parametric object such as a `Part::Box` and then calling `recompute()` rebuilds the
  box from its own parameters, so a cut made that way disappears.
- `add_constraint` with an expression FreeCAD cannot resolve adds the constraint with value 0 and
  reports success.
- `add_rectangle` and `add_circle` add their own fixed size and position constraints. Your own
  constraints on top over-constrain the sketch. The features built on it then fail to compute,
  while `pocket` and `recompute` still report success and the measurement tools report the last
  valid shape.
- `varset_operations` with `add_property` ignores its `value`, so the property stays at 0. Set the
  value afterwards with `set_property` and read it back.
- `execute_python` can save the open document by itself, and the result then carries an `autosave`
  field. A value you changed only to test the part can end up in the saved file, so set it back
  and save again before you export.
- `get_mass_properties` fails because the Body's shape is a compound. Measure `Shape.Solids[0]`.
- Exports and saves work only under the home directory (`/work/.home` in the container) or `/tmp`.
- FreeCAD rejects spreadsheet aliases that are unit symbols, such as `W` or `T`.


## Keeping FreeCAD in sync

`twin-sync` finds where your FreeCAD documents have drifted from your kDB. Give each link one
document named `cad/<page stem>.FCStd`. Put its mesh at `cad/<page stem>.stl`. These files
correspond to the page `kdb/links/<page stem>.md`. The assembly is `cad/ar4.FCStd`. `twin-sync`
compares only the `.FCStd` files at the top of `cad/` with the kDB. It does not check the
gripper's documents against the kDB. Keep them in a subdirectory such as `cad/gripper/`. Check
them against the kDB yourself.

After each change, save every document in `cad/` once with GUI FreeCAD by running
`docker/run.sh twin-guisave`. The FreeCAD MCP server saves without the GUI. GUI FreeCAD then
opens the parts hidden and the joints without markers. `twin-sync` reports any document under
`cad/` that was not saved this way as `sync.gui`. Grading refuses it.

Each link document has a spreadsheet labeled `kDB`. Row r contains three cells:

| Cell | Holds | Example |
|---|---|---|
| A | The quantity's reference | `/links/link-2.md#length` |
| B | Its value, with an alias | `280`, alias `length` |
| C | The value's unit, a key of `twin_tools.units` | `mm` |

The assembly may also have a `kDB` spreadsheet for quantities it binds itself, such as the
gripper's `jaw_stroke`. `twin-sync` checks its rows in the same way with `sync.ref` and
`sync.value`. An assembly with no `kDB` sheet does not produce a finding.

Column B contains a plain number in the unit from column C. The tool reads the sheet through row
500. Bind every sketch dimension and feature size to an alias, as in the expression `kDB.length`.
You may also use a chain of expressions that ends at an alias, such as a pad length bound to a
VarSet entry that is bound to the sheet. You may give the sheet object any name. Give it the
label `kDB`. A number typed into a sketch or pad is a second copy of the kDB value. That copy can
drift.

The origin of a link's document is its DH frame. The base is frame 0. The child link of
`joints/j<n>.md` is frame n. A link document produces a finding if its stem is neither `base` nor
the child of a joint page. In `cad/ar4.FCStd`, place each link as an object whose label is the
link page's stem, such as `link-2`. It can be a top-level object or be nested in a Part or
Assembly. The check uses its global placement. After `cad/ar4.FCStd` exists, every link document
in `cad/` must appear in it.

```bash
docker/run.sh twin-sync                   # reads cad/ and kdb/
docker/run.sh twin-sync cad --json        # a report your agent can read
```

| Rule | It reports |
|---|---|
| `sync.ref` | A cell in column A that names no kDB quantity, or a document with no `kDB` spreadsheet. |
| `sync.value` | A value in column B that differs from the kDB value, after conversion to SI, by more than 1e-9 relative. |
| `sync.free` | A sketch distance, radius, diameter or angle, or a Pad, Pocket, Revolution, Groove or primitive size, with no expression that reaches a `kDB` alias. |
| `sync.export` | An STL whose volume differs from the recomputed part by more than 0.5%. Export again after the kDB changes. The STL must be in millimetres. |
| `sync.frame` | A link whose placement in the assembly differs from its DH frame at q = 0 by more than 1e-6 m or 1e-6 rad, a link document missing from the assembly, or a link document with no DH frame. |
| `sync.load` | A document FreeCAD cannot open or recompute, or `freecadcmd` missing. |
| `sync.gui` | A document anywhere under `cad/`, `cad/gripper/` included, saved without the GUI (it has no `GuiDocument.xml`), or an assembly joint with no view provider or hidden. Run `twin-guisave`. |

The exit status is 0 when there are no findings. It is 1 when there are findings. It is 2 when
the tool could not run.