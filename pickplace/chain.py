"""The chained evaluation: pick, then place, one episode per world, the way the executor runs the two skills.

Each skill gets the grader's 5 s per action (250 control steps). Pick runs from the pick precondition until it has held the
cube for HOLD_S (the handover). At the handover the executor starts place: the arm's targets restart at the joints' current
positions, the previous action is zero, and the step counter restarts; the jaws, the cube and the box are as pick left them.
Place has 5 s to put the cube in the box and release it: the cube inside the box with the gripper empty, held for HOLD_S.
The judge is the predicates logged at each step; nothing here reads a reward.

An episode fails when either 5 s runs out, the cube leaves the 1 m range, or a world goes non-finite.
"""

from __future__ import annotations

import torch

from . import predicates as P
from .env import DT, EPISODE_STEPS, HOLD_STEPS, MAX_CUBE_RANGE, PickEnv


@torch.no_grad()
def evaluate_chain(pick_policy, place_policy, env: PickEnv, episodes: int, seed: int, on_step=None) -> dict:
    """Chained success of `episodes` fresh pick-then-place episodes drawn from `seed` (one per world; `episodes` <= env.num_envs).
    Returns the chained rate, the pick rate, place given a handover, and the mean seconds spent in each skill. `on_step`, if
    given, is called after every control step with the phase, outcome and failure reason per world and the step's state and
    predicates (pickplace/watch.py records the episodes with it)."""
    assert episodes <= env.num_envs
    n = env.num_envs
    env.reseed(seed)
    env._reset(torch.arange(n, device=env.device))
    obs = env.get_observations()
    phase = torch.zeros(n, dtype=torch.long, device=env.device)          # 0 pick, 1 place
    outcome = torch.zeros(n, dtype=torch.long, device=env.device)        # 0 running, 1 chained success, 2 failure
    reason = torch.zeros(n, dtype=torch.long, device=env.device)         # 1 pick timeout, 2 place timeout, 3 out of range, 4 non-finite
    steps_in_phase = torch.zeros(n, dtype=torch.long, device=env.device)
    pick_steps = torch.zeros(n, device=env.device)
    place_steps = torch.zeros(n, device=env.device)
    place_hold = torch.zeros(n, dtype=torch.long, device=env.device)
    handed = torch.zeros(n, dtype=torch.bool, device=env.device)
    sim = env.sim

    for _ in range(2 * EPISODE_STEPS + 4):
        a_pick, a_place = pick_policy(obs), place_policy(obs)
        action = torch.where((phase == 1)[:, None], a_place, a_pick)
        a, v, pred, finite, settling = env.advance(action)
        env.last_action = a
        steps_in_phase += 1
        running = outcome == 0

        # pick: held for HOLD_S is the handover
        env.hold_count = torch.where(pred["holding"], env.hold_count + 1, torch.zeros_like(env.hold_count))
        handover = running & (phase == 0) & (env.hold_count >= HOLD_STEPS)
        # place: the cube inside the box and the gripper empty, held for HOLD_S
        placed = pred["inside"] & pred["gripper_empty"]
        place_hold = torch.where(placed & (phase == 1), place_hold + 1, torch.zeros_like(place_hold))
        done_ok = running & (phase == 1) & (place_hold >= HOLD_STEPS)

        far = v["cube_pos"].norm(dim=-1) > MAX_CUBE_RANGE
        timed_out = running & (steps_in_phase >= EPISODE_STEPS)
        fail = running & (~finite | far | (timed_out & ~handover & ~done_ok))
        reason = torch.where(fail & ~finite, torch.full_like(reason, 4), reason)
        reason = torch.where(fail & finite & far, torch.full_like(reason, 3), reason)
        reason = torch.where(fail & finite & ~far & (phase == 0), torch.full_like(reason, 1), reason)
        reason = torch.where(fail & finite & ~far & (phase == 1), torch.full_like(reason, 2), reason)
        outcome[fail] = 2
        outcome[done_ok] = 1
        place_steps = torch.where(done_ok, steps_in_phase.float(), place_steps)

        if handover.any():                                               # the executor starts place
            ids = torch.nonzero(handover).flatten()
            pick_steps[ids] = steps_in_phase[ids].float()
            handed[ids] = True
            phase[ids] = 1
            steps_in_phase[ids] = 0
            env.hold_count[ids] = 0
            place_hold[ids] = 0
            sim.target[sim.arm_idx[ids]] = sim.joint_q[ids, :6]          # arm targets restart at the current joints
            env.last_action[ids] = 0.0                                   # and the previous action is zero
        if on_step is not None:
            on_step(phase=phase, outcome=outcome, reason=reason, pred=pred, v=v)
        obs = env.get_observations()
        if (outcome[:episodes] != 0).all():
            break

    sel = slice(0, episodes)
    won, got = outcome[sel] == 1, handed[sel]
    why = {name: int((reason[sel][outcome[sel] == 2] == k).sum()) for k, name in ((1, "pick_timeout"), (2, "place_timeout"), (3, "out_of_range"), (4, "non_finite"))}
    return {"chained": float(won.float().mean()), "pick": float(got.float().mean()),
            "place_given_handover": float(won.float().sum() / got.float().sum().clamp(min=1)),
            "episodes": episodes, "seed": seed,
            "seconds_pick": float(pick_steps[sel][got].mean() * DT) if got.any() else None,
            "seconds_place": float(place_steps[sel][won].mean() * DT) if won.any() else None,
            "failures": why}
