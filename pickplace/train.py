"""PPO training of a skill with rsl_rl, on the guide's configuration, with checkpoints chosen on a validation seed.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.train pick --envs 4096 --seed 1 --iterations 400
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.train pick --select runs/pick-seed0   # an existing run

Every --eval-every iterations it saves a checkpoint, exports the policy as a TorchScript skill (the observation normalizer
inside, as the course's interface requires), has check_skill look at it, and measures the success rate on --eval-episodes
episodes drawn from --val-seed, with the evaluation generator reseeded each time so every checkpoint sees the same worlds.
The best checkpoint by that score is the chosen one (the guide found that pick peaks and then degrades, so every checkpoint
is kept), and it is evaluated once on the practice seed, which training never uses; that number is the estimate.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import torch

from rsl_rl.runners import OnPolicyRunner
from twin_tools.skill import check_skill, load_skill
from twin_tools.task import PRACTICE_SEED

from .chain import evaluate_chain
from .env import EPISODE_STEPS, PickEnv
from .place_env import PlaceEnv

DEFAULT_VAL_SEED = 12345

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


def skill_policy(path: Path, device: str = "cuda:0"):
    """A TorchScript skill as a policy on the environment's observation dictionary."""
    act = load_skill(path, device)
    return lambda obs: act(obs["policy"])


@torch.no_grad()
def evaluate(policy, env: PickEnv, episodes: int, seed: int) -> dict:
    """The success rate of a deterministic policy on `episodes` fresh episodes drawn from `seed`: one per world, the first to
    end counts. A time out, a cube beyond 1 m and a non-finite world are failures."""
    assert episodes <= env.num_envs
    env.reseed(seed)
    env._reset(torch.arange(env.num_envs, device=env.device))
    obs = env.get_observations()
    outcome = torch.zeros(env.num_envs, dtype=torch.long, device=env.device)   # 0 running, 1 success, 2 failure
    steps = torch.zeros(env.num_envs, dtype=torch.long, device=env.device)
    for t in range(EPISODE_STEPS + 2):
        obs, _, dones, _ = env.step(policy(obs))
        ended = dones.bool() & (outcome == 0)
        outcome[ended & env.last_success] = 1
        outcome[ended & ~env.last_success] = 2
        steps[ended] = t + 1
        if (outcome[:episodes] != 0).all():
            break
    won = outcome[:episodes] == 1
    return {"success": float(won.float().mean()), "episodes": episodes, "seed": seed,
            "seconds_to_success": float(steps[:episodes][won].float().mean() / 50) if won.any() else None}


def chain_scorer(pick_skill: Path):
    """The score of a place policy: the chained success of the fixed pick skill followed by it (see chain.py)."""
    pick = skill_policy(pick_skill)

    def score(policy, env, episodes: int, seed: int) -> dict:
        r = evaluate_chain(pick, policy, env, episodes, seed)
        return r | {"success": r["chained"], "seconds_to_success": r["seconds_place"]}

    return score


def choose_and_estimate(skills: Path, names: list[str], eval_env: PickEnv, episodes: int, val_seed: int, history: list[dict],
                        previous: dict | None = None, name: str = "pick", score=evaluate, estimate: bool = True):
    """Pick the best exported skill by validation score, evaluate it once on the practice seed, and copy it to <name>.pt.
    When `previous` (an earlier final.json) already chose the same skill, its practice estimate stands: no second look."""
    best = max(history, key=lambda r: r["success"])
    chosen = skills / best["skill"]
    if not estimate:                                   # the practice seed is kept for a later, final choice (e.g. a chained one)
        practice = None
    elif previous and previous.get("chosen") == best["skill"]:
        practice = previous["practice_estimate"]
    else:
        practice = score(skill_policy(chosen), eval_env, episodes, PRACTICE_SEED)
    shutil.copy(chosen, skills / f"{name}.pt")
    final = {"chosen": best["skill"], "iteration": best.get("iteration"), "validation": best, "practice_estimate": practice,
             "check_skill": check_skill(skills / f"{name}.pt") or "ok"}
    print("CHOSEN", json.dumps(final), flush=True)
    return final


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("skill", choices=["pick", "place"])
    p.add_argument("--pick-skill", type=Path, default=Path("skills/pick.pt"), help="place: the pick skill its chained score is measured with")
    p.add_argument("--envs", type=int, default=4096)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--val-seed", type=int, default=DEFAULT_VAL_SEED)
    p.add_argument("--iterations", type=int, default=400)
    p.add_argument("--eval-every", type=int, default=25)
    p.add_argument("--eval-episodes", type=int, default=512)
    p.add_argument("--out", type=Path, default=Path("runs"))
    p.add_argument("--select", type=Path, help="evaluate the skills in an existing run directory instead of training")
    p.add_argument("--no-estimate", action="store_true", help="do not spend the practice seed on this run's own winner")
    p.add_argument("--resume", type=Path, help="continue a run from its model_N.pt checkpoint, up to --iterations in all")
    args = p.parse_args(argv)
    assert args.val_seed != PRACTICE_SEED, "the practice seed is kept for the final estimate"
    score = evaluate if args.skill == "pick" else chain_scorer(args.pick_skill)   # place is scored on the chain, always on a pick-start world
    make_env = PickEnv if args.skill == "pick" else PlaceEnv

    if args.select:  # re-evaluate a finished run's exported skills on the validation seed
        skills = args.select / "skills"
        eval_env = PickEnv(args.eval_episodes, seed=args.val_seed)
        history = []
        for path in sorted(skills.glob(f"{args.skill}_*.pt"), key=lambda q: int(q.stem.split("_")[-1])):
            r = score(skill_policy(path), eval_env, args.eval_episodes, args.val_seed)
            history.append(r | {"skill": path.name, "iteration": int(path.stem.split("_")[-1])})
            print("VAL", json.dumps(history[-1]), flush=True)
        final = choose_and_estimate(skills, [], eval_env, args.eval_episodes, args.val_seed, history, name=args.skill, score=score)
        (args.select / "selection.json").write_text(json.dumps({"validation": history, "final": final}, indent=1))
        return 0

    assert args.seed not in (PRACTICE_SEED, args.val_seed), "a training seed must differ from the validation and practice seeds"
    torch.manual_seed(args.seed)
    out = args.resume.resolve().parent if args.resume else args.out / f"{args.skill}-seed{args.seed}"
    out.mkdir(parents=True, exist_ok=True)
    skills = out / "skills"
    skills.mkdir(exist_ok=True)

    env_seed = args.seed + 1000 if args.resume else args.seed   # a resumed run draws new worlds, not the first run's again
    env = make_env(args.envs, seed=env_seed)
    eval_env = PickEnv(args.eval_episodes, seed=args.val_seed)   # for place too: the chain starts from the pick precondition
    runner = OnPolicyRunner(env, json.loads(json.dumps(CONFIG)), str(out / "log"), device="cuda:0")
    history, done_iterations, t0, previous = [], 0, time.time(), None
    if args.resume:
        runner.load(str(args.resume))
        done_iterations = int(args.resume.stem.split("_")[-1])   # model_N.pt is named by the cumulative iteration; load() does not restore it
        runner.current_learning_iteration = done_iterations
        history = json.loads((out / "eval.json").read_text())
        previous = json.loads((out / "final.json").read_text()) if (out / "final.json").exists() else None
        print(f"RESUMED from {args.resume.name} at iteration {done_iterations} with {len(history)} evaluations", flush=True)
    while done_iterations < args.iterations:
        chunk = min(args.eval_every, args.iterations - done_iterations)
        runner.learn(num_learning_iterations=chunk, init_at_random_ep_len=done_iterations == 0)
        done_iterations += chunk
        runner.save(str(out / f"model_{done_iterations}.pt"))
        name = f"{args.skill}_{done_iterations}.pt"
        runner.export_policy_to_jit(str(skills), name)
        problems = check_skill(skills / name)
        result = score(runner.get_inference_policy(device="cuda:0"), eval_env, args.eval_episodes, args.val_seed)
        result |= {"iteration": done_iterations, "skill": name, "minutes": round((time.time() - t0) / 60, 1),
                   "check_skill": problems or "ok", "resets_out_of_draws": env.total_out_of_draws}
        history.append(result)
        print("EVAL", json.dumps(result), flush=True)
        (out / "eval.json").write_text(json.dumps(history, indent=1))
    final = choose_and_estimate(skills, [], eval_env, args.eval_episodes, args.val_seed, history, previous, name=args.skill, score=score,
                                estimate=not args.no_estimate)
    (out / "final.json").write_text(json.dumps(final, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
