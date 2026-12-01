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
- The other DH lengths in the workbook (d1 = 169.77, a1 = 64.2, a2 = 305, d4 = 222.63, in mm)
  agree with the p359 drawing.
