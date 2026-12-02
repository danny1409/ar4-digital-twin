"""The judge: decides each episode from the executor's log alone (pickplace/executor.py), never from a skill's or the
executor's own success signal.

An episode succeeds when the cube is inside the box and the gripper is empty, both recomputed from the logged state with
the predicate functions (pickplace/predicates.py), for HOLD_S (25 control steps in a row) while an action of the plan is
running, and before any of these, each of which fails it:
  - an action runs longer than 5 s (ACTION_TIMEOUT_S),
  - the cube is more than 1 m from the base,
  - the world is non-finite.
An episode whose plan was refused (an action's precondition false), or that never reaches the goal, fails.

    python -m pickplace.judge runs/chain_log.pt        # a log saved by Log.save
"""

from __future__ import annotations

import argparse
import json

import torch

from . import predicates as P

FAILURES = ("action_timeout", "out_of_range", "non_finite", "refused_or_unfinished")


def decide(goal: torch.Tensor, action: torch.Tensor, far: torch.Tensor, finite: torch.Tensor, hold_steps: int,
           action_steps: int) -> dict[str, torch.Tensor]:
    """Per-world verdicts from per-step (T, n) tensors: the goal condition, the running action (-1: none), the cube beyond
    the range, and finiteness. Returns success, the step it was decided, and the failure reason per world."""
    T, n = goal.shape
    dev = goal.device
    running = action >= 0
    # steps the current action has run, counted from the log: resets when the action changes
    count = torch.zeros(n, dtype=torch.long, device=dev)
    streak = torch.zeros(n, dtype=torch.long, device=dev)
    prev = torch.full((n,), -1, dtype=torch.long, device=dev)
    decided = torch.zeros(n, dtype=torch.bool, device=dev)
    success = torch.zeros(n, dtype=torch.bool, device=dev)
    when = torch.full((n,), -1, dtype=torch.long, device=dev)
    reason = torch.full((n,), -1, dtype=torch.long, device=dev)     # index into FAILURES
    ran_out = torch.zeros(n, dtype=torch.bool, device=dev)          # an action used its whole 5 s
    for t in range(T):
        a = action[t]
        count = torch.where(a == prev, count + 1, torch.ones_like(count))
        prev = a
        ran_out |= running[t] & (count >= action_steps)
        live = ~decided
        bad_finite = live & running[t] & ~finite[t]
        bad_far = live & running[t] & finite[t] & far[t]
        bad_time = live & running[t] & (count > action_steps)
        for mask, code in ((bad_finite, 2), (bad_far, 1), (bad_time, 0)):
            hit = mask & ~decided
            reason[hit], when[hit], decided[hit] = code, t, True
        ok = running[t] & finite[t] & goal[t]
        streak = torch.where(ok & ~decided, streak + 1, torch.zeros_like(streak))
        won = ~decided & (streak >= hold_steps)
        success[won], when[won], decided[won] = True, t, True
    left = ~decided
    reason[left & ran_out] = 0                                       # an action ran out its time without the goal
    reason[left & ~ran_out] = 3
    return {"success": success, "step": when, "reason": reason}


def judge(log: dict, episodes: int | None = None) -> dict:
    """Verdicts for the first `episodes` worlds of a log (a Log's stacked() state plus its constants, or a saved log)."""
    s = log["state"]
    half = torch.tensor(log["half"], device=s["cube_pos"].device)
    T, n = s["action"].shape
    episodes = n if episodes is None else episodes
    flat = lambda k: s[k].reshape(T * n, *s[k].shape[2:])
    inside = P.inside(flat("cube_pos"), flat("cube_quat"), flat("cube_vel"), flat("box_pos")).reshape(T, n)
    empty = P.gripper_empty(flat("cube_pos"), flat("cube_quat"), flat("jaw1_pos"), flat("jaw1_quat"), flat("jaw2_pos"),
                            flat("jaw2_quat"), half).reshape(T, n)
    far = s["cube_pos"].norm(dim=-1) > log["max_range"]
    out = decide(inside & empty, s["action"], far, s["finite"].bool(), log["hold_steps"], log["action_steps"])
    sel = slice(0, episodes)
    reasons = {name: int(((out["reason"][sel] == i) & ~out["success"][sel]).sum()) for i, name in enumerate(FAILURES)}
    return {"episodes": episodes, "success_rate": float(out["success"][sel].float().mean()), "failures": reasons, "per_world": out}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("log")
    p.add_argument("--episodes", type=int)
    args = p.parse_args(argv)
    result = judge(torch.load(args.log), args.episodes)
    print(json.dumps({k: v for k, v in result.items() if k != "per_world"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
