# Media

Recorded with `pickplace/watch.py` on **branch `main`'s twin with the six motor bodies** (arm and base 4.226 kg, gripper
0.118 kg; `twin/build.py`) and the **installed skills**: `skills/pick.pt` (iteration 1275 of `runs/pick-motors`) and
`skills/place.pt` (iteration 700 of `runs/place-motors`), chained with the executor's handover rules as in
`pickplace/chain.py`, on worlds drawn from **seed 77777** (a seed nothing was selected or trained on), rendered headless
with Newton's ViewerGL at **1920 x 1080**, 50 frames per second. Each tile is one world, labeled with its phase (pick, or
place after the handover), its outcome and the time in the current skill. The arm starts from the pick home pose with the
tool straight down.

Colours are display-only and set on the played-back model in `watch.py`, not in the twin: the base and links aluminium
grey, the motor blocks matte black, the gripper PETG blue (an assumed colour: the kDB states PETG's density, not a colour),
the cube orange and the box tan. The camera is a 3/4 view from the front right at about the arm's height. The motor boxes
are the twin's own mass-only shapes (no collision), drawn at their cited sizes; they are centred on each joint's axis
(see the README's Shortcuts), so they show where the mass is assumed to be, not where the real motors sit.

| File | What it shows | Size |
|---|---|---|
| `chain-successes.gif`, `.mp4` | four chained successes, **selected** from 128 worlds (not a random sample); the MP4 is the 1920 x 1080 recording at 50 frames per second | 3.9 MB, 1.8 MB |
| `chain.gif`, `.mp4` | the first four worlds of the seed, whatever their outcome (1 of 4 succeeded in this recording) | 2.8 MB, 1.5 MB |
| `pick-failures.gif`, `.mp4` | four worlds where pick dropped the cube after lifting it or ejected it beyond 1 m, **selected** from 128 worlds | 3.3 MB, 1.5 MB |

All six files are committed (about 15 MB in all); the GIFs play in the README on GitHub, the MP4s are the full-resolution recordings. Other
videos you render with the commands below stay out of git (`.gitignore` allows only these files).

The overall rates are in NOTES.md and the README's Results (about 69-70% chained for this pair on 2048 episodes; the
128-world scans behind the selected videos came out at 59% and 71%). GPU contacts are not deterministic, so the same world
can end differently from one run to the next: the first four worlds of this seed came out 1 of 4 in the recording and 0 of
4 and 3 of 4 in two test renders. `watch.py` records a run first and renders the recording, so a video always shows what
happened in that run.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --seed 77777 --video media/chain.mp4 --gif media/chain.gif
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --seed 77777 --successes --video media/chain-successes.mp4 --gif media/chain-successes.gif
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --seed 77777 --failures --video media/pick-failures.mp4 --gif media/pick-failures.gif

`--still N --still-out file.png` saves the frame at control step N instead of a video (to set `--camera` and `--look-at`).
