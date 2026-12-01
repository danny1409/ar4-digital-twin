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
- The other DH lengths in the workbook (d1 = 169.77, a1 = 64.2, a2 = 305, d4 = 222.63, in mm)
  agree with the p359 drawing.
