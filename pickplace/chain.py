"""The chained evaluation: the PDDL plan (pick, then place) run by the executor and decided by the judge.

pickplace/executor.py runs the plan from pddl/ in every world, checks each action's precondition with the predicate
functions before starting its skill, hands over as a skill's start requires (arm targets at the current joints, last action
zero), gives each action 5 s, and logs the state at every step. pickplace/judge.py decides each episode from that log alone:
the cube inside the box and the gripper empty for HOLD_S, with the 5 s, 1 m and non-finite rules. Nothing here reads a
reward or a skill's own success signal.
"""

from __future__ import annotations

from pathlib import Path

import torch

from .env import DT, PickEnv
from .executor import Executor
from .judge import judge


@torch.no_grad()
def evaluate_chain(pick_policy, place_policy, env: PickEnv, episodes: int, seed: int, on_step=None,
                   log_path: Path | None = None) -> dict:
    """Chained success of `episodes` fresh pick-then-place episodes drawn from `seed` (one per world; `episodes` <= env.num_envs).
    Returns the judge's chained rate, the share of episodes that reached place (the handover), place's rate given a handover,
    the mean seconds in each skill, and the failures by kind. `on_step` is passed to the executor (watch.py records with it);
    `log_path` saves the executor's log for `python -m pickplace.judge`."""
    assert episodes <= env.num_envs
    log = Executor(env, {"pick": pick_policy, "place": place_policy}).run(episodes, seed, on_step=on_step)
    if log_path is not None:
        log.save(log_path)
    state = log.stacked()
    verdict = judge({"state": state, "half": log.half, "max_range": log.max_range, "hold_steps": log.hold_steps,
                     "action_steps": log.action_steps}, episodes)
    sel = slice(0, episodes)
    action = state["action"][:, sel]
    w = verdict["per_world"]
    won = w["success"][sel]
    handed = (action == 1).any(0)
    pick_steps = (action == 0).sum(0).float()
    place_steps = (action == 1).sum(0).float()
    failed = ~won
    timeout = failed & (w["reason"][sel] == 0)
    refused = sum(int((ids < episodes).sum()) for _, what, ids in log.events if what.startswith("refused"))
    return {"chained": float(won.float().mean()), "pick": float(handed.float().mean()),
            "place_given_handover": float(won.float().sum() / handed.float().sum().clamp(min=1)),
            "episodes": episodes, "seed": seed,
            "seconds_pick": float(pick_steps[handed].mean() * DT) if handed.any() else None,
            "seconds_place": float(place_steps[won].mean() * DT) if won.any() else None,
            "failures": {"pick_timeout": int((timeout & ~handed).sum()), "place_timeout": int((timeout & handed).sum()),
                         "out_of_range": int((failed & (w["reason"][sel] == 1)).sum()),
                         "non_finite": int((failed & (w["reason"][sel] == 2)).sum()),
                         "refused_or_unfinished": int((failed & (w["reason"][sel] == 3)).sum()),
                         "precondition_refusals": refused}}
