"""The plan executor: runs the PDDL plan (pickplace/plan.py) with the skills, in every world at once, and logs the state.

For each world it starts the plan's first action, and before every action it checks the action's PDDL precondition with the
predicate functions (pickplace/predicates.py, through state.View): an action whose precondition is false is refused and the
world stops there. An action ends when its PDDL effects have held for HOLD_S (the executor's own test, used only to move on),
when it has run ACTION_TIMEOUT_S (5 s), when the cube leaves the 1 m range, or when the world goes non-finite. At a
handover the next skill starts as a skill's start requires: the arm targets restart at the current joint positions and
the last action at zero.

The executor decides nothing about success. Every control step it logs the state the judge needs (the cube's pose and
velocity, the box, the jaws, whether the world is finite) and which action each world was running; pickplace/judge.py
decides each episode from that log alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import torch

from twin_tools.task import ACTION_TIMEOUT_S

from .env import DT, HOLD_STEPS, MAX_CUBE_RANGE, PickEnv
from .plan import Atom, Step, plan as make_plan
from .sim import jaw_half_extents

ACTION_STEPS = int(round(ACTION_TIMEOUT_S / DT))
PREDICATES = {"on": "on", "holding": "holding", "in": "inside", "gripper-empty": "gripper_empty"}   # PDDL name -> View key
LOGGED = ("cube_pos", "cube_quat", "cube_vel", "box_pos", "jaw1_pos", "jaw1_quat", "jaw2_pos", "jaw2_quat")
# why a world stopped, as the executor saw it (the judge recomputes its own verdict from the log)
RUNNING, COMPLETED, TIMED_OUT, OUT_OF_RANGE, NON_FINITE, REFUSED = range(6)


def holds(atom: Atom, pred: dict[str, torch.Tensor]) -> torch.Tensor:
    """A ground atom's truth per world. This environment has one cube and one box, so the objects name them."""
    name, *args = atom
    assert all(a in ("cube", "box") for a in args), f"unknown object in {atom}"
    return pred[PREDICATES[name]]


def all_hold(atoms, pred, positive: bool = True) -> torch.Tensor:
    out = None
    for a in atoms:
        v = holds(a, pred) if positive else ~holds(a, pred)
        out = v if out is None else out & v
    return out


@dataclass
class Log:
    """What the executor saw, one row per control step: the state per world, and the action each world was running
    (-1 when it was running none). `events` records each action start and refusal."""
    plan: list[str]
    half: tuple[float, float, float]
    hold_steps: int = HOLD_STEPS
    action_steps: int = ACTION_STEPS
    max_range: float = MAX_CUBE_RANGE
    dt: float = DT
    state: dict[str, list[torch.Tensor]] = field(default_factory=lambda: {k: [] for k in LOGGED + ("finite", "action")})
    events: list[tuple[int, str, torch.Tensor]] = field(default_factory=list)   # (step, "start <action>" or "refused <action>", worlds)

    def stacked(self) -> dict[str, torch.Tensor]:
        return {k: torch.stack(v) for k, v in self.state.items()}

    def save(self, path) -> None:
        torch.save({"plan": self.plan, "half": self.half, "hold_steps": self.hold_steps, "action_steps": self.action_steps,
                    "max_range": self.max_range, "dt": self.dt, "events": self.events,
                    "state": {k: v.cpu() for k, v in self.stacked().items()}}, path)


class Executor:
    def __init__(self, env: PickEnv, skills: dict[str, object], steps: list[Step] | None = None):
        self.env, self.skills = env, skills
        self.steps = steps if steps is not None else make_plan()
        missing = {s.name for s in self.steps} - set(skills)
        assert not missing, f"no skill for {missing}"

    @torch.no_grad()
    def run(self, episodes: int, seed: int, on_step=None) -> Log:
        env, steps = self.env, self.steps
        n, dev = env.num_envs, env.device
        env.reseed(seed)
        env._reset(torch.arange(n, device=dev))
        log = Log(plan=[str(s) for s in steps], half=tuple(float(h) for h in jaw_half_extents()))
        act = torch.zeros(n, dtype=torch.long, device=dev)            # the action each world runs (-1: none)
        last = torch.zeros(n, dtype=torch.long, device=dev)           # the last action it ran, for display
        status = torch.zeros(n, dtype=torch.long, device=dev)
        in_action = torch.zeros(n, dtype=torch.long, device=dev)      # control steps in the current action
        streak = torch.zeros(n, dtype=torch.long, device=dev)         # steps the current action's effects have held
        sim = env.sim

        pred = env.view.predicates()
        ok = all_hold(steps[0].pre, pred)
        log.events.append((0, f"start {steps[0]}", torch.nonzero(ok).flatten().cpu()))
        if (~ok).any():
            log.events.append((0, f"refused {steps[0]}", torch.nonzero(~ok).flatten().cpu()))
        act[~ok], status[~ok] = -1, REFUSED

        obs = env.get_observations()
        for t in range(1, ACTION_STEPS * len(steps) + 2):
            running = act >= 0
            action = torch.zeros(n, 7, device=dev)
            for k, s in enumerate(steps):
                sel = act == k
                if sel.any():
                    action = torch.where(sel[:, None], self.skills[s.name](obs), action)
            a, v, pred, finite, _ = env.advance(action)
            env.last_action = a
            for key in LOGGED:
                log.state[key].append(v[key].clone())
            log.state["finite"].append(finite.clone())
            log.state["action"].append(act.clone())

            in_action += running.long()
            effects = torch.zeros(n, dtype=torch.bool, device=dev)
            for k, s in enumerate(steps):
                sel = act == k
                if sel.any():
                    eff = all_hold(s.add, pred)
                    if s.delete:
                        eff = eff & all_hold(s.delete, pred, positive=False)
                    effects = torch.where(sel, eff, effects)
            streak = torch.where(running & effects, streak + 1, torch.zeros_like(streak))
            done = running & (streak >= HOLD_STEPS)
            far = v["cube_pos"].norm(dim=-1) > MAX_CUBE_RANGE
            stop = running & ~done
            for flag, code in ((~finite, NON_FINITE), (far & finite, OUT_OF_RANGE), (in_action >= ACTION_STEPS, TIMED_OUT)):
                hit = stop & flag & (status == RUNNING)
                status[hit] = code
            stopped = running & (status != RUNNING)
            act[stopped] = -1

            if done.any():                                            # the action reached its effects: the next one, or the end
                was = act.clone()                                     # so a world moved on to action k+1 is not also finished in it
                for k, s in enumerate(steps):
                    ids = torch.nonzero(done & (was == k)).flatten()
                    if len(ids) == 0:
                        continue
                    if k + 1 == len(steps):
                        act[ids], status[ids] = -1, COMPLETED
                        continue
                    nxt = steps[k + 1]
                    ok = all_hold(nxt.pre, {key: val[ids] for key, val in pred.items()})
                    go, no = ids[ok], ids[~ok]
                    if len(no):
                        act[no], status[no] = -1, REFUSED
                        log.events.append((t, f"refused {nxt}", no.cpu()))
                    if len(go):
                        act[go], in_action[go], streak[go] = k + 1, 0, 0
                        sim.target[sim.arm_idx[go]] = sim.joint_q[go, :6]      # arm targets restart at the current joints
                        env.last_action[go] = 0.0                              # and the last action at zero
                        log.events.append((t, f"start {nxt}", go.cpu()))
            last = torch.where(act >= 0, act, last)
            if on_step is not None:
                on_step(phase=last, outcome=status, reason=status, pred=pred, v=v)
            obs = env.get_observations()
            if not (act[:episodes] >= 0).any():
                break
        return log
