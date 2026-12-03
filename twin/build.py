"""Your AR4 twin. twin-check loads this file and calls build().

Links are the meshes the CAD agent exported into cad/, one per link page, each in its own DH frame. Joint n turns about
the z axis of frame n-1, placed from the kDB's DH rows. Every density, limit, effort limit and velocity limit is read
from the kDB with twin_tools.kdb.si and passed on as it was returned. The servo gripper is on link 6; build_gripper()
builds the same gripper alone, fixed to the world.
"""

import math
import struct
from pathlib import Path

import numpy as np
import warp as wp

import newton
from twin_tools import dh, kdb
from twin_tools.kdb import si

CAD = Path(__file__).resolve().parent.parent / "cad"
LINKS = ["base"] + [f"link-{n}" for n in range(1, 7)]
GRIPPER = "grippers/gripper.md"
CLOSED_GAP = 0.002  # m between the closed jaw faces: a placeholder, so the closed jaws do not touch (NOTES.md)


def _transform(T: np.ndarray) -> wp.transform:
    """A 4x4 homogeneous matrix as a Warp transform (position, quaternion x y z w)."""
    R, t = T[:3, :3], T[:3, 3]
    w = math.sqrt(max(0.0, 1.0 + R[0, 0] + R[1, 1] + R[2, 2])) / 2.0
    if w > 1e-8:
        x, y, z = (R[2, 1] - R[1, 2]) / (4 * w), (R[0, 2] - R[2, 0]) / (4 * w), (R[1, 0] - R[0, 1]) / (4 * w)
    else:  # a half turn: take the largest diagonal term
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(0.0, R[i, i] - R[j, j] - R[k, k] + 1.0)) / 2.0
        q = [0.0, 0.0, 0.0]
        q[i] = s
        q[j] = (R[j, i] + R[i, j]) / (4 * s)
        q[k] = (R[k, i] + R[i, k]) / (4 * s)
        w = (R[k, j] - R[j, k]) / (4 * s)
        x, y, z = q
    return wp.transform((float(t[0]), float(t[1]), float(t[2])), (float(x), float(y), float(z), float(w)))


def _rz(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0, 0.0], [s, c, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])


def _stl(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Vertices in metres and triangle indices of an STL (binary or ASCII) that FreeCAD exported in millimetres."""
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        tri = np.array([[float(v) for v in line.split()[1:4]] for line in data.decode().splitlines()
                        if line.strip().startswith("vertex")], dtype=np.float64)
    else:
        n = struct.unpack("<I", data[80:84])[0]
        rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
        tri = rec["v"].reshape(-1, 3).astype(np.float64)
    return tri * 0.001, np.arange(len(tri), dtype=np.int32)


def _density_of(page: str) -> float:
    """The density of the Material page that a Link or Gripper page names."""
    return si(kdb.page(page)[0]["material"].lstrip("/"), "density")


def _add_gripper(builder: newton.ModelBuilder, parent: int, xform: wp.transform) -> wp.transform:
    """The servo gripper on body parent (-1 for the world) at xform. Returns the grasp frame in world coordinates.

    z points out of the gripper and the jaws open along x. Each jaw's coordinate is its opening from closed."""
    cfg = newton.ModelBuilder.ShapeConfig(density=_density_of(GRIPPER))
    half = lambda part, axis, share=2.0: si(GRIPPER, f"{part}_size_{axis}") / share
    base_h = (half("base", "x"), half("base", "y"), half("base", "z"))
    jaw_h = (half("jaw1", "x", 4.0), half("jaw1", "y"), half("jaw1", "z"))  # a jaw is half the part's x length thick
    at = lambda x, z: wp.transform((x, 0.0, z), wp.quat_identity())
    world = builder.body_q[parent] if parent >= 0 else wp.transform_identity()
    base_xform = wp.transform_multiply(world, xform)
    base = builder.add_link(xform=base_xform, label="gripper_base")
    builder.add_shape_box(base, xform=at(0.0, base_h[2]), hx=base_h[0], hy=base_h[1], hz=base_h[2], cfg=cfg)
    builder.add_joint_fixed(parent, base, parent_xform=xform, label="gripper_mount")
    for n, side in ((1, 1.0), (2, -1.0)):
        rest = at(side * (CLOSED_GAP / 2 + jaw_h[0]), base_h[2] * 2 + jaw_h[2])
        jaw = builder.add_link(xform=wp.transform_multiply(base_xform, rest), label=f"jaw{n}")
        builder.add_shape_box(jaw, hx=jaw_h[0], hy=jaw_h[1], hz=jaw_h[2], cfg=cfg)
        builder.add_joint_prismatic(base, jaw, parent_xform=rest, axis=(side, 0.0, 0.0), label=f"JAW{n}", limit_lower=0.0,
                                    limit_upper=si(GRIPPER, "jaw_stroke"), effort_limit=si(GRIPPER, "jaw_force"),
                                    velocity_limit=si(GRIPPER, "jaw_speed"))
    return wp.transform_multiply(base_xform, at(0.0, base_h[2] * 2 + jaw_h[2]))  # midway along the jaws


def _add_motors(builder: newton.ModelBuilder, bodies: list[int], frames: list[np.ndarray]) -> None:
    """Each motor whose page names its mount, as a box on that link: frame_size x frame_size x envelope_length, at the
    density the link page derives so density x volume is the motor's body_mass. The manual says which link a motor is
    bolted to but not where on it, so the box is centred on the axis of the joint it drives (frame n-1), its length
    along that axis. It carries mass only: it has no collision shape, since its place is assumed (NOTES.md)."""
    for n in range(1, 7):
        page = f"motors/j{n}.md"
        try:
            mount = kdb.page(page)[0].get("mount")
        except kdb.KdbError:
            continue
        if not mount:
            continue
        label = mount.lstrip("/").removeprefix("links/").removesuffix(".md")
        i = LINKS.index(label)
        cfg = newton.ModelBuilder.ShapeConfig(density=si(f"links/{label}.md", f"j{n}_motor_density"),
                                              has_shape_collision=False, has_particle_collision=False)
        at = np.linalg.inv(frames[i]) @ frames[n - 1]  # joint n's axis frame in the mount link's frame, at q = 0
        builder.add_shape_box(bodies[i], xform=_transform(at), hx=si(page, "frame_size") / 2, hy=si(page, "frame_size") / 2,
                              hz=si(page, "envelope_length") / 2, cfg=cfg, label=f"j{n}_motor")


def build(builder: newton.ModelBuilder) -> None:
    rows = [dh.row(f"joints/j{n}.md") for n in range(1, 7)]
    frames = dh.frames(rows, [0.0] * 6)  # frame n at q = 0, in the world
    bodies = []
    for n, label in enumerate(LINKS):
        body = builder.add_link(xform=_transform(frames[n]), label=label)
        vertices, indices = _stl(CAD / f"{label}.stl")
        cfg = newton.ModelBuilder.ShapeConfig(density=_density_of(f"links/{label}.md"))
        builder.add_shape_mesh(body, mesh=newton.Mesh(vertices, indices), cfg=cfg)
        bodies.append(body)
    _add_motors(builder, bodies, frames)
    builder.add_joint_fixed(-1, bodies[0], label="base_mount")  # the base is welded to the world
    for n in range(1, 7):
        page = f"joints/j{n}.md"
        turn = _rz(rows[n - 1].theta_offset)  # the joint frame: frame n-1 turned about z by the theta offset
        at_rest = np.linalg.inv(frames[n - 1]) @ frames[n]  # frame n in frame n-1 at q = 0
        builder.add_joint_revolute(bodies[n - 1], bodies[n], parent_xform=_transform(turn),
                                   child_xform=_transform(np.linalg.inv(at_rest) @ turn), axis=(0.0, 0.0, 1.0),
                                   label=f"J{n}", limit_lower=si(page, "lower_limit"), limit_upper=si(page, "upper_limit"),
                                   effort_limit=si(page, "effort_limit"), velocity_limit=si(page, "velocity_limit"))
    _add_gripper(builder, bodies[6], wp.transform_identity())  # at link 6's frame, z along its axis
    builder.add_articulation(list(range(builder.joint_count)))


def build_gripper(builder: newton.ModelBuilder) -> wp.transform:
    grasp = _add_gripper(builder, -1, wp.transform_identity())
    builder.add_articulation(list(range(builder.joint_count)))
    return grasp
