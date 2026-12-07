# cad/motors/: the motors, drawn

One FreeCAD document per joint's motor (`j1.FCStd` ... `j6.FCStd`) with its STL, drawn by the project's CAD agent
(`twin cad-motor jN`, `starter/twinagent/motor_cad.py`) from `kdb/motors/jN.md`. The grader does not look here (its `twin-sync`
reads `cad/` only, and subfolders are not read); `scripts/precheck.sh` does: `twin-sync cad/motors`, the GUI-save check, and
`scripts/motor_cad_check.py`, which keeps these documents from drifting from the kDB values `twin/build.py` uses.

Each document has a spreadsheet labeled `kDB` with one row per quantity (`/motors/jN.md#frame_size`, `#envelope_length`,
`#motor_length`, `#gearbox_length`, `#shaft_diameter`, `#shaft_length`), and every dimension is an expression over those rows.
Parts: the motor body, the gearbox section where the page has a gearbox length, and the output shaft (a cylinder). **J5's long
rod is its lead screw** (`Lead Screw Diameter: Φ8mm`, `Lead Screw Length: 200mm`, the linear actuator that drives the joint), named
`Pad_lead_screw`; J5 also has the page's rear shaft (Φ5 × 13 mm). The origin is the axis frame of the joint the motor drives (z along
the axis); the twin's box is centred on it, the body is flush against its +z face and the shaft leaves that face (an assumption:
the pages give lengths, not positions). `cad/with-motors/ar4-with-motors.FCStd` places each document where `build.py` puts its box.
None of this is in the simulation. See the main README, "Motor CAD", and `docs/motor-cad/log.md`.
