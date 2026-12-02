# Media

Recorded with `pickplace/watch.py` from the installed skills (`skills/pick.pt`, iteration 700, and
`skills/place.pt`, iteration 575), chained with the executor's handover rules as in
`pickplace/chain.py`, on worlds drawn from seed 54321, rendered headless with Newton's ViewerGL.
Each tile is one world, labeled with its phase (pick, or place after the handover), its outcome and
the time in the current skill. The arm starts from the pick home pose with the tool straight down.

| File | What it shows | In git |
|---|---|---|
| `chain-successes.gif` | four chained successes, **selected** from 128 worlds (not a random sample) | yes |
| `chain.mp4`, `chain.gif` | the first four worlds of the seed, whatever their outcome | no |
| `chain-successes.mp4` | as the GIF, at 50 frames per second | no |
| `pick-failures.mp4`, `.gif` | four worlds where pick dropped the cube after lifting it or ejected it beyond 1 m | no |

The overall rates are in NOTES.md (about 72-74% chained). GPU contacts are not deterministic, so the
same world can end differently from one run to the next: the first four worlds came out 1 of 4 in
one recording and 3 of 4 in the next. `watch.py` records a run first and renders the recording, so a
video always shows what happened in that run.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --video media/chain.mp4 --gif media/chain.gif
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --successes --video media/chain-successes.mp4 --gif media/chain-successes.gif
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --failures --video media/pick-failures.mp4 --gif media/pick-failures.gif
