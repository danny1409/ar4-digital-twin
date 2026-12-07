# Source decisions in this twin

Every exception to "cite the manual, a datasheet or Annin's spreadsheet directly" is listed here:
what was done, why, and where the original is. Wherever a derived copy of a document is cited, the
original file sits beside it in `kdb/documents/`. Open questions for course staff are marked.

## Results and decisions (summary)

**Scores (installed, twin with motor bodies).** Pick then place, chained with the executor and judge: **72.1% on the
practice seed** (512 episodes, used once for this pair), **69.6% on 2048 episodes of the second validation seed (54321)**,
which is at or above the 65% merge line fixed in advance, so `motor-bodies` was merged. Pick hands over in about 71-74%
of episodes and place lands about 97% of those handovers. The pipeline guide's reference chain is 63%. GPU contacts are
not deterministic: the same skills on the same 2048 episodes vary by 2-3 points between runs, so differences smaller than
that are noise. Details: [Retraining results](#retraining-results-twin-with-motor-bodies).

**Installed skills.** `skills/pick.pt` is iteration 1275 of `runs/pick-motors`; `skills/place.pt` is iteration 700 of
`runs/place-motors`; both warm-started from the v1 pair below and chosen by chained score.

**The v1 pair (twin without motors, tag `v1-submission`):** 71.7% on the practice seed, 72.9-74.5% on 2048 episodes of
seed 54321 (73.0% with the executor and judge). Pick hands over in about 75-78% of episodes, place lands about 95%.
`skills/pick.pt` was iteration 700 of `runs/pick-fixhome` (retrained from
the corrected, straight-down start pose; [correction](#correction-the-pick-start-pose-and-the-retrained-skill)).
`skills/place.pt` was iteration 575 of `runs/place-seed1`, the best of the top three screens re-scored on 2048 episodes.
A later pick run screened up to 2 points higher on its own, but chained with place 575 it scored 54-58% against 74.5%:
place lands only 68-75% of its handovers, because place learned the grasps pick 700 hands over and does not transfer to
the later ones.

**Why the chain fails** (pick failures, 2048 episodes): the `holding` predicate lapsing while the cube is still lifted
9.8% of episodes (penetration over its 2 mm bound in 6.4%, the cube off the jaw faces in 3.3%), the cube physically
dropped 5.9%, ejected beyond 1 m 5.9%, knocked away before the grasp 3.3%. The lapses come with a tilted grasp (the cube
5.1 degrees off the jaw frame at a lapse against 2.9 in a successful hold, at the same arm speed), so they are the grasp
and the sourced 126.6 N jaw force, not motion. Place times out on about 5% of handovers.

**Key source decisions** (each detailed below):
- Straightened copies of the J1, J4, J5 and J6 motor datasheets (rotated pages okf-ground cannot match), and OCR'd copies
  of J2 and J3 (text drawn as outlines): [derived copies](#derived-copies-of-datasheets).
- J5 uses the datasheet of the part number Stepperonline's AR4 package lists, not the one the manual prints:
  [values chosen or derived](#values-chosen-or-derived).
- Link geometry is a placeholder tube (the only citable cross-section, the J4 shaft tube in inches, converted by a
  formula): [known gaps](#known-gaps).
- The arm's mass is 0.15 kg against the manual's 12.25 kg (thin tubes, no motors), a known gap: [known gaps](#known-gaps).
- The gripper's sizes are measured from Annin's STEP files and its stroke is the driver's 14 mm jaw travel, a stand-in
  for a stroke the STEP parts cannot give: [the servo gripper](#the-servo-gripper).

**Open questions for staff.** May the kDB cite a straightened or an OCR'd copy of a datasheet? How are dimensions that
appear only in images (manual p359, chapters 1 and 2) to be cited? How is a jaw stroke to be measured from STEP parts with
no assembly pose? Is a stall-torque grip force expected, and what penetration does the course's `holding` allow? How
should the repository be shared for grading?

**Videos.** `media/` (see `media/README.md`): `pickplace/watch.py` records chained episodes and renders them. The committed
`media/chain-successes.gif` shows four **selected** successes, not a random sample; the first-four-worlds and the
pick-failure videos are produced locally by the same script. They were re-recorded on the twin with motor bodies with the
installed skills (pick 1275, place 700) on seed 77777 at 1920x1080; the colours (grey links, black motors, assumed PETG
blue gripper, orange cube) are display-only, set on the played-back model in `watch.py`. The twin itself, `build.py`
included, was not changed for the videos: the motor boxes were already drawn as visible, collision-free shapes.

## Motor bodies (branch `motor-bodies`, through `twin improve`)

- **Sources.** The six StepperOnline product pages (Description tab printed to PDF), in `kdb/documents/jN-*-product-page.pdf`.
  Net `Weight:` lines: J1 602 g, J3 694 g, J4 338 g, J5 450 g, J6 0.38 kg; J2's page has none. No page states a gross weight.
  The motor-step workbook has no mass, weight or kg cells. J5's page is the manual's part (p48, `17LS19-1684E-200G-AR4`),
  not the replacement whose datasheet gave J5's holding torque.
- **Envelope.** frame × frame × `body_length`, or `motor_length + gearbox_length` where no body length is stated (J2
  128 mm, J3 106 mm; J3's comparison table says 110.5 mm, which the agent was told not to read), or `motor_length` for the
  lead-screw motor (J5, 48 mm).
- **J2's mass** = mean of weight / envelope over the geared units with weights (J1 3430, J3 3712, J4 4355, J6 4003 kg/m³;
  mean 3875) × 57 × 57 × 128 mm = 1.611 kg, as a formula on `motors/j2.md`. **External cross-check only:** J2's
  derived mass (1.611 kg) agrees within 2.4% with StepperOnline support's statement of approximately 1.65 kg (reply to
  a website chat, received by email on 2026-12-02: "The net weight of the 23HS22-2804D-YGS50-AR4 gear motor is
  approximately 1.65 kg."). The email is not a document in `kdb/documents/`, so the kDB keeps the formula, which is
  reproducible from the published product pages; the email is not committed and nothing in the kDB or `build.py` uses it.
- **Mounts**, cited per motor: J1 base (p73 "Install motor assembly onto base"), J2 link-1 (p117 "...J2 motor mount plate
  to the J1 base platform"), J3 link-2 (p130 "Secure J3 motor assembly to J2 arm"), J4 link-3 (p162, the J4 motor mount
  block; the sentence does not name the housing, so link-3 is the agent's reading of the assembly order), J5 link-4 (p161
  "secure J5 motor mount to J4 tube"), J6 link-5 (p192 "Install J6 motor into J6 housing").
- **In the twin.** One box per motor on its mount link, centred on the driven joint's axis, mass only (no collision), its
  density `jN_motor_density` on the link page (twin-check traces a link's shape densities to that page). Total 4.344 kg
  against 12.25 kg; per body: base 0.607, link-1 1.643, link-2 0.750, link-3 0.343, link-4 0.491, link-5 0.385 kg.
- **Two failed attempts, and the code fixes they led to.** (1) The agent also rebuilt link CAD documents for a mass finding;
  link-5's mesh came back with link-4's size. The CAD agent's validator copied whatever mesh the agent named, to the link
  the agent named, checked only against the agent's own expectation, and `.home/out/` still held older builds. Now the
  file goes only to the link asked for, must be written during the run, must match its own page's tube volume, and is put
  back if twin-sync then fails; and the fix agent's tools are chosen per finding group in code (FreeCAD tools only for
  twin-sync findings). (2) The six mount citations ran in parallel (Pydantic AI runs one response's tool calls at once)
  and rewrote the 23 MB annotated manual concurrently; the damaged copy made okf-ground run for over 25 minutes. Now
  kDB-writing tools take one lock, the highlight is written to a temporary copy that must read back before it replaces
  the annotated manual, and each check has a 900 s timeout.
- **Skills.** `skills/pick.pt` and `skills/place.pt` were trained on the twin without motors; on this twin they score
  pick 5.5%, chained 4.1% (512 validation episodes; place still lands 95% of its handovers). The added load sags the
  shoulder about 1° under the position gains (load / stiffness), which the grader's gains share, so the skills are
  retrained rather than the gains changed.
- **Retraining plan.** Pick warm-starts from iteration 700 on two seeds: seed 3 on the laptop (`runs/pick-motors`), seed
  4 on Colab (`colab/train_pick.ipynb`), each screened on validation seed 12345. The pick is the one that chains better
  with place 575 on the second validation seed (54321). Then the handover bank is re-recorded with that pick on this twin
  (the v1 bank kept as `runs/handover_bank-v1.pt`), and place warm-starts from 575 on the new bank, selected by chained
  score with the chosen pick. The practice seed is used once, on the final pair.
- **Merge rule, fixed before any result.** The deciding number is the final pair's chained score on 2048 episodes of the
  second validation seed (54321) with the executor and judge, the measure v1 has as 73.0% (512 episodes would be about
  ±2 points noisier; v1's 71.7% is a practice-seed number and is not the comparison).
  **At or above 65%** (above the course's 63% reference): merge `motor-bodies` into `main` and submit it. **Below 65%:**
  submit `v1-submission`, keep `motor-bodies` pushed as documented work ("the agent found and fixed the mass gap;
  retraining on the heavier twin reached X%"). The practice-seed number is reported either way and does not change the
  decision.

### Motor CAD documents (branch `motor-cad`; evidence in `docs/motor-cad/`)

- **What and why.** The professor's requirement is that the agent draws the physical arm in FreeCAD; the motors were only kDB-bound
  boxes in `build.py`. `twin cad-motor jN` (the CAD agent over MCP, its own validator) draws each motor into `cad/motors/jN.FCStd`
  with its STL; `assemble_motors.py` places them on `cad/ar4.FCStd`'s arm in `cad/with-motors/ar4-with-motors.FCStd`. CAD only:
  `twin/build.py`, `skills/` and every mass are unchanged (`git diff main -- twin/ skills/` empty; 75 existing quantities identical).
- **Shafts.** The product pages state them (J1/J3 Φ8 × 21.5 mm, J2 Φ14 × 35, J4 Φ7 × 20, J6 Φ8 × 20; J5: lead screw Φ8 × 200 and rear
  shaft Φ5 × 13), so they were ingested by the project's ingest agent with citations (`shaft_diameter`, `shaft_length`,
  `rear_shaft_*`) and drawn as cylinders. **J5's 200 mm rod is the lead screw** (the linear actuator that drives J5), so it is named
  as such in the document (`Pad_lead_screw`, required by the check), the README and `cad/motors/README.md`. The labelled output-end
  block (a frame x frame block for the length by which the envelope exceeds motor + gearbox) is kept only as the fallback for a page
  with no shaft; none of the six pages lacks one.
- **Layout is an assumption** (the pages give lengths and diameters, not positions; the manual does not say which end of a motor
  its output is on): the drawing's origin is the driven joint's axis frame, the twin's box is centred on it, the body is flush
  against its +z face and the shaft leaves it, the gearbox's cross-section is the motor's frame. Where the page's body length is more
  than motor + gearbox (J1 4.5 mm, J4 6.5 mm) that stays undrawn at the rear. Not in the simulation either way.
- **Why not `cad/ar4-with-motors.FCStd`.** With any extra document in `cad/`, the grader's `twin-sync` reports 3 findings (no kDB
  sheet, no STL, not in the assembly; tried with a throwaway copy, removed at once). Subfolders are not read (`cad/gripper/`), so the
  assembly is `cad/with-motors/ar4-with-motors.FCStd`. With both folders present, `twin-sync` on `cad/` is 0 findings, 8 documents.
- **Drift check.** `scripts/motor_cad_check.py` (container, stdlib plus `twin_tools`): rows equal the kDB values `build.py` reads
  (`frame_size`, `envelope_length`) and every quantity a part needs, no typed number in a sketch or pad, the STL's bounding box, the
  lead-screw name, a document missing for a motor with a mount, a motor misplaced in the assembly. Used by the agent's validator,
  `precheck.sh`, the tests and `twin improve` (findings of source `motor-cad` unlock the FreeCAD tools only; `rebuild_motor_cad`
  keeps the old files if the redraw still fails; `assemble_motors_and_guisave`).
- **What the assembly shows** (`docs/motor-cad/assembly.txt`): shafts and J5's lead screw pass through no other part (the links are
  thin placeholder tubes) except J6's shaft, 892 mm3 into the gripper's base block: only what the drawing shows.
- **A bug it found.** An ingest rebuilds a page body from its quantities and sources, which dropped the "mounted on" sentence from
  the motor pages (it only survived through `motors._with_mount_line`). `ingest._body` now renders it from `mount` and
  `mount_source`; regression test in `test_motors.py`.

### Retraining results (twin with motor bodies)

All screens are 512 episodes of validation seed 12345; the deciding scores are 2048 episodes of seed 54321 with the
executor and judge (`pickplace.rescore`).

- **Pick, seed 3** (`runs/pick-motors`, laptop, 700 to 1300): from 5.5% at the start to a best screen of 72.9% at 1275
  (72.5% at 1250, 71.9% at 1225). Chained with place 575 on seed 54321: 1275 67.9% (pick 74.2%, place given handover
  91.6%), 1250 66.1%, 1225 63.9%.
- **Pick, seed 4** (`runs/pick-motors-colab-seed4`, Colab, 700 to 1300): higher screens, 80.3% at 1300, 79.5% at 1250,
  76.8% at 1275. Chained with place 575: 1275 57.3% (pick 82.5%, place given handover 69.5%), 1250 53.8%, 1300 53.4%.
  Place 575 times out on about a quarter of these handovers, the same non-transfer to a different pick's grasps seen
  in v1. By the rule fixed beforehand (the pick that chains better), **seed 3's 1275** was chosen; seed 4 with its own
  retrained place was not tried.
- **Handover bank** re-recorded with seed 3's 1275 on this twin (training seed 777): 19022 handovers from 25785 pick
  episodes (74%); cube height at handover median 0.097 m. The v1 bank is kept as `runs/handover_bank-v1.pt`.
- **Place** (`runs/place-motors`, seed 2, warm-started from 575, to 1000, scored on the chain with pick 1275): screens
  64-72.5%, best 72.5% at 850, 72.1% at 700; place given handover 92-98%. Top three on seed 54321: **700 69.6%**
  (pick 72.0%, place given handover 96.7%), 850 68.8%, 950 68.3%. 700 installed.
- **Final pair** (pick 1275, place 700): **69.6%** on seed 54321 (2048 episodes, executor and judge), at or above 65%,
  so `motor-bodies` merges into `main`. Practice seed, once: **72.1%** (pick 73.8%, place given handover 97.6%).
  `check_skill` passes for both, and `scripts/precheck.sh` passes.
- **Before and after on the same twin** (2048 episodes of seed 54321, executor and judge; `.home/chain_pair.py`, log
  `runs/place-motors/before_after.log`): the v1 pair 5.6% (pick 6.3%, place given handover 88.4%); pick 1275 with place
  575 67.5% in a second run (67.9% in the first; place given handover 92.7%, 91.6%); pick 1275 with place 700 69.5% in a
  second run (69.6% in the first; place given handover 97.4%, 96.7%). Place timeouts fall from 107 to 37-49 per 2048
  episodes. The chained gain from retraining place is +1.9 points on two runs each, small next to the 2-3 point run
  noise but in the same direction in all four runs; pick (about 72%) is what caps the chain.
- **Fresh seed, run after the decision.** Seed 54321 was also a selection seed (the rescores that chose pick 1275 and
  place 700 used it), so after the merge both submissions were scored on seed 77777, which nothing was selected or
  trained on: 2048 episodes, executor and judge, each pair on its own twin (`.home/chain_pair.py seed=77777`; v1 from
  the `v1-submission` tag). Motor pair **68.9%** (pick 71.0%, place given handover 97.0%); v1 pair **72.3%** (pick 75.9%,
  place given handover 95.2%). This check did not decide anything; the rule's decision (65% or more merges) holds on
  both seeds, and the motor pair's 3-4 point gap to v1 on its lighter twin is the same on both.
- **Future work, not done by choice: seed 4 with its own place.** Seed 4's pick hands over more often (79-82% on seed
  54321 against 71-74%), so a place retrained on a seed-4 handover bank could chain higher than the installed pair. It
  was not run because the pick was to be chosen, before any place retraining, by chaining with place 575 (fixed in
  advance), and the result met the merge rule. The next step would be: re-record the bank with seed 4's `pick_1275`,
  warm-start place from 575 on it, and compare its final pair with this one on 2048 episodes of seed 54321.

## Results (updated as the runs finish)

| Skill | Selected by | Validation seed 12345 | Practice seed 30000 (512 episodes, once) | Status |
|---|---|---|---|---|
| `pick` (`skills/pick.pt`, iteration 700 of `runs/pick-fixhome`, warm-started from seed 0's iteration 575) | best of 9 screens, 600-800 | 79.7% (75.6% when re-run inside the chain) | **76.2%**, 2.8 s to success | installed, `check_skill` ok |
| `place` (`skills/place.pt`, iteration 575 of `runs/place-seed1`, 600 iterations from scratch) | top 3 of 24 screens re-scored on 2048 episodes of a second validation seed (54321) | 71.9% on seed 12345 (screen); 72.9% chained on seed 54321 (2048 episodes) | see the chain row | installed, `check_skill` ok |
| Chain, pick then place, with these two skills | | 72.9% (seed 54321, 2048 episodes) | **71.7%** (512 episodes, once): pick reaches the handover on 75.6%, place lands 94.8% of handovers, 1.9 s | `precheck.sh` passes |

Place selection: the 24 screens (every 25 iterations, 512 episodes, seed 12345) put iteration 450 first (72.1%) and 575 second
(71.9%). Re-scored on 2048 episodes of seed 54321, 575 scores 72.9% (95.9% of handovers placed), 350 71.5% and 450 70.7%, so 575 was
installed; the run's own built-in practice estimate was for 450 (70.7%) and is not the installed skill's. The chain is capped by pick:
it hands over on about 75-77% of episodes. The same skill on the same 2048 episodes (seed 54321) scored 78.2% in one run and 75.1% in
the next, because GPU contacts are not deterministic; read the shares below, not the counts.

Why pick fails (the 75.1% run): cube more than 1 m away 5.9%, held then failed 15.7% (321 episodes), knocked away before being held
3.3%. Of the 321 that were held and then failed (`pickplace/pick_failures.py`): 121 (38%) ended physically on the table (within
1 cm), and 200 (62%) were still lifted with the `holding` predicate lapsing. Of those 200, penetration over the predicate's 2 mm was
the condition failing most often in 132 (66%; median penetration 1.5 mm at a lapse for the dropped-in-lift ones, 2.6 mm and 97%
over 2 mm for the 73 holding-too-late ones), the cube's centre off the jaw faces in 68 (34%), and the gap almost never. So about
a third of the held-then-failed episodes (6.4% of all episodes) are the `holding` predicate's 2 mm penetration bound being exceeded
under the sourced 126.6 N while the cube is still in the gripper: that is the question for staff (what penetration does the course's
`holding` allow?), and training cannot remove it. The physical drops, the cubes ejected beyond 1 m and the slips along the jaws are a
different, partly trainable problem; a second pick run (below) tests how much.

Moving or tilted? On the 131 episodes whose `holding` lapsed on penetration, at the lapsed steps, against the successes during
their hold (installed pick, seed 54321, 2048 episodes; 73.7% in that run, so this skill has now measured 78.2%, 75.1% and 73.7% on
the same episodes): the fastest arm joint runs at a median 0.84 rad/s in the failures and 0.89 rad/s in the successes (the lift
happens during the hold, so the arm is moving in both), the cube's tilt in the jaw frame is a median 5.1 degrees (p90 24) in the
failures against 2.9 (p90 12), and the jaw penetration 2.5 mm against 0.96 mm. The failures are the more tilted, not the faster:
it is the grasp, not the motion. (The tilt is the cube's rotation relative to the jaws about any axis; the success window also
contains a few earlier, partial holds.)

Second pick run (`runs/pick-seed2`: warm start from iteration 700, new seed 2, to iteration 1000, screened on seed 12345; its
best pick-only screens were 975 at 82.0% and 1000 at 80.7%, against 79.7% for iteration 700, which is within the screening noise).
Chained with place 575 on seed 54321 (2048 episodes), pick 700 scores 74.5% in the same session, 750 71.6%, 925 57.9%, 975 55.2%
and 1000 53.8%: the later picks reach the handover as often (76-80%) but place lands only 68-75% of their handovers, against 95%
for pick 700. Place 575 was trained on handovers from the iteration-700 grasp and does not transfer to the later ones. The gain
from the later pick is not larger than the noise, so **pick 700 and place 575 stay installed** and the practice seed was not
spent again: the practice number for the pair is the single 71.7% above. Using a later pick would need the bank re-recorded with it
and place fine-tuned or retrained (about two hours) for a gain of a point or two at most.

Pick start pose (since 2 Dec): [0, 18.86, 33.09, 0, 38.05, 0] deg, tool vertical to 0.000 deg. The 512-episode numbers carry
about 1.8 points of standard error, and the same skill on the same seed varies by a point or two between runs (GPU contacts
are not deterministic). Pre-submission: `scripts/precheck.sh` (okf-validate, okf-ground, twin-sync, twin-check, `check_skill`
on both skills, and any documents in `cad/gripper/`). There are no gripper documents: the gripper is the kDB's boxes, built in
`twin/build.py` and placed at link 6 in `cad/ar4.FCStd`; `cad/gripper/` is optional and the grader does not look in it.

## Derived copies of datasheets

- **Straightened copies (J1, J4, J5, J6 motor datasheets).** The Stepperonline sheets are landscape
  pages stored with `/Rotate 270`, and `okf-ground` cannot match a highlight on a rotated page.
  `twin ingest` writes `<name>-upright.pdf` beside the original (rotation applied to the page
  content) and cites that copy. *Question for staff: may the kDB cite a straightened copy?*
- **OCR'd copies (J2, J3 motor datasheets).** These two PDFs have their text converted to outlines,
  so `okf-ground` had nothing to quote. `kdb/documents/j2-...ocr.pdf` and `j3-...ocr.pdf` are the
  same sheets with the rotation applied and an invisible OCR text layer added over the unchanged
  drawing. The OCR'd figures were checked against the rendered drawing (J2: holding torque 1.02,
  efficiency 94.00%, max permissible 25.00; J3: 0.39, 94.00%, 10.00). *Question for staff: may the
  kDB cite an OCR'd copy?* If not, delete the J2 and J3 motor and gearbox quantities and their
  effort limits.

## Values chosen or derived

- **d6 = 41 mm** (`ar4-dh.xlsm`, Sheet1 `D18`). The manual's dimension drawing (p359) shows 36.25
  for the last offset, and 36.25 appears nowhere in the workbook. The workbook value is used
  because it is an allowed source that `okf-ground` can check, while p359 is an image. d6 moves the
  flange along joint 6's own axis, so no axis check can detect it. The other DH lengths (d1 = 169.77,
  a1 = 64.2, a2 = 305, d4 = 222.63, in mm) agree with p359.
- **dh_theta_offset is derived, not read.** The workbook's Theta column (B13:B18) is a formula,
  q + offset, evaluated at an example pose whose joint angles are in C4:C9 (J5 sits at 90° there).
  Each joint page carries the two cited cells, `dh_theta` and `example_q`, and `twin dh-offsets`
  writes `dh_theta_offset = dh_theta - example_q` as a formula over them.
- **Joint limits are parsed in code.** The range strings in A4:A9, such as `J2 * ( -42  /  90 )`,
  have irregular spacing that a model cannot reliably copy as a citation, so `twin limits` parses
  them and cites each whole cell.
- **Link material is aluminum 6061-T6, a deliberate choice.** The manual (p6) says only that the
  main structural components are aluminum and names no alloy. 6061-T6 is the usual alloy for
  machined parts like these. Its density, 2.7 g/cm³, comes from the Aerospace Metals datasheet
  "Aluminum 6061-T6; 6061-T651" (`aluminum-6061-t6.pdf`, p1). It is the generic alloy figure, and
  common structural alloys differ by only a few percent.
- **Effort limits** come from the motor datasheets. J1, J4 and J6: `holding_torque * total_reduction
  * efficiency` (the motor binds; the gearbox rating is higher). J2 and J3: `max_torque *
  total_reduction / ratio` (the gearbox rating binds). Holding torque is a standstill figure, so the
  motor-bound values overstate what a stepper gives at speed. If the arm cannot lift in simulation,
  question these first.
- **J6 max permissible torque is 8.50 N m** (row "MAX PERMISSIBLE TORQUE", not the 17.00 "MOMENT
  PERMISSIBLE TORQUE" row below it). Checked against the rendered page.
- **J5 uses a datasheet for a different part number.** Manual p48 prints `17LS19-1684E-200G-AR4`;
  Stepperonline's AR4 package lists `17E19S1684MB4-200RS-AR4` for J5 (holding torque 0.44 N m), and
  that is the datasheet ingested. Annin may have changed the part between revisions. J5 is a
  lead-screw drive: its `effort_limit` is `holding_torque * total_reduction` (the `motor_direct`
  rule), with no efficiency factor because a lead screw has no rated value. That makes it an upper
  bound. `total_reduction` (9.837) is the workbook's own figure for J5.

## The servo gripper

- **Source.** Annin's `AR4-Servo-Gripper-CAD.zip` (Annin-Robotics/downloads, `2025/07/`, commit
  `e5cf6ad`, sha256 `4bd970da…1243c`), used for the gripper only, as the README allows. Its six STEP
  files are in `kdb/documents/gripper-step/`. `twinagent/gripper_measure.py` measures them in the
  container and writes `kdb/documents/gripper-measurements.csv` (one row per quantity, with the
  STEP file, part, zip commit and method); the ingest cites that CSV's cells. Each STEP part is in
  its own local coordinates, not in an assembly pose, and the two rods are not in the zip as STEP,
  so only part sizes and the pinion's geometry are measured: 18 teeth (the tip faces are exactly
  20.0 degrees apart), tip radius 10.541 mm, so module 1.0541 and pitch radius 9.487 mm.
- **`jaw_stroke` is a stand-in: 14 mm per jaw.** Each jaw's open limit reads `jaw_stroke` (README),
  so it is a per-jaw value. The 14 mm is the driver's per-jaw travel (`ar_gripper_macro.xacro` line
  80, `ycheng517/ar4_ros_driver` at `4b88db1`). The README allows that travel only for force and
  speed, not to size the gripper, so this bends that rule. Why: (A) no rail, slot or end stop can be
  measured from isolated parts; (B) the pinion gives 9.487 mm x 35 deg = 5.8 mm per jaw (11.6 mm in
  all), which is not 14 mm and would not even admit the 25 mm cube, so the 35 degrees cannot turn the
  pinion directly; (C) two jaws of 14 mm open 28 mm plus the closed gap, which admits the 25 mm
  cube. *Question for staff: how is a stroke to be measured from STEP parts that carry no assembly
  pose?*
- **Jaw force and speed** come from the DS3225 datasheet (the manual's p281 names the servo; p283
  gives a 5 V supply, so the 5 V column is used): 24.5 kg-cm stall torque and 0.16 s per 60 degrees.
  With the pinion pitch radius as the lever (as chosen): `jaw_force = torque / (2 r) = 126.6 N` and
  `jaw_speed = (60 deg / 0.16 s) * r = 62.1 mm/s`, both written as formulas. The 2 is the
  mechanism: the pinion drives two racks, one per jaw, so each gets half of `T / r`. Assumption: the
  servo turns the pinion 1:1 (the 5.8 mm against 14 mm above says the real linkage may differ). The
  force is a stall figure.
- **Gripper material is PETG**, density 1.27 g/cm3 from the M.G. Chemicals PETG filament datasheet
  (ASTM D 1505; `petg-mg-chemicals.pdf`, p2). The manual (p283-284) says the gripper parts are
  "PETG 50% infill"; the infill is not modeled, so the parts are treated as solid and the mass is
  an upper bound.

## GPU

`docker/run.sh` is course code and takes only `TWIN_IMAGE`, with no extra docker arguments, so it
cannot pass `--gpus`. `scripts/run-gpu.sh` runs the same `docker run` options plus `--gpus all`.
`nvidia-smi` shows the RTX 5070 Ti (12 GB, driver 591.44, CUDA 13.1) from WSL and from the
`ar4-twin` image.

## Known gaps

- **Link geometry is a placeholder tube.** The only citable cross-section is the J4 main-shaft tube
  on manual p27: 1 in OD and 0.035 in wall, stated in inches (the profile's units are only m and
  mm). `links/profile.md` holds the two inch counts, each cited (`tube_od_inches`,
  `tube_wall_inches`), and `twin link-dims` writes `tube_od = tube_od_inches * 25.4` and
  `tube_wall = tube_wall_inches * 25.4` as formulas, so the conversion is visible and recomputed by
  `okf-validate`. Every link uses that tube. Its length is the link's own DH offset: `dh_a`,
  `dh_d`, or `sqrt(dh_d^2 + dh_a^2)` (link-1, which has both). Links with no offset (link-3, link-5)
  and the base are a stub one `tube_od` long. Motor frame sizes and the cross-sections on the
  chapter 1 and 2 drawings are not citable: the datasheet drawing text is split into single
  characters, and the manual's drawings are images.
  *Question for staff: how are image-only dimensions (p359, chapters 1 and 2) to be cited?* The
  base is fixed to the world, so its stub does not affect the dynamics. p359 shows a base footprint
  of about 211.42 x 324 mm as an image; replace the stub if staff allow citing it.
- **Mass against the manual's 12.25 kg** (p360, robot weight with aluminum), measured by building
  the twin and summing Newton's body masses: base 4.7 g, links 1 to 6 33.5, 56.3, 4.7, 41.1, 4.7 and
  7.6 g, so the arm is **0.1525 kg, 1.2% of 12.25 kg, a gap of 12.1 kg**. The gripper adds 0.118 kg
  (total 0.271 kg). The cause is the placeholder: thin-walled tubes (0.889 mm) with no motors,
  gearboxes, belts, boards or enclosure, which are most of a real AR4's mass. The effort limits
  come from the real motors, so the twin has motor-sized torques on a very light arm; expect it to
  respond far more briskly than the real one. Adding the motors as point masses would close most
  of the gap, but their masses are not stated in the allowed documents (the datasheets give no
  weight), so it is not done. *Superseded: the six motors' product pages were later supplied and the motors were added
  (twin 4.344 kg); see "Motor bodies" below.*

## link-1 is cut back to clear the table

The first link-1 tube ran from the world origin to the J2 axis, so its tilted base-end cap dipped
4.5 mm below the table plane and jammed J1 completely (J1 stayed at 0 against a -9 degree target).
Even with the cap exactly touching the table, contact is felt within the 5 mm contact gap and
dragged J1 to 40% of its speed. The diagonal's base end is now cut back until the cap clears the
table by 6 mm: `length = hypotenuse * (1 - 6 / dh_d) - tube_od / 2 * dh_a / dh_d`, 170.29 mm, a
formula over cited values with the 6 mm (the 5 mm gap plus 1 mm) written in the open. Found by
running the pick-and-place environment; `twin-check` could not see it because its own scene has no
table. The course builds this twin in its own environment, so the geometry itself had to change.

## Pick-and-place environment: what the scripted controller showed

> **Superseded numbers.** Every success rate, count and timing in this section and in the next two (the 11/16, 14/16, the
> 69.5/84.4/84.4% grasp heights, the 80.5% and its failure table, the 3.9 s and 4.7 s) came from a scripted controller whose IK
> accepted half-turn solutions (see "Correction" below): its waypoints may have had the tool tilted, and its start pose did. Do
> not quote them. The qualitative findings (penetration scales with jaw force, jumpy targets hurt, penetration spikes at impact)
> are expected to hold but have not been re-measured. A re-run with the fixed IK is pending and low priority.

`pickplace/` runs 1024 worlds at 20.5 ms per control step, and the twin's forward kinematics match
the DH frames to 0.00 mm. A scripted IK controller (`pickplace/scripted.py`), through the same
environment and predicates a learned skill would use, gave these results on 16 randomized episodes
(the course's practice seed):

| Jaw force | Pick: cube lifted | Jaw deeper than 2 mm during the lift | Pick then place: cube in the box, gripper empty |
|---|---|---|---|
| 126.6 N (the kDB value) | 16/16 | 11/16 worlds, worst 8.2 mm | **11/16** (one cube squeezed out 1 m away) |
| 63 N | 16/16 | 3/16 | |
| 31.6 N | 16/16 | 0/16 | **16/16** |

The jaw penetration scales with the jaw force because the course's contacts are stiff. The kDB's
`jaw_force` is the DS3225's stall torque over twice the pinion's pitch radius, and the driver's
only current limit (`max_current_threshold_ = 2.0 A`, optional and off by default) is 95% of the
datasheet's 2.1 A stall current, so no source in the allowed documents gives a lower value. The
kDB value is kept. If the course's `holding` predicate uses the same 2 mm penetration bound as the
pipeline guide, a policy cannot avoid the lapses, because the jaw command is only open or closed.
*Question for staff: is a stall-torque grip force expected, and what penetration does the course's
`holding` allow?*

### Audit of the environment against the pipeline guide

Every row of the guide's settings table is as the guide has it: solver step 1e-3 s, 20 solver steps
per 50 Hz control step, SolverMuJoCo on the GPU with an elliptic cone and impratio 10, friction 0.8
on every shape, a 5 mm contact gap, contact time constant 2e-3 s with damping ratio 1 (shape
ke 250000, kd 1000), twin-twin collisions filtered, nconmax 128 and njmax 256, arm drives
ke = effort / 0.05 rad and jaw drives ke = effort / 1 mm with kd = effort / velocity limit, and the
jaw target ramping one stroke per 0.1 s at every solver step inside the CUDA graph. `twin-check`'s
grasp (0.03 mm penetration) uses contacts 16 times stiffer (0.5 ms, dt 0.25 ms), which the guide's
settings do not use; the environment's static hold settles to 0.5 to 0.8 mm, against the guide's
1.34 mm at dt 1e-3. Closing with gravity off for the first 0.2 s made no difference.

Two things did matter. The scripted controller's arm motion was piecewise-constant speed with
abrupt changes, which is the "jumpy targets" the guide warns about; with minimum-jerk
trajectories between waypoints, pick then place at the kDB's 126.6 N succeeds in **14/16**
episodes (11/16 before). And the penetration spikes are the impact as the jaws arrive (median
peak 3.2 mm, a few steps), not the hold: while the cube is clamped its typical penetration is
0.5 mm. The remaining failures are the cube sliding toward the jaw tips and dropping during the
carry (world 6 above); with the force at 126 N a cube that sits slightly off-flat is squeezed out.
The force question therefore stays open for course staff, as above.

### Grasp height and what the scripted failures are (256 episodes, practice seed, 126.6 N)

`build.py`'s grasp frame is at the middle of the jaw's length (26.4 mm of base plus half of the
31.35 mm jaw), the same offset `kin.py` uses. The scripted pick had held the cube in the jaw's lower half
(its centre 7 mm toward the tips). Grasp-frame height above the table against pick-then-place success on
256 episodes: 20 mm 69.5%, 17.5 mm 84.4%, 16.5 mm 84.4%; 17.5 mm is kept (the jaw tip is then 1.5 mm
above the table at the end of closing, and never touched it in any world). The same setting rerun for the
failure classification gave 80.5%, so the run-to-run spread is a few points.

| Outcome | Worlds |
|---|---|
| Success | 206 (80.5%) |
| Cube slid toward the jaw tips, then dropped in the carry | 31 (12.1%) |
| Missed grasp (the cube still on the table after closing and lifting began) | 18 (7.0%) |
| No IK plan | 1 (0.4%) |
| Cube knocked during the descent, dropped near the box, or any other type | 0 |

For the staff question on the grip force: 31 of 50 failures are the cube being squeezed out along the
jaws. Timing: the scripted pick takes a median of 3.9 s (maximum 7.2 s) and the scripted place a median of
4.7 s (maximum 5.6 s) against the grader's 5 s per action, and these success counts do not enforce that
limit. A learned skill has to be faster than the script, and the reward needs time pressure.

## Pick skill, seed 0

> **Superseded.** Trained from the wrong start pose (tool 48 degrees off vertical). The validation scores, the 57.8% practice
> estimate and the later 76.4% are not the pick skill's score; the current one is in "Results" and the correction below.

PPO with the guide's configuration (4096 worlds, 24 steps per iteration, 400 iterations, 55 minutes including one
stall of 12 minutes when the laptop paused). `pickplace/train.py` evaluated each checkpoint on 512 episodes from the
validation seed 12345, which training never used, and the evaluation generator was reseeded each time. Validation
success by iteration: 25: 0%, 50: 0%, 75: 0%, 100: 4%, 125: 10%, 150: 8%, 175: 11%, 200: 24%, 225: 43%, 250: 43%,
275: 45%, 300: 51%, 325: 52%, 350: 59%, 375: 56%, 400: 66%. The best checkpoint by that score is iteration 400
(65.6%); evaluated once on the practice seed 30000 (512 episodes) it gives **57.8%**, with a mean of 2.8 s to success
against the grader's 5 s per action. That estimate is the number to quote; the validation score was used to choose,
so it is the optimistic one. Unlike the guide's reference runs, this one had not started to degrade by iteration 400
(it was still improving), so training longer, or a second seed, is the next thing to try. `skills/pick.pt` is that
checkpoint, and `check_skill` accepts it. No start ran out of overlap redraws (the test is in `overlap.py`).

### Correction: the pick start pose, and the retrained skill

The run above started every episode from [0, 17, 50.6, 0, -25.6, 0] deg, which `home_pose()` returned as "the grasp frame
pointing down at (0.30, 0, 0.20)". It was not: the tool was 48 degrees off vertical. The IK's rotation error was the
sine of the rotation angle, which is zero at a half turn, so a pose exactly 180 degrees from the target counted as
converged. `kin.py` now uses the axis-angle error, `ik` reports success only within 1 mm and 0.5 degrees of true
rotation, and `home_pose()` asserts under 1 degree of tilt (`tests/test_kin.py`). FK itself was right: it matches the
Newton bodies to 0.000 mm and 0.06 degrees over 50 random joint vectors. The corrected start is
[0, 18.86, 33.09, 0, 38.05, 0] deg (yaw pi: yaw 0 would need J6 near -180 degrees, outside its limit, and the jaws are
symmetric under a half turn).

The seed-0 skill (575 of 600 iterations, 76.4% on the practice seed from the old start) scored 67.6% on the validation
seed from the corrected start, so it was retrained: warm-started from that checkpoint, 225 more iterations in
`runs/pick-fixhome`, validation every 25 iterations on seed 12345: 600: 67.8%, 625: 71.5%, 650: 75.0%, 675: 72.3%,
700: 79.7%, 725: 75.8%, 750: 76.4%, 775: 74.6%, 800: 75.2%. The best by that score is iteration 700 (79.7%); evaluated
once on the practice seed 30000 (512 episodes) it gives **76.2%** with 2.8 s to success. `skills/pick.pt` is that
checkpoint and `check_skill` accepts it. The 57.8% and 76.4% figures above are from the wrong start and should not be
quoted. The scripted pick-and-place rates earlier in this file were also solved with the old IK.

## cad/ar4.FCStd

`starter/twinagent/assemble.py` builds it in the container: each link is a rigid copy of its
document's body, labeled with its link page's stem and placed at its DH frame at q = 0, and the
gripper is its base and two jaws as boxes of the kDB's sizes at link 6's frame (the boxes
`twin/build.py` builds). It has no assembly joints. `twin-sync` checks only the poses at q = 0, so
rigid copies are enough for that, but the assembly does not articulate. The gripper's own FreeCAD
documents are in `cad/gripper/` (one per part, made by the CAD agent's `cad-gripper` mode and checked
against the kDB by `scripts/precheck.sh`; see `cad/gripper/README.md`).

## twin/build.py

`twin-check twin/build.py` passes with no findings, the grasp test included (10 bodies, 10 joints,
81 kDB reads, full DH chain, jaw penetration 0.06 mm, slip 0). Links are the `cad/*.stl` meshes;
joint n turns about the z axis of frame n-1, placed from the kDB's DH rows. Typed in `build.py`,
and so not traced to a source: the closed gap between the jaw faces (2 mm, a placeholder so the
closed jaws do not touch), and the way the measured part sizes become the gripper's boxes (the base
box is the base part's bounding box, each jaw is a box as long as the part and as wide, and half its
x length thick). The gripper sits at link 6's frame origin with z along link 6's axis, which is
where its flange face is; that placement is an assumption.
