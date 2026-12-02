# Gripper documents

One FreeCAD document per part of the servo gripper, made by the project's CAD agent
(`twin cad-gripper base|jaw1|jaw2`, `starter/twinagent/gripper_cad.py`) from `kdb/grippers/gripper.md`:
`gripper-base`, `jaw1` and `jaw2`, each with its mesh. Each is a box with a spreadsheet labeled `kDB`
(one row per Gripper-page quantity) and every sketch dimension, pad length and offset bound to it.

The origin is the gripper frame at link 6's flange: z points out of the gripper and the jaws close
along x. The base stands on the origin; the jaws sit on the base, closed, jaw 1 on +x and jaw 2 on -x.

The documents carry the measured part sizes. The simulated gripper in `twin/build.py` is simpler:
each jaw is half the part's x length thick, both jaws use jaw 1's sizes, and the closed jaws are
2 mm apart (`CLOSED_GAP`), so the simulated boxes are not exact copies of these parts.

The grader does not check this directory; `scripts/precheck.sh` does (`twin-sync cad/gripper`
against the kDB, and the GUI save).
