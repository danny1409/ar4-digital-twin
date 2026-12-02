"""Choose among a place run's best checkpoints with less selection noise, and score a pick skill's chain.

    # re-evaluate the 3 best checkpoints (by the run's own validation screens) on a second validation seed, 2048 episodes each
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.rescore runs/place-seed1 --top 3 --seed 54321 --episodes 2048
    # score every checkpoint of a run against a different pick skill (no retraining)
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.rescore runs/place-seed1 --all --pick skills/pick.pt

Choosing the best of 24 screens on 512 episodes inflates the winner by about the noise (about 2 points). The second validation seed
is neither the screening seed (12345) nor the practice seed (30000), and nothing trains on it. The winner is copied to
<run>/skills/place_chosen.pt; installing it and the single practice-seed estimate are separate, explicit steps.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from twin_tools.task import PRACTICE_SEED

from .chain import evaluate_chain
from .env import PickEnv
from .train import DEFAULT_VAL_SEED, chain_scorer, skill_policy


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--all", action="store_true", help="score every exported checkpoint instead of the top ones")
    p.add_argument("--seed", type=int, default=54321)
    p.add_argument("--episodes", type=int, default=2048)
    p.add_argument("--pick", type=Path, default=Path("skills/pick.pt"))
    p.add_argument("--skill", default="place")
    p.add_argument("--vary", choices=["place", "pick"], default="place",
                   help="pick: the run holds pick checkpoints, each chained with the fixed place skill --place")
    p.add_argument("--place", type=Path, default=Path("skills/place.pt"))
    args = p.parse_args(argv)
    if args.vary == "pick":
        args.skill = "pick"
    assert args.seed not in (PRACTICE_SEED, DEFAULT_VAL_SEED), "use a seed that is neither the screening seed nor the practice seed"
    skills = args.run / "skills"
    history = json.loads((args.run / "eval.json").read_text())
    ranked = sorted(history, key=lambda r: -r["success"])
    names = [r["skill"] for r in (history if args.all else ranked[: args.top])]
    print("screened (validation seed %d, 512 episodes), best first:" % DEFAULT_VAL_SEED,
          [(r["iteration"], round(r["success"], 3)) for r in ranked[:8]], flush=True)
    env = PickEnv(args.episodes, seed=args.seed)
    results = []
    for name in names:
        if args.vary == "pick":                          # this checkpoint is the pick skill; place is fixed
            r = evaluate_chain(skill_policy(skills / name), skill_policy(args.place), env, args.episodes, args.seed)
        else:
            r = chain_scorer(args.pick)(skill_policy(skills / name), env, args.episodes, args.seed)
        results.append(r | {"skill": name})
        print("RESCORE", json.dumps({k: results[-1][k] for k in ("skill", "chained", "pick", "place_given_handover", "seconds_place", "failures")}),
              flush=True)
    best = max(results, key=lambda r: r["chained"])
    (args.run / f"rescore_{args.seed}.json").write_text(json.dumps({"pick": str(args.pick), "seed": args.seed, "results": results, "best": best["skill"]}, indent=1))
    print("BEST", best["skill"], round(best["chained"], 4), flush=True)
    if not args.all:
        (skills / f"{args.skill}_chosen.pt").write_bytes((skills / best["skill"]).read_bytes())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
