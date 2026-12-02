"""The task in PDDL (pddl/domain.pddl, pddl/problem.pddl, as in docs/pipeline-guide.md), parsed with pddl 0.5.1, grounded,
and planned by breadth-first search over STRIPS states. The plan is always pick(cube), then place(cube, box); it is still
derived from the files, so the executor's preconditions and effects are the PDDL ones and not a second copy in code.
"""

from __future__ import annotations

import itertools
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from pddl import parse_domain, parse_problem
from pddl.logic.base import And, Not
from pddl.logic.predicates import Predicate

REPO = Path(__file__).resolve().parent.parent
DOMAIN = REPO / "pddl" / "domain.pddl"
PROBLEM = REPO / "pddl" / "problem.pddl"

Atom = tuple  # (predicate name, *object names), e.g. ("in", "cube", "box")


@dataclass(frozen=True)
class Step:
    """One grounded action: its name, its objects, and its precondition and effects as ground atoms."""
    name: str
    args: tuple[str, ...]
    pre: tuple[Atom, ...]                    # every atom must hold (the domain's preconditions are positive conjunctions)
    add: tuple[Atom, ...]
    delete: tuple[Atom, ...]

    def __str__(self) -> str:
        return f"{self.name}({', '.join(self.args)})"


def _literals(formula) -> list[tuple[bool, Predicate]]:
    """A conjunction of literals as (positive, predicate) pairs."""
    if isinstance(formula, And):
        return [lit for op in formula.operands for lit in _literals(op)]
    if isinstance(formula, Not):
        return [(False, formula.argument)]
    if isinstance(formula, Predicate):
        return [(True, formula)]
    raise ValueError(f"only conjunctions of literals are supported, not {formula}")


def _ground(pred: Predicate, binding: dict[str, str]) -> Atom:
    return (pred.name, *(binding.get(t.name, t.name) for t in pred.terms))


def ground(domain, problem) -> list[Step]:
    objects = {o.name: set(o.type_tags) for o in problem.objects}
    steps = []
    for action in domain.actions:
        choices = [[name for name, tags in objects.items() if tags & set(v.type_tags)] for v in action.parameters]
        for combo in itertools.product(*choices):
            binding = {v.name: obj for v, obj in zip(action.parameters, combo)}
            pre = [(pos, _ground(p, binding)) for pos, p in _literals(action.precondition)]
            if any(not pos for pos, _ in pre):
                raise ValueError(f"{action.name}: negative preconditions are not supported")
            eff = [(pos, _ground(p, binding)) for pos, p in _literals(action.effect)]
            steps.append(Step(action.name, combo, tuple(a for _, a in pre), tuple(a for pos, a in eff if pos),
                              tuple(a for pos, a in eff if not pos)))
    return steps


def load(domain_path: Path = DOMAIN, problem_path: Path = PROBLEM):
    domain, problem = parse_domain(domain_path), parse_problem(problem_path)
    init = frozenset(_ground(p, {}) for p in problem.init)
    goal = tuple(a for pos, a in ((pos, _ground(p, {})) for pos, p in _literals(problem.goal)) if pos)
    return ground(domain, problem), init, goal


def plan(domain_path: Path = DOMAIN, problem_path: Path = PROBLEM) -> list[Step]:
    """The shortest sequence of grounded actions from the problem's init to its goal."""
    steps, init, goal = load(domain_path, problem_path)
    frontier, seen = deque([(init, [])]), {init}
    while frontier:
        state, path = frontier.popleft()
        if all(g in state for g in goal):
            return path
        for s in steps:
            if all(p in state for p in s.pre):
                nxt = (state - set(s.delete)) | set(s.add)
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append((nxt, path + [s]))
    raise ValueError("the goal cannot be reached from the initial state")
