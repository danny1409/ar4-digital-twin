# Source decisions in this twin

Every exception to "cite the manual, a datasheet or Annin's spreadsheet directly" is listed here:
what was done, why, and where the original is. Wherever a derived copy of a document is cited, the
original file sits beside it in `kdb/documents/`. Open questions for course staff are marked.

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
- **`jaw_stroke` is a stand-in: 2 x 14 mm = 28 mm.** The 14 mm is the driver's per-jaw travel
  (`ar_gripper_macro.xacro` line 80, `ycheng517/ar4_ros_driver` at `4b88db1`; `jaw_opening` in
  `skill.py` is the sum of both jaws). The README allows that travel only for force and speed, not
  to size the gripper, so this bends that rule. Why: (A) no rail, slot or end stop can be measured
  from isolated parts; (B) the pinion gives 9.487 mm x 35 deg = 5.8 mm per jaw (11.6 mm in all),
  which is not 14 mm and would not even admit the 25 mm cube, so the 35 degrees cannot turn the pinion
  directly; (C) 28 mm admits the cube with 3 mm to spare. *Question for staff: how is a stroke to be
  measured from STEP parts that carry no assembly pose?*
- **Jaw force and speed** come from the DS3225 datasheet (the manual's p281 names the servo; p283
  gives a 5 V supply, so the 5 V column is used): 24.5 kg-cm stall torque and 0.16 s per 60 degrees.
  With the pinion pitch radius as the lever (as chosen): `jaw_force = torque / r = 253 N` and
  `jaw_speed = (60 deg / 0.16 s) * r = 62.1 mm/s`, both written as formulas. Assumptions: the servo
  turns the pinion 1:1 (the 5.8 mm against 14 mm above says the real linkage may differ), and the
  force is the whole `T / r`. A pinion between two racks gives each rack `T / (2 r)`, so `jaw_force`
  may be up to twice the real per-jaw force. It is a stall figure.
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
- **Mass against the manual's 12.25 kg** (p360, robot weight with aluminum). Not measured yet.
  `twin-check` reports the twin's total mass once `twin/build.py` exists. With tube-profile
  placeholder links it is not expected to match, and any gap will be recorded here.
