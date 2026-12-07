"""Chain a pick skill and a place skill (the executor runs the PDDL plan, the judge decides each episode) on one seed.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python scripts/chain_pair.py seed=54321 episodes=2048 skills/pick.pt+skills/place.pt
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python scripts/chain_pair.py seed=77777 episodes=512 \
        runs/pick-motors/skills/pick_1275.pt+runs/place-seed1/skills/place_575.pt        # several pairs may follow

Each pair prints one line, `PAIR {...}`: the judge's chained rate, pick's handover rate, place's rate given a handover and the
failures by kind. This is `pickplace.train.chain_scorer`, the same score the place run selects its checkpoints by, run on any
seed and any pair of skills (pickplace/rescore.py does it for a run's top checkpoints). It is how the before-and-after table and the
fresh-seed numbers in docs/results/ were made. Do not use seed=30000 (the practice seed) more than once on a final pair: it is the
course's estimate of the grade and is meant to be looked at once.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pickplace.env import PickEnv  # noqa: E402
from pickplace.train import chain_scorer, skill_policy  # noqa: E402

opts = dict(a.split("=") for a in sys.argv[1:] if "=" in a and "+" not in a)           # seed=N episodes=N
EPISODES = int(opts.get("episodes", 2048))
SEED = int(opts.get("seed", 54321))
pairs = [a.split("+") for a in sys.argv[1:] if "+" in a]                                # pick.pt+place.pt
if not pairs:
    raise SystemExit(__doc__)
for pick, place in pairs:
    env = PickEnv(EPISODES, seed=SEED)
    r = chain_scorer(Path(pick))(skill_policy(Path(place)), env, EPISODES, SEED)
    print("PAIR", json.dumps({"pick_skill": pick, "place_skill": place, "seed": SEED, "episodes": EPISODES,
                              **{k: r[k] for k in ("chained", "pick", "place_given_handover", "failures")}}), flush=True)
    del env
