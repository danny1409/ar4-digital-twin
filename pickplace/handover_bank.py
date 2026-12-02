"""Record the states pick actually hands over, as a bank for place's resets.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.handover_bank --skill skills/pick.pt --seed 777 --rounds 4

Runs the pick skill on training-seed episodes (never the validation or the practice seed) and keeps the full joint state
(arm, jaws, cube pose, box pose) at each successful handover, the moment pick has held the cube for HOLD_S. The guide's
largest unsolved problem was a place skill that had never seen what pick hands over; this puts those states in its resets.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from twin_tools.task import PRACTICE_SEED

from .env import EPISODE_STEPS, PickEnv
from .train import DEFAULT_VAL_SEED, skill_policy


@torch.no_grad()
def collect(skill: Path, seed: int, envs: int, rounds: int) -> torch.Tensor:
    assert seed not in (PRACTICE_SEED, DEFAULT_VAL_SEED), "the bank is drawn from a training seed"
    env = PickEnv(envs, seed=seed)
    env.handovers = []
    policy = skill_policy(skill)
    obs = env.get_observations()
    episodes = 0
    for _ in range(rounds * EPISODE_STEPS):
        obs, _, done, _ = env.step(policy(obs))
        episodes += int(done.sum())
    bank = torch.cat(env.handovers) if env.handovers else torch.zeros(0, 22)
    print(f"{len(bank)} handovers from {episodes} finished pick episodes ({100 * len(bank) / max(episodes, 1):.0f}%)", flush=True)
    return bank


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--skill", type=Path, default=Path("skills/pick.pt"))
    p.add_argument("--seed", type=int, default=777)
    p.add_argument("--envs", type=int, default=4096)
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--out", type=Path, default=Path("runs/handover_bank.pt"))
    args = p.parse_args(argv)
    bank = collect(args.skill, args.seed, args.envs, args.rounds)
    torch.save({"joint_q": bank, "skill": str(args.skill), "seed": args.seed}, args.out)
    z = bank[:, 10]
    print(f"cube height at handover (m): median {float(z.median()):.3f}, 5th {float(z.quantile(0.05)):.3f}, 95th {float(z.quantile(0.95)):.3f}")
    print(f"jaw coordinates (mm): median {[round(float(v) * 1000, 1) for v in bank[:, 6:8].median(0).values]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
