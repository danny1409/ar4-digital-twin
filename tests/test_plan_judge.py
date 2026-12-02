"""The PDDL task (pddl/), the plan derived from it, and the judge's rules on synthetic logs."""

from pathlib import Path

import pytest

pytest.importorskip("pddl")
torch = pytest.importorskip("torch")

from pddl import parse_domain, parse_problem  # noqa: E402

from pickplace import plan  # noqa: E402
from pickplace.judge import FAILURES, decide  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def test_pddl_files_parse_as_in_the_guide():
    domain = parse_domain(REPO / "pddl" / "domain.pddl")
    problem = parse_problem(REPO / "pddl" / "problem.pddl")
    assert domain.name == "pick-place" and {a.name for a in domain.actions} == {"pick", "place"}
    assert {p.name for p in domain.predicates} == {"on", "holding", "in", "gripper-empty"}
    assert problem.name == "put-the-cube-in-the-box"
    assert {(o.name, *o.type_tags) for o in problem.objects} == {("cube", "item"), ("box", "box")}


def test_plan_is_pick_then_place_with_the_pddl_conditions():
    steps = plan.plan()
    assert [str(s) for s in steps] == ["pick(cube)", "place(cube, box)"]
    pick, place = steps
    assert set(pick.pre) == {("on", "cube"), ("gripper-empty",)}
    assert pick.add == (("holding", "cube"),) and set(pick.delete) == {("on", "cube"), ("gripper-empty",)}
    assert place.pre == (("holding", "cube"),)
    assert set(place.add) == {("in", "cube", "box"), ("gripper-empty",)} and place.delete == (("holding", "cube"),)


def _log(T, n, action_rows):
    action = torch.tensor(action_rows, dtype=torch.long).reshape(T, n)
    return (torch.zeros(T, n, dtype=torch.bool), action, torch.zeros(T, n, dtype=torch.bool), torch.ones(T, n, dtype=torch.bool))


def test_judge_success_needs_the_goal_for_hold_steps():
    T, hold = 12, 3
    goal, action, far, finite = _log(T, 2, [[0, 0]] * 4 + [[1, 1]] * 8)
    goal[6:9, 0] = True          # world 0: three steps in a row: success at step 8
    goal[6:8, 1] = True          # world 1: two, then lost: not enough
    goal[9, 1] = True
    out = decide(goal, action, far, finite, hold, action_steps=10)
    assert out["success"].tolist() == [True, False]
    assert int(out["step"][0]) == 8


def test_judge_failures_time_range_and_finiteness():
    T, hold, limit = 8, 2, 5
    goal, action, far, finite = _log(T, 4, [[0, 0, 0, 0]] * T)
    far[2, 1] = True                               # world 1: cube beyond the range
    finite[3, 2] = False                           # world 2: non-finite
    goal[6:8, 3] = True                            # world 3: the goal only after its action ran past 5 s
    out = decide(goal, action, far, finite, hold, limit)
    names = [FAILURES[int(r)] for r in out["reason"]]
    assert out["success"].tolist() == [False, False, False, False]
    assert names[1] == "out_of_range" and names[2] == "non_finite" and names[3] == "action_timeout"
    assert names[0] == "action_timeout"            # world 0 ran its action out without the goal


def test_judge_ignores_steps_with_no_action():
    goal, action, far, finite = _log(6, 1, [[-1]] * 6)   # a refused plan: no action ever ran
    goal[:] = True
    out = decide(goal, action, far, finite, 2, 5)
    assert out["success"].tolist() == [False] and FAILURES[int(out["reason"][0])] == "refused_or_unfinished"
