# Source decisions in this twin

- **d6 = 41 mm** (`kdb/documents/ar4-dh.xlsm`, Sheet1 `D18`). The manual's dimension drawing
  (`AR4-MK4-Robot-Manul-1.1.pdf`, p359) shows 36.25 for the last offset, and 36.25 appears nowhere
  in the workbook. The workbook value is used because it is an allowed source that `okf-ground`
  can check, while p359 is an image with no text layer. d6 moves the flange along joint 6's own
  axis, so no axis check can detect it.
- **dh_theta_offset is derived, not read.** The workbook's Theta column (B13:B18) is a formula,
  q + offset, evaluated at an example pose whose joint angles are in C4:C9 (J5 sits at 90° there).
  Each joint page therefore carries the two cited cells, `dh_theta` and `example_q`, and
  `twin dh-offsets` writes `dh_theta_offset = dh_theta - example_q` as a formula over them.
- **Joint limits are parsed in code.** The range strings in A4:A9, such as `J2 * ( -42  /  90 )`,
  have irregular spacing that a model cannot reliably copy as a citation, so `twin limits` parses
  them and cites each whole cell.
- **Link material is aluminum 6061-T6, a deliberate choice.** The manual (p6) says only that the
  main structural components are aluminum and names no alloy. 6061-T6 is the usual alloy for
  machined parts like these. Its density, 2.7 g/cm³, comes from the Aerospace Metals datasheet
  "Aluminum 6061-T6; 6061-T651" (`kdb/documents/aluminum-6061-t6.pdf`, p1). It is the generic
  alloy figure, not specific to one product form, and common structural alloys differ by only a
  few percent. The quote is the value cell alone ("2.7 g/cc") because the PDF's property table
  puts the row label and the value in separate cells.
- **Motor datasheets are cited as straightened copies.** The Stepperonline gear-motor sheets are
  landscape pages stored with `/Rotate 270`, and `okf-ground` cannot match a highlight on a rotated
  page. `twin ingest` therefore writes `<name>-upright.pdf` beside the original (rotation applied to
  the page content) and cites that copy. The originals stay in `kdb/documents/`. Open question for
  course staff: may the kDB cite a straightened copy.
- **J5 motor part number differs.** Manual p48 prints `17LS19-1684E-200G-AR4`; Stepperonline's AR4
  package page lists `17E19S1684MB4-200RS-AR4` for J5 (holding torque 0.44 N m). Annin may have
  changed the part between revisions. That datasheet is not ingested. J5 is a lead-screw drive, so
  its `effort_limit` has to come from its own calculation, not from motor torque times a reduction.
- **J2 and J3 datasheets are cited as OCR'd copies.** The Stepperonline PDFs have their text
  converted to outlines, so `okf-ground` had nothing to quote. `kdb/documents/j2-...ocr.pdf` and
  `j3-...ocr.pdf` are those sheets with the page rotation applied and an invisible OCR text layer
  added over the unchanged drawing; the originals sit beside them. The OCR'd figures were checked
  against the rendered drawing (J2: holding torque 1.02, efficiency 94.00%, max permissible 25.00;
  J3: 0.39, 94.00%, 10.00). Open question for course staff: may the kDB cite an OCR'd copy of a
  datasheet. If not, delete the J2 and J3 motor and gearbox quantities and their effort limits.
- **J6 max permissible torque is 8.50 N m** (row "MAX PERMISSIBLE TORQUE", not the 17.00
  "MOMENT PERMISSIBLE TORQUE" row below it). Checked against the rendered page.
- **effort_limit for J1, J4 and J6** is `holding_torque * total_reduction * efficiency` (the motor
  binds in all three; the gearbox rating is higher). Holding torque is a standstill figure, so this
  overstates what a stepper gives at speed. If the arm cannot lift in simulation, question this first.
- **Dimensions on manual p359** are an image with no text layer, so they cannot be cited. The DH
  lengths agree with them. Open question for course staff.
- The other DH lengths in the workbook (d1 = 169.77, a1 = 64.2, a2 = 305, d4 = 222.63, in mm)
  agree with the p359 drawing.
