"""PPO training of a skill with rsl_rl, on the guide's configuration, evaluated on fresh randomized episodes as it goes.

    scripts/run-gpu.sh (TWIN_IMAGE=ar4-train) python -m pickplace.train pick --envs 4096 --seed 0 --iterations 400

Every `--eval-every` iterations it saves a checkpoint, exports the policy as a TorchScript skill (observation normalizer
inside, as the course's interface requires) and measures the success rate on --eval-episodes episodes drawn from the practice
seed, which training never uses. Keep every checkpoint and export the best one: the guide found that pick peaks and then
degrades.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import torch

from rsl_rl.runners import OnPolicyRunner
from twin_tools.skill import check_skill
from twin_tools.task import PRACTICE_SEED

from .env import EPISODE_STEPS, PickEnv

# The guide's rsl_rl configuration: Isaac Lab's Franka lift settings with observation normalization inside the model.
CONFIG = {
    "num_steps_per_env": 24,
    "save_interval": 50,
    "obs_groups": {"actor": ["policy"], "critic": ["policy"]},
    "check_for_nan": True,
    "multi_gpu": None,
    "actor": {"class_name": "MLPModel", "hidden_dims": [256, 128, 64], "activation": "elu", "obs_normalization": True,
              "distribution_cfg": {"class_name": "GaussianDistribution", "init_std": 1.0}},
    "critic": {"class_name": "MLPModel", "hidden_dims": [256, 128, 64], "activation": "elu", "obs_normalization": True},
    "algorithm": {"class_name": "PPO", "value_loss_coef": 1.0, "use_clipped_value_loss": True, "clip_param": 0.2,
                  "entropy_coef": 0.006, "num_learning_epochs": 5, "num_mini_batches": 4, "learning_rate": 1e-4,
                  "schedule": "adaptive", "gamma": 0.98, "lam": 0.95, "desired_kl": 0.01, "max_grad_norm": 1.0},
}


@torch.no_grad()
def evaluate(policy, env: PickEnv, episodes: int) -> dict:
    """The success rate of a deterministic policy on `episodes` fresh episodes: one per world, the first to end counts.
    A time out, a cube beyond 1 m and a non-finite world are failures."""
    assert episodes <= env.num_envs
    env._reset(torch.arange(env.num_envs, device=env.device))
    obs = env.get_observations()
    outcome = torch.zeros(env.num_envs, dtype=torch.long, device=env.device)   # 0 running, 1 success, 2 failure
    steps = torch.zeros(env.num_envs, dtype=torch.long, device=env.device)
    for t in range(EPISODE_STEPS + 2):
        obs, _, dones, _ = env.step(policy(obs))
        ended = (dones.bool()) & (outcome == 0)
        outcome[ended & env.last_success] = 1
        outcome[ended & ~env.last_success] = 2
        steps[ended] = t + 1
        if (outcome[:episodes] != 0).all():
            break
    won = outcome[:episodes] == 1
    return {"success": float(won.float().mean()), "episodes": episodes,
            "seconds_to_success": float(steps[:episodes][won].float().mean() / 50) if won.any() else None}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("skill", choices=["pick"])
    p.add_argument("--envs", type=int, default=4096)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--iterations", type=int, default=400)
    p.add_argument("--eval-every", type=int, default=25)
    p.add_argument("--eval-episodes", type=int, default=512)
    p.add_argument("--out", type=Path, default=Path("runs"))
    args = p.parse_args(argv)
    assert args.seed != PRACTICE_SEED, "the practice seed is for evaluation, never for training"
    torch.manual_seed(args.seed)
    out = args.out / f"{args.skill}-seed{args.seed}"
    out.mkdir(parents=True, exist_ok=True)
    skills = out / "skills"
    skills.mkdir(exist_ok=True)

    env = PickEnv(args.envs, seed=args.seed)
    eval_env = PickEnv(args.eval_episodes, seed=PRACTICE_SEED)
    cfg = json.loads(json.dumps(CONFIG))
    runner = OnPolicyRunner(env, cfg, str(out / "log"), device="cuda:0")
    history = []
    done_iterations = 0
    t0 = time.time()
    while done_iterations < args.iterations:
        chunk = min(args.eval_every, args.iterations - done_iterations)
        runner.learn(num_learning_iterations=chunk, init_at_random_ep_len=done_iterations == 0)
        done_iterations += chunk
        runner.save(str(out / f"model_{done_iterations}.pt"))
        name = f"{args.skill}_{done_iterations}.pt"
        runner.export_policy_to_jit(str(skills), name)
        problems = check_skill(skills / name)
        policy = runner.get_inference_policy(device="cuda:0")
        result = evaluate(policy, eval_env, args.eval_episodes) | {"iteration": done_iterations, "minutes": round((time.time() - t0) / 60, 1),
                                                                    "check_skill": problems or "ok"}
        history.append(result)
        print("EVAL", json.dumps(result), flush=True)
        (out / "eval.json").write_text(json.dumps(history, indent=1))
    best = max(history, key=lambda r: r["success"])
    print("BEST", json.dumps(best), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
