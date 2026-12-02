"""Watch the installed skills: record chained pick-then-place episodes and render them to a video.

    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --video media/chain.mp4 --gif media/chain.gif
    TWIN_IMAGE=ar4-train scripts/run-gpu.sh python -m pickplace.watch --failures --video media/pick-failures.mp4

The chain is run exactly as pickplace/chain.py runs it (the executor's handover rules), on --scan worlds drawn from --seed,
and every body's pose is recorded at every control step. Four of those worlds are then played back into a separate
four-world model and rendered headless with Newton's ViewerGL, one camera per world, tiled 2 x 2, at the control rate
(50 frames per second). Recording first and rendering afterwards matters: GPU contacts are not deterministic, so a failure
seen in one run is not guaranteed to happen again when the same world is re-run.

By default the first four worlds are shown. With --failures, four worlds where pick dropped the cube after lifting it or
ejected it beyond 1 m are shown instead. Each tile is labeled with its world, the phase (pick, place), the outcome and the
time in the current skill.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pyglet

pyglet.options["headless"] = True            # EGL, no X display; set before anything imports pyglet.gl

import numpy as np                           # noqa: E402
import torch                                 # noqa: E402
import warp as wp                            # noqa: E402
from PIL import Image, ImageDraw             # noqa: E402

from twin_tools.task import TABLE_Z          # noqa: E402

from . import predicates as P                # noqa: E402
from .chain import evaluate_chain            # noqa: E402
from .env import DT, LIFT_HEIGHT, PickEnv    # noqa: E402
from .sim import BODIES, Sim                 # noqa: E402
from .train import skill_policy              # noqa: E402

SPACING = 4.0                                 # m between the played-back worlds, so a camera sees only its own
CAMERA = (0.85, -0.78, 0.62)                  # m: front right, above the table, far enough back for the raised arm
LOOK_AT = (0.20, 0.05, 0.14)                  # m: between the arm's base, the cube's area and the box
REASONS = {2: "timed out", 3: "cube out of range", 4: "non-finite", 5: "precondition refused"}   # executor.py's codes


class Recorder:
    """Every world's body poses at every control step, with its phase, outcome and pick events."""

    def __init__(self, env: PickEnv):
        self.env, n = env, env.num_envs
        self.poses, self.phase, self.outcome, self.reason = [], [], [], []
        self.lifted = torch.zeros(n, dtype=torch.bool, device=env.device)      # held and lifted during pick
        self.dropped = torch.zeros(n, dtype=torch.bool, device=env.device)     # lost it after that, still in pick
        self.ejected = torch.zeros(n, dtype=torch.bool, device=env.device)     # cube beyond 1 m during pick

    def __call__(self, phase, outcome, reason, pred, v):
        n = self.env.num_envs
        self.poses.append(self.env.sim.body_q.view(n, BODIES, 7).cpu().clone())
        self.phase.append(phase.cpu().clone())
        self.outcome.append(outcome.cpu().clone())
        self.reason.append(reason.cpu().clone())
        in_pick = phase == 0
        height = P.lowest_point(v["cube_pos"], P.quat_to_matrix(v["cube_quat"])) - TABLE_Z
        self.dropped |= in_pick & self.lifted & ~pred["holding"] & (height <= 0.01)
        self.lifted |= in_pick & pred["holding"] & (height > LIFT_HEIGHT)
        self.ejected |= in_pick & (v["cube_pos"].norm(dim=-1) > 1.0)


def choose(rec: Recorder, failures: bool, successes: bool = False, count: int = 4) -> list[int]:
    outcome = rec.outcome[-1]
    if successes:
        want = (outcome == 1).nonzero().flatten().tolist()
        if len(want) < count:
            print(f"only {len(want)} chained successes among {len(outcome)}; use a larger --scan")
        return want[:count]
    if not failures:
        return list(range(count))
    pick_failed = (outcome >= 2) & (rec.phase[-1] == 0)            # executor.py's codes: 2 and up are stops
    want = (pick_failed & (rec.dropped.cpu() | rec.ejected.cpu())).nonzero().flatten().tolist()
    if len(want) < count:
        print(f"only {len(want)} drop or ejection worlds among {len(outcome)}; use a larger --scan")
    return want[:count]


def look(cam, target):
    d = np.asarray(target) - np.asarray(cam)
    return math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))), math.degrees(math.atan2(d[1], d[0]))


def label(rec: Recorder, world: int, t: int) -> tuple[str, tuple[int, int, int]]:
    phase, outcome, reason = int(rec.phase[t][world]), int(rec.outcome[t][world]), int(rec.reason[t][world])
    while outcome != 0 and t > 0 and int(rec.outcome[t - 1][world]) != 0:   # a finished world's clock stops at its outcome
        t -= 1
    since = t
    while since > 0 and int(rec.phase[since - 1][world]) == phase:
        since -= 1
    secs = (t - since + 1) * DT
    if outcome == 1:
        return f"world {world}  SUCCESS: cube placed  ({secs:.2f} s in place)", (120, 255, 120)
    if outcome >= 2:
        extra = "  (dropped after lifting)" if bool(rec.dropped[world]) else "  (ejected)" if bool(rec.ejected[world]) else ""
        what = ("pick " if phase == 0 else "place ") + REASONS.get(reason, "?") if reason == 2 else REASONS.get(reason, "?")
        return f"world {world}  FAILURE: {what}{extra}", (255, 110, 110)
    return f"world {world}  {'pick' if phase == 0 else 'place (after the handover)'}  {secs:.2f} s", (255, 255, 255)


def render(rec: Recorder, worlds: list[int], tile: tuple[int, int], every: int = 1):
    """Frames (H, W, 3) uint8, the chosen worlds tiled 2 x 2, one per recorded step (or every `every` steps). Make one
    ViewerGL per process: a second one renders black in the headless EGL setup used here."""
    from newton.viewer import ViewerGL

    puppet = Sim(4, capture=False)                                    # a model to play the recorded poses into
    viewer = ViewerGL(headless=True, width=tile[0], height=tile[1])
    viewer.set_model(puppet.model)
    viewer.set_world_offsets((SPACING, SPACING, 0.0))
    offsets = viewer.world_offsets.numpy() if hasattr(viewer.world_offsets, "numpy") else np.asarray(viewer.world_offsets)
    pitch, yaw = look(CAMERA, LOOK_AT)
    body_q = puppet.body_q.view(4, BODIES, 7)
    last = len(rec.poses) - 1
    for t in range(0, last + 1, every):
        for slot, w in enumerate(worlds):
            body_q[slot] = rec.poses[t][w].to(puppet.device)
        frame = Image.new("RGB", (2 * tile[0], 2 * tile[1]))
        for slot, w in enumerate(worlds):
            cam = np.asarray(CAMERA) + offsets[slot]                   # the same view of each world, at its offset
            viewer.set_camera(wp.vec3(*cam), pitch=pitch, yaw=yaw)
            viewer.begin_frame(t * DT)
            viewer.log_state(puppet.states[0])
            viewer.end_frame()
            img = Image.fromarray(viewer.get_frame().numpy())
            text, colour = label(rec, w, t)
            draw = ImageDraw.Draw(img)
            draw.rectangle((0, 0, tile[0], 16), fill=(0, 0, 0))
            draw.text((4, 3), text, fill=colour)
            frame.paste(img, ((slot % 2) * tile[0], (slot // 2) * tile[1]))
        yield np.asarray(frame)
    viewer.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pick", type=Path, default=Path("skills/pick.pt"))
    p.add_argument("--place", type=Path, default=Path("skills/place.pt"))
    p.add_argument("--seed", type=int, default=54321)
    p.add_argument("--failures", action="store_true", help="show worlds where pick dropped or ejected the cube")
    p.add_argument("--successes", action="store_true", help="show four chained successes (selected: say so where it is shown)")
    p.add_argument("--scan", type=int, default=None, help="worlds to run before choosing (default: 4, or 128 with --failures "
                                                          "or --successes)")
    p.add_argument("--video", type=Path, help="an MP4 at 50 frames per second")
    p.add_argument("--gif", type=Path, help="a small GIF for a write-up: every third step, --gif-width wide")
    p.add_argument("--tile", default="480x360", help="each world's view, WxH")
    p.add_argument("--gif-width", type=int, default=400, help="the GIF's width in pixels (the whole 2 x 2 grid)")
    args = p.parse_args(argv)
    if not (args.video or args.gif):
        p.error("give --video and/or --gif")
    scan = args.scan or (128 if args.failures or args.successes else 4)
    env = PickEnv(scan, seed=args.seed)
    rec = Recorder(env)
    result = evaluate_chain(skill_policy(args.pick), skill_policy(args.place), env, scan, args.seed, on_step=rec)
    print(f"ran {scan} worlds: chained {result['chained']:.3f}, pick {result['pick']:.3f}; {len(rec.poses)} steps recorded", flush=True)
    worlds = choose(rec, args.failures, args.successes)
    if not worlds:
        return 1
    while len(worlds) < 4:                                            # fill the grid by repeating the last world
        worlds.append(worlds[-1])
    print("showing worlds", worlds, flush=True)
    w, h = (int(v) for v in args.tile.split("x"))
    import imageio.v2 as imageio

    hold = round(1 / DT)                                              # the last frame stays up for a second
    gif_size = (args.gif_width, round(args.gif_width * h / w))        # the 2 x 2 grid, scaled down
    gif_frames = []
    out = None
    if args.video:
        args.video.parent.mkdir(parents=True, exist_ok=True)
        out = imageio.get_writer(args.video, fps=round(1 / DT), codec="libx264", quality=7, macro_block_size=8)
    frame = None
    for i, frame in enumerate(render(rec, worlds, (w, h))):           # one viewer for both outputs
        if out is not None:
            out.append_data(frame)
        if args.gif and i % 3 == 0:
            gif_frames.append(Image.fromarray(frame).resize(gif_size))
    if out is not None:
        for _ in range(hold):
            out.append_data(frame)
        out.close()
        print("wrote", args.video, flush=True)
    if args.gif:
        args.gif.parent.mkdir(parents=True, exist_ok=True)
        gif_frames += [Image.fromarray(frame).resize(gif_size)] * (hold // 3)
        gif_frames[0].save(args.gif, save_all=True, append_images=gif_frames[1:], duration=int(1000 * 3 * DT), loop=0,
                           optimize=True)
        print("wrote", args.gif, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
