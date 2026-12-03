# twin improve

Each round: the findings, the agent's fix for each, and whether it is gone afterwards.

## Round 1 (2026-12-02T20:09:19)

Result: 6 of 7 findings resolved, 1 remain.

- **F1** `sanity` `motor.no-body` at `motors/j1.md`: the J1 motor is not in the twin: motors/j1.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j1-17HS15-1684D-EG10-AR4-product-page.pdf
  - fix (applied): Reingested j1-17HS15-1684D-EG10-AR4-product-page.pdf (all 4 pages), cited manual p73 with cite_motor_mount (base), then ran derive motor-bodies. motors/j1.md now has frame_size 42 mm, weight 602 g, body_length 99.5 mm, motor_length 39 mm, gearbox_length 56 mm, envelope_length 99.5 mm and body_mass 0.602 kg, with mount /links/base.md.. Reason: The motor page lacked the dimensions, mass and mount, so its product page was the sanctioned source; the manual step "Install motor assembly onto base..." fixes the housing to the base, and derive sizes the body frame x frame x body length and takes the stated net weight as mass.
  - afterwards: gone
- **F2** `sanity` `motor.no-body` at `motors/j2.md`: the J2 motor is not in the twin: motors/j2.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j2-23HS22-2804D-YGS50-AR4-product-page.pdf
  - fix (applied): Reingested j2-23HS22-2804D-YGS50-AR4-product-page.pdf (all 4 pages), cited manual p117 with cite_motor_mount (link-1), then ran derive motor-bodies. motors/j2.md now has frame_size 57 mm, motor_length 55 mm, gearbox_length 73 mm, envelope_length 128 mm and body_mass 1.611 kg, with mount /links/link-1.md.. Reason: The product page supplies frame size and motor plus gearbox lengths; it states no weight, so derive uses the mean bulk density of the geared units times the 57 x 57 x 128 mm envelope. The manual says the J2 motor mount is flush to the J1 platform, i.e. link-1.
  - afterwards: gone
- **F3** `sanity` `motor.no-body` at `motors/j3.md`: the J3 motor is not in the twin: motors/j3.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j3-17HS15-1684D-EG50-AR4-product-page.pdf
  - fix (applied): Reingested j3-17HS15-1684D-EG50-AR4-product-page.pdf (all pages), cited manual p130 with cite_motor_mount (link-2), then ran derive motor-bodies. motors/j3.md now has frame_size 42 mm, weight 694 g, motor_length 39 mm, gearbox_length 67 mm, envelope_length 106 mm and body_mass 0.694 kg, with mount /links/link-2.md.. Reason: The product page gives frame, weight and motor/gearbox lengths; derive sizes the box as 42 x 42 x 106 mm and uses the 694 g net weight. The manual secures the J3 motor assembly to the J2 arm, i.e. link-2.
  - afterwards: gone
- **F4** `sanity` `motor.no-body` at `motors/j4.md`: the J4 motor is not in the twin: motors/j4.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j4-11HS20-0674D-EGS16-AR4-product-page.pdf
  - fix (applied): Reingested j4-11HS20-0674D-EGS16-AR4-product-page.pdf (all pages), cited manual p162 with cite_motor_mount (link-3), then ran derive motor-bodies. motors/j4.md now has frame_size 28 mm, body_length 99 mm, weight 338 g, motor_length 51 mm, gearbox_length 41.5 mm, envelope_length 99 mm and body_mass 0.338 kg, with mount /links/link-3.md.. Reason: The product page supplies the frame, body length and net weight; derive sizes the box as 28 x 28 x 99 mm and uses the 338 g weight. The J4 motor mount is installed on the J4 turret housing, which the manual secures to the J3 spindle (link-3).
  - afterwards: gone
- **F5** `sanity` `motor.no-body` at `motors/j5.md`: the J5 motor is not in the twin: motors/j5.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j5-17LS19-1684E-200G-AR4-product-page.pdf
  - fix (applied): Reingested j5-17LS19-1684E-200G-AR4-product-page.pdf (all 5 pages; only page 2 carries specs), cited manual p161 with cite_motor_mount (link-4), then ran derive motor-bodies. motors/j5.md now has frame_size 42 mm, weight 450 g, motor_length 48 mm, envelope_length 48 mm and body_mass 0.45 kg, with mount /links/link-4.md.. Reason: The product page states frame size, motor length and weight but no gearbox/body length, so derive sizes the body from the stated 48 mm envelope and uses the 450 g net weight. The manual secures the J5 motor mount to the J4 tube, i.e. link-4.
  - afterwards: gone
- **F6** `sanity` `motor.no-body` at `motors/j6.md`: the J6 motor is not in the twin: motors/j6.md lacks frame_size; body_length (or motor_length and gearbox_length); mount (the link its housing bolts to, cited from the manual); body_mass and envelope_length (derive motor-bodies). Its product page: j6-14HS11-1004D-EGS20-AR4-product-page.pdf
  - fix (applied): Reingested j6-14HS11-1004D-EGS20-AR4-product-page.pdf (all pages), cited manual p192 with cite_motor_mount (link-5), then ran derive motor-bodies. motors/j6.md now has frame_size 35 mm, body_length 77.5 mm, motor_length 28 mm, gearbox_length 49.5 mm, weight 0.38 kg, envelope_length 77.5 mm and body_mass 0.38 kg, with mount /links/link-5.md.. Reason: The product page gives the frame, body length and net weight; derive sizes the box as 35 x 35 x 77.5 mm and uses the 0.38 kg weight. The manual installs the J6 motor into the J6 housing, i.e. link-5.
  - afterwards: gone
- **F7** `sanity` `mass.gap` at `twin/build.py (all bodies)`: the twin weighs 0.269 kg; the manual states 12.25 kg (/documents/AR4-MK4-Robot-Manul-1.1.pdf p360: "Robot weight (aluminum) – 27lbs (12.25kg)")
  - fix (not_fixable): Derived motor-bodies after fixing F1-F6 and ran recheck; the twin rose from 0.269 kg to 4.344 kg, but recheck still reports a mass gap against the manual's 12.25 kg.. Reason: The remaining ~7.9 kg lies in link geometry that is only a placeholder tube plus bearings, fasteners, wiring/harness and 3D-printed covers, none of which has an allowed cited source in the kDB or its documents. Closing it would need a source giving actual link-plate/arm geometry or component masses (e.g. manufacturer or CAD mass properties for the link plates, bearing and fastener masses, and the printed-cover and wire-harness weights); it cannot be invented into the kDB.
  - afterwards: still there

## Round 2 (2026-12-02T20:18:55)

Result: stopped: only findings the agent judged not fixable remain.

- **F1** `sanity` `mass.gap` at `twin/build.py (all bodies)`: the twin weighs 4.344 kg; the manual states 12.25 kg (/documents/AR4-MK4-Robot-Manul-1.1.pdf p360: "Robot weight (aluminum) – 27lbs (12.25kg)")
  - afterwards: not run
