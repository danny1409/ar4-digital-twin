"""Why pick fails: each failed episode of the pick skill gets one reason, from the predicates logged at every step.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.pick_failures --skill skills/pick.pt --seed 54321 --episodes 2048

Reasons, in the order they are tested (an episode succeeds when `holding` lasts HOLD_S):
  non_finite           the simulation went non-finite
  out_of_range         the cube ended up more than 1 m from the base (thrown, or squeezed out)
  never_held_displaced `holding` never became true and the cube moved more than 2 cm before it would have: knocked away
  never_held_untouched `holding` never became true and the cube stayed put: the grasp never closed on it
  too_slow             `holding` was true when the 5 s ended but had not lasted HOLD_S
  dropped_in_lift      the cube was held and lifted (4 cm), then the hold was lost
  lost_before_lift     the cube was held, and the hold was lost before it was lifted: slipped or squeezed out in the jaws
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from . import predicates as P
from .env import EPISODE_STEPS, HOLD_STEPS, LIFT_HEIGHT, MAX_CUBE_RANGE, PickEnv
from .train import skill_policy
from twin_tools.task import TABLE_Z

PHYSICAL_DROP = 0.01      # m: the cube's lowest point within this of the table at the end counts as physically dropped
REASONS = ("non_finite", "out_of_range", "never_held_displaced", "never_held_untouched", "too_slow", "dropped_in_lift", "lost_before_lift")


@torch.no_grad()
def classify(policy, env: PickEnv, episodes: int, seed: int) -> dict:
    assert episodes <= env.num_envs
    n, dev = env.num_envs, env.device
    env.reseed(seed)
    env._reset(torch.arange(n, device=dev))
    obs = env.get_observations()
    start_xy = env.view.read()["cube_pos"][:, :2].clone()
    ever_held = torch.zeros(n, dtype=torch.bool, device=dev)
    ever_lifted = torch.zeros(n, dtype=torch.bool, device=dev)
    held_now = torch.zeros(n, dtype=torch.bool, device=dev)
    moved_before_hold = torch.zeros(n, device=dev)
    success = torch.zeros(n, dtype=torch.bool, device=dev)
    out_of_range = torch.zeros(n, dtype=torch.bool, device=dev)
    non_finite = torch.zeros(n, dtype=torch.bool, device=dev)
    alive = torch.ones(n, dtype=torch.bool, device=dev)
    end_height = torch.zeros(n, device=dev)                              # the cube's lowest point above the table at the last step
    lapsed_steps = torch.zeros(n, device=dev)                            # steps held-before, lifted off the table, and not `holding`
    violated = {k: torch.zeros(n, device=dev) for k in ("penetration", "gap", "off_face", "below_lift_height")}
    lapse_pen, lapse_mask = [], []                                       # per step: the larger jaw penetration, and which worlds lapsed
    for _ in range(EPISODE_STEPS):
        a, v, pred, finite, _ = env.advance(policy(obs))
        env.last_action = a
        env.hold_count = torch.where(pred["holding"], env.hold_count + 1, torch.zeros_like(env.hold_count))
        Rc = P.quat_to_matrix(v["cube_quat"])
        lowest = P.lowest_point(v["cube_pos"], Rc)
        # the conditions `holding` is made of, per jaw (gap < 0 is penetration)
        g1, over1 = P._jaw_terms(v["cube_pos"], Rc, v["jaw1_pos"], P.quat_to_matrix(v["jaw1_quat"]), env.view.half, -1.0)
        g2, over2 = P._jaw_terms(v["cube_pos"], Rc, v["jaw2_pos"], P.quat_to_matrix(v["jaw2_quat"]), env.view.half, +1.0)
        height = lowest - TABLE_Z
        end_height = torch.where(alive, height, end_height)
        lapsed = alive & ever_held & ~pred["holding"] & (height > PHYSICAL_DROP)
        lapsed_steps += lapsed.float()
        violated["penetration"] += (lapsed & ((g1 < -P.PENETRATION) | (g2 < -P.PENETRATION))).float()
        violated["gap"] += (lapsed & ((g1 > P.CONTACT_GAP) | (g2 > P.CONTACT_GAP))).float()
        violated["off_face"] += (lapsed & ~(over1 & over2)).float()
        violated["below_lift_height"] += (lapsed & (height < P.LIFTED)).float()
        lapse_pen.append(torch.clamp(-torch.minimum(g1, g2), min=0.0))
        lapse_mask.append(lapsed)
        disp = (v["cube_pos"][:, :2] - start_xy).norm(dim=-1)
        moved_before_hold = torch.where(alive & ~ever_held, torch.maximum(moved_before_hold, disp), moved_before_hold)
        ever_held |= alive & pred["holding"]
        ever_lifted |= alive & pred["holding"] & ((lowest - TABLE_Z) > LIFT_HEIGHT)
        held_now = torch.where(alive, pred["holding"], held_now)
        success |= alive & (env.hold_count >= HOLD_STEPS)
        out_of_range |= alive & (v["cube_pos"].norm(dim=-1) > MAX_CUBE_RANGE)
        non_finite |= alive & ~finite
        alive &= ~(success | out_of_range | non_finite)
        obs = env.get_observations()
        if not alive[:episodes].any():
            break
    sel = slice(0, episodes)
    reason = torch.full((n,), -1, dtype=torch.long, device=dev)       # -1 success
    failed = ~success
    code = {name: i for i, name in enumerate(REASONS)}
    reason[failed & ~ever_held & (moved_before_hold <= 0.02)] = code["never_held_untouched"]
    reason[failed & ~ever_held & (moved_before_hold > 0.02)] = code["never_held_displaced"]
    reason[failed & ever_held & held_now] = code["too_slow"]
    reason[failed & ever_held & ~held_now & ever_lifted] = code["dropped_in_lift"]
    reason[failed & ever_held & ~held_now & ~ever_lifted] = code["lost_before_lift"]
    reason[failed & out_of_range] = code["out_of_range"]
    reason[failed & non_finite] = code["non_finite"]
    counts = {name: int((reason[sel] == i).sum()) for name, i in code.items()}

    # dropped_in_lift and too_slow, split: physically on the table again, or still lifted with the `holding` predicate lapsing
    pen = torch.stack(lapse_pen)                                         # (steps, n)
    mask = torch.stack(lapse_mask)
    split = {}
    for name in ("dropped_in_lift", "too_slow", "lost_before_lift"):
        w = (reason == code[name]) & (torch.arange(n, device=dev) < episodes)
        dropped = w & (end_height <= PHYSICAL_DROP)
        lapsing = w & ~dropped
        entry = {"episodes": int(w.sum()), "physically_dropped": int(dropped.sum()), "still_lifted_predicate_lapsing": int(lapsing.sum())}
        if lapsing.any():
            names = list(violated)
            steps = torch.stack([violated[k][lapsing] for k in names], dim=-1)          # (worlds, 4)
            main = steps.argmax(-1)
            entry["most_often_failed_condition"] = {k: int((main == i).sum()) for i, k in enumerate(names)}
            total = lapsed_steps[lapsing].sum().clamp(min=1)
            entry["share_of_lapsed_steps_violating"] = {k: round(float(steps[:, i].sum() / total), 3) for i, k in enumerate(names)}
            vals = pen[:, lapsing][mask[:, lapsing]] * 1000
            if len(vals):
                entry["penetration_mm_when_lapsed"] = {"median": round(float(vals.median()), 2), "p90": round(float(vals.quantile(0.9)), 2),
                                                       "share_over_2mm": round(float((vals > 2.0).float().mean()), 3)}
        split[name] = entry
    return {"episodes": episodes, "seed": seed, "success": float(success[sel].float().mean()),
            "failures": counts, "failure_share_of_episodes": {k: round(c / episodes, 4) for k, c in counts.items()},
            "held_then_failed_split": split}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--skill", type=Path, default=Path("skills/pick.pt"))
    p.add_argument("--seed", type=int, default=54321)
    p.add_argument("--episodes", type=int, default=2048)
    args = p.parse_args(argv)
    env = PickEnv(args.episodes, seed=args.seed)
    print(json.dumps(classify(skill_policy(args.skill), env, args.episodes, args.seed), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
