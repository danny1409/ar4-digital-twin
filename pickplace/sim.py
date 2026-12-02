"""The simulation core: many copies of one world (the twin, a table, the cube and the box) on Newton's GPU MuJoCo solver.

Settings are the pipeline guide's: solver step 1e-3 s, 20 solver steps per 50 Hz control step, MuJoCo elliptic cone with
impratio 10, friction 0.8 on every shape, a 5 mm contact gap, the contact time constant 2e-3 s with damping ratio 1,
no collisions among the twin's own shapes, position drives with ke = effort / 0.05 rad on the arm and effort / 1 mm on
the jaws, and a jaw target that ramps toward open or closed at one stroke per JAW_RAMP_S at every solver step.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import torch
import warp as wp

import newton
from twin_tools import kdb
from twin_tools.kdb import si
from twin_tools.skill import CONTROL_HZ, JAW_RAMP_S
from twin_tools.task import (BOX_INNER, BOX_MASS, BOX_WALL_HEIGHT, BOX_WALL_THICKNESS, CUBE_EDGE, CUBE_FRICTION,
                             CUBE_MASS, TABLE_Z)

REPO = Path(__file__).resolve().parent.parent
DT = 1e-3
SUBSTEPS = round(1.0 / CONTROL_HZ / DT)  # 20 solver steps per control step
CONTACT_TIMECONST, CONTACT_DAMPRATIO = 2e-3, 1.0  # MuJoCo solref; the time constant is at least two solver steps
CONTACT_GAP = 0.005  # m, Newton's default is 0.1
ARM_GAIN_RANGE = 0.05  # rad of position error at which an arm drive reaches its effort limit
JAW_GAIN_RANGE = 1e-3  # m, the same for the jaws
GRIPPER = "grippers/gripper.md"
BODIES = 12  # per world: base, links 1-6, gripper base, jaw1, jaw2, cube, box
CUBE, BOX = 10, 11  # a world's body indices
DOFS, COORDS = 20, 22  # per world: 6 arm + 2 jaws + 6 cube + 6 box dofs; coordinates have 7 per free body


def jaw_half_extents() -> tuple[float, float, float]:
    """Half extents of a jaw's box, as twin/build.py builds it."""
    return si(GRIPPER, "jaw1_size_x") / 4, si(GRIPPER, "jaw1_size_y") / 2, si(GRIPPER, "jaw1_size_z") / 2


def _load_twin():
    spec = importlib.util.spec_from_file_location("twin_build", REPO / "twin" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@wp.kernel
def _ramp_jaws(target: wp.array(dtype=float), jaw1: wp.array(dtype=int), jaw2: wp.array(dtype=int),
               opening: wp.array(dtype=float), floor: wp.array(dtype=float), stroke: float, rate: float):
    """Move each jaw's target toward open (1) or closed (0) by at most `rate` metres: one solver step of the ramp. `floor` is
    the least the jaw target may be commanded to in that world (0 normally; a place start holds it at the cube's face)."""
    w = wp.tid()
    goal = wp.max(opening[w] * stroke, floor[w])
    t1 = target[jaw1[w]]
    t2 = target[jaw2[w]]
    target[jaw1[w]] = t1 + wp.clamp(goal - t1, -rate, rate)
    target[jaw2[w]] = t2 + wp.clamp(goal - t2, -rate, rate)


class Sim:
    def __init__(self, num_envs: int, device: str = "cuda:0", capture: bool = True, ground_z: float = TABLE_Z,
                 jaw_force_scale: float = 1.0, contact_gap: float = CONTACT_GAP):
        """jaw_force_scale and contact_gap are for experiments only; the defaults are the kDB's value and the guide's."""
        self.n, self.device, self._jaw_scale, self._gap = num_envs, device, jaw_force_scale, contact_gap
        K = kdb
        kdb.use(REPO / "kdb")
        twin = _load_twin()

        world = newton.ModelBuilder()
        twin.build(world)
        twin_shapes = list(range(world.shape_count))
        world.add_ground_plane(height=ground_z, cfg=newton.ModelBuilder.ShapeConfig(mu=CUBE_FRICTION))
        cube = world.add_body(xform=wp.transform((0.3, 0.0, TABLE_Z + CUBE_EDGE / 2), wp.quat_identity()), label="cube")
        h = CUBE_EDGE / 2
        world.add_shape_box(cube, hx=h, hy=h, hz=h, cfg=newton.ModelBuilder.ShapeConfig(
            density=CUBE_MASS / CUBE_EDGE**3, mu=CUBE_FRICTION))
        self._add_box(world)
        for a in twin_shapes:  # no collisions among the twin's own shapes; it still meets the table, cube and box
            for b in twin_shapes:
                if a < b:
                    world.add_shape_collision_filter_pair(a, b)
        main = newton.ModelBuilder()
        main.replicate(world, num_envs)
        self.model = model = main.finalize(device=device)
        assert model.body_count == num_envs * BODIES and model.joint_dof_count == num_envs * DOFS, "unexpected world layout"
        self._contacts_and_drives()
        self._gravity = tuple(float(g) for g in model.gravity.numpy()[0])
        self.solver = newton.solvers.SolverMuJoCo(model, use_mujoco_cpu=False, cone="elliptic", impratio=10.0,
                                                  nconmax=128, njmax=256)
        self.states = [model.state(), model.state()]
        self.control = model.control()
        wp_ = wp.to_torch
        self.body_q = wp_(self.states[0].body_q)
        self.body_qd = wp_(self.states[0].body_qd)
        self.joint_q = wp_(self.states[0].joint_q).view(num_envs, COORDS)
        self.joint_qd = wp_(self.states[0].joint_qd).view(num_envs, DOFS)
        self.target = wp_(self.control.joint_target_q)
        # where each world's arm and jaw targets live in the control array
        starts = model.joint_target_q_start.numpy()
        labels = list(model.joint_label)
        per = len(labels) // num_envs
        col = lambda label: [starts[w * per + labels.index(label, 0, per)] for w in range(num_envs)]
        self.arm_idx = torch.tensor([col(f"J{j}") for j in range(1, 7)], device=device).T.contiguous()  # (n, 6)
        self.jaw_idx = torch.tensor([col("JAW1"), col("JAW2")], device=device).T.contiguous()
        self.opening = torch.ones(num_envs, device=device)  # 1 = jaws commanded open, 0 = closed (a warp-shared buffer)
        self._opening_wp = wp.from_torch(self.opening)
        self.jaw_floor = torch.zeros(num_envs, device=device)  # m: the least jaw target per world (a warp-shared buffer)
        self._floor_wp = wp.from_torch(self.jaw_floor)
        self._jaw1 = wp.from_torch(self.jaw_idx[:, 0].contiguous().to(torch.int32))
        self._jaw2 = wp.from_torch(self.jaw_idx[:, 1].contiguous().to(torch.int32))
        self.stroke = si(GRIPPER, "jaw_stroke")
        self.lower = torch.tensor([si(f"joints/j{j}.md", "lower_limit") for j in range(1, 7)], device=device)
        self.upper = torch.tensor([si(f"joints/j{j}.md", "upper_limit") for j in range(1, 7)], device=device)
        self.v_max = torch.tensor([si(f"joints/j{j}.md", "velocity_limit") for j in range(1, 7)], device=device)
        self.graph = None
        self._reset_state()
        self.target[self.arm_idx] = self.hold_targets()
        self._substeps()  # warm-up: compile every kernel, which graph capture needs
        self._reset_state()
        if capture and "cuda" in device:
            with wp.ScopedCapture(device=device) as cap:
                self._substeps()
            self.graph = cap.graph

    # -- scene --------------------------------------------------------------------------------------------------------
    @staticmethod
    def _add_box(world: newton.ModelBuilder) -> None:
        """The open box: a floor and four walls on one free body, centered on the origin, its bottom face at z = 0."""
        t, inner, rim = BOX_WALL_THICKNESS, BOX_INNER, BOX_WALL_HEIGHT
        outer = inner / 2 + t
        parts = [((0, 0, t / 2), (outer, outer, t / 2))]  # floor, t thick
        for s in (-1, 1):
            parts.append(((0, s * (inner / 2 + t / 2), rim / 2), (outer, t / 2, rim / 2)))  # walls along x
            parts.append(((s * (inner / 2 + t / 2), 0, rim / 2), (t / 2, inner / 2, rim / 2)))  # walls along y
        volume = sum(8 * h[0] * h[1] * h[2] for _, h in parts)
        body = world.add_body(xform=wp.transform((0.3, 0.2, TABLE_Z), wp.quat_identity()), label="box")
        cfg = newton.ModelBuilder.ShapeConfig(density=BOX_MASS / volume, mu=CUBE_FRICTION)
        for c, h in parts:
            world.add_shape_box(body, xform=wp.transform(c, wp.quat_identity()), hx=h[0], hy=h[1], hz=h[2], cfg=cfg)

    def _contacts_and_drives(self) -> None:
        m = self.model
        ke = np.full(m.shape_count, 1.0 / (CONTACT_TIMECONST * CONTACT_DAMPRATIO) ** 2, dtype=np.float32)
        kd = np.full(m.shape_count, 2.0 / CONTACT_TIMECONST, dtype=np.float32)
        m.shape_material_ke.assign(ke)
        m.shape_material_kd.assign(kd)
        m.shape_material_mu.assign(np.full(m.shape_count, CUBE_FRICTION, dtype=np.float32))
        m.shape_gap.assign(np.full(m.shape_count, self._gap, dtype=np.float32))
        qd_start = m.joint_qd_start.numpy()
        effort, velocity = m.joint_effort_limit.numpy(), m.joint_velocity_limit.numpy()
        mode, gain_p, gain_d = m.joint_target_mode.numpy(), m.joint_target_ke.numpy(), m.joint_target_kd.numpy()
        for j, label in enumerate(m.joint_label):
            d = qd_start[j]
            if label.startswith("JAW") and self._jaw_scale != 1.0:
                effort[d] *= self._jaw_scale
                m.joint_effort_limit.assign(effort)
            if label.startswith("J") and label[1:].isdigit():
                gain_p[d] = effort[d] / ARM_GAIN_RANGE
            elif label.startswith("JAW"):
                gain_p[d] = effort[d] / JAW_GAIN_RANGE
            else:
                continue
            gain_d[d] = effort[d] / velocity[d]
            mode[d] = int(newton.JointTargetMode.POSITION)
        m.joint_target_mode.assign(mode)
        m.joint_target_ke.assign(gain_p)
        m.joint_target_kd.assign(gain_d)

    # -- stepping -----------------------------------------------------------------------------------------------------
    def _substeps(self) -> None:
        rate = self.stroke * DT / JAW_RAMP_S
        s0, s1 = self.states
        for _ in range(SUBSTEPS // 2):
            for a, b in ((s0, s1), (s1, s0)):
                wp.launch(_ramp_jaws, dim=self.n, inputs=[self.control.joint_target_q, self._jaw1, self._jaw2,
                                                           self._opening_wp, self._floor_wp, self.stroke, rate], device=self.device)
                self.solver.step(a, b, self.control, None, DT)

    def step(self, arm_target: torch.Tensor) -> None:
        """One control step: the arm targets (n, 6), then 20 solver steps with the jaw ramp; opening is set beforehand."""
        self.target[self.arm_idx] = arm_target
        if self.graph is not None:
            wp.capture_launch(self.graph)
        else:
            self._substeps()

    # -- state --------------------------------------------------------------------------------------------------------
    def _reset_state(self) -> None:
        self.joint_q.zero_()
        self.joint_q[:, 6 + 2 + 3 + 3] = 1.0   # cube quaternion w (x, y, z, w order)
        self.joint_q[:, 6 + 2 + 7 + 6] = 1.0   # box quaternion w (coordinates 15-17 position, 18-21 quaternion)
        self.joint_q[:, 8:11] = torch.tensor([0.3, 0.0, TABLE_Z + CUBE_EDGE / 2], device=self.device)
        self.joint_q[:, 15:18] = torch.tensor([0.3, 0.2, TABLE_Z], device=self.device)
        self.joint_q[:, 6:8] = self.stroke          # jaws open
        self.joint_qd.zero_()
        self.sync()
        self.target[self.jaw_idx] = self.joint_q[:, 6:8]  # the jaw targets start where the jaws are
        self.opening.fill_(1.0)

    def sync(self) -> None:
        """Recompute body poses from the joint coordinates and copy the arm and jaw targets from them."""
        newton.eval_fk(self.model, self.states[0].joint_q, self.states[0].joint_qd, self.states[0])
        self.states[1].assign(self.states[0])

    def set_world_gravity(self, off: torch.Tensor) -> None:
        """Gravity off in the worlds where `off` is true (the guide closes the jaws weightless), on in the rest. model.gravity
        holds one vector per world, so worlds that are reset at different times can have different gravity."""
        g = wp.to_torch(self.model.gravity)
        g[: self.n] = torch.where(off[:, None], torch.zeros(1, 3, device=self.device),
                                  torch.tensor(self._gravity, device=self.device)[None, :])
        self.solver.notify_model_changed(newton.ModelFlags.MODEL_PROPERTIES)

    def set_gravity(self, on: bool) -> None:
        """Gravity on or off in every world (the guide closes the jaws with it off). The captured graph reads the array."""
        self.model.set_gravity(self._gravity if on else (0.0, 0.0, 0.0))
        self.solver.notify_model_changed(newton.ModelFlags.MODEL_PROPERTIES)

    def hold_targets(self) -> torch.Tensor:
        """The arm's current joint positions (n, 6), which are also where the targets should start."""
        return self.joint_q[:, :6].clone()
