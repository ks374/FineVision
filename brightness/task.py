"""PsychoPy gaze task. Tracker and stimulus delivery enter through a rig factory."""
from dataclasses import dataclass
import importlib
from math import dist, isfinite
import time

from .core import Dwell, Sample


class Abort(Exception):
    pass


@dataclass(frozen=True)
class Layout:
    left: tuple
    right: tuple
    fix_radius: float
    choice_radius: float
    size: tuple

    @classmethod
    def from_config(cls, config, size):
        layout = cls(tuple(config["left_xy"]), tuple(config["right_xy"]),
                     float(config["fix_radius_px"]), float(config["choice_radius_px"]),
                     tuple(size))
        if (len(layout.left) != 2 or len(layout.right) != 2
                or not all(isfinite(x) for x in (*layout.left, *layout.right,
                                                   layout.fix_radius, layout.choice_radius))
                or not layout.left[0] < 0 < layout.right[0]
                or min(layout.fix_radius, layout.choice_radius) <= 0
                or dist(layout.left, layout.right) <= 2 * layout.choice_radius
                or any(dist(xy, (0, 0)) <= layout.fix_radius + layout.choice_radius
                       for xy in (layout.left, layout.right))
                or any(abs(axis) + layout.choice_radius > bound / 2
                       for xy in (layout.left, layout.right)
                       for axis, bound in zip(xy, size))
                or layout.fix_radius > min(size) / 2):
            raise ValueError("Invalid or overlapping gaze regions")
        return layout

    def region(self, sample, phase):
        point = (sample.x, sample.y)
        if phase == "FIX":
            return "FIX" if dist(point, (0, 0)) <= self.fix_radius else None
        for side, center in (("L", self.left), ("R", self.right)):
            if dist(point, center) <= self.choice_radius:
                return side
        return None


def factory(spec):
    module, name = spec.split(":", 1)
    return getattr(importlib.import_module(module), name)


class MouseRig:
    def __init__(self, win, layout, config, output, *, scope, point):
        from psychopy import event, visual
        self.mouse = event.Mouse(win=win, visible=True)
        self.patch = visual.Circle(win, radius=18, lineColor=None, colorSpace="rgb")
        self.layout = layout

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.safe_off()

    def sample(self):
        x, y = self.mouse.getPos()
        return Sample(time.perf_counter(), x, y)

    def prepare(self, trial, hidden):
        levels = [hidden, trial.reference]
        self.levels = levels if trial.test_side == "L" else levels[::-1]

    def draw_pair(self):
        for position, level in zip((self.layout.left, self.layout.right), self.levels):
            self.patch.pos = position
            self.patch.fillColor = [2 * level / 100 - 1] * 3
            self.patch.draw()

    def marker(self, message):
        pass

    def pair_on(self):
        pass

    def safe_off(self):
        pass

    def reward(self, trial, choice):
        pass


def run(session, args, config, telemetry):
    from psychopy import event, visual

    real = args.mode == "real"
    win = visual.Window(
        size=config["size_px"], fullscr=real, units="pix",
        screen=config.get("screen", 0), color=config.get("background_rgb", [-1, -1, -1]),
        monitor=config.get("monitor"), allowGUI=not real, waitBlanking=True,
    )
    try:
        size = tuple(int(axis) for axis in win.size)
        if size != tuple(config["size_px"]):
            raise RuntimeError(f"Actual stimulus window {size} differs from configured size")
        if real and tuple(win.frameBufferSize) != size:
            raise RuntimeError("Calibrate with a 1:1 window-to-framebuffer pixel mapping")
        layout = Layout.from_config(config, size)
        create = factory(args.rig) if real else MouseRig
        fix = visual.Circle(win, radius=4, fillColor="white", lineColor=None)
        with create(win, layout, config, session.folder,
                    scope=session.scope, point=session.point) as rig:
            def acquire(phase, draw, duration, timeout, trial):
                dwell = Dwell(duration, args.max_gap)
                onset = []

                def on_flip():
                    onset.append(time.perf_counter())
                    if phase == "CHOICE":
                        rig.pair_on()
                    rig.marker(f"BRIGHT {trial.number} {phase}_ON")

                draw()
                win.callOnFlip(on_flip)
                win.flip()
                # Consume a boundary sample so a cached pre-flip sample cannot start dwell.
                boundary = rig.sample()
                deadline = onset[0] + timeout
                while True:
                    if event.getKeys(keyList=["escape"]):
                        raise Abort
                    sample = rig.sample()
                    if boundary and sample and sample.timestamp <= boundary.timestamp:
                        sample = None
                    if sample and not all(isfinite(v) for v in
                                          (sample.x, sample.y, sample.timestamp)):
                        sample = None
                    region = layout.region(sample, phase) if sample else None
                    elapsed = time.perf_counter() - onset[0]
                    telemetry.send(session, phase, sample, layout)
                    if time.perf_counter() >= deadline:
                        return None, onset[0], elapsed, None
                    choice = dwell.update(sample, region)
                    if choice:
                        return choice, onset[0], elapsed, sample.timestamp
                    # PsychoPy's backend pumps window/key events on flips.
                    draw()
                    win.flip()

            while (trial := session.begin()) is not None:
                telemetry.send(session, "FIX", layout=layout, force=True)
                try:
                    fixed, start, elapsed, stamp = acquire(
                        "FIX", fix.draw, args.fix_hold, args.fix_timeout, trial)
                    timing = {"fix_on_monotonic_s": start, "fix_elapsed_s": elapsed,
                              "fix_tracker_s": stamp}
                    if fixed:
                        rig.prepare(trial, session.hidden)
                        choice, start, elapsed, stamp = acquire(
                            "CHOICE", rig.draw_pair, args.choice_hold, args.choice_timeout, trial)
                        timing.update(choice_on_monotonic_s=start, choice_elapsed_s=elapsed,
                                      choice_tracker_s=stamp)
                    else:
                        choice = None
                finally:
                    # Disable external stimulus even on Escape or a tracker/backend error.
                    try:
                        rig.safe_off()
                    finally:
                        win.flip()
                rig.marker(f"BRIGHT {trial.number} END {choice or 'NONE'}")
                outcome = "choice" if choice else ("choice_timeout" if fixed else "fixation_timeout")
                session.finish(outcome, choice, presented=bool(fixed), timing=timing)
                telemetry.send(session, "RESULT", layout=layout, force=True)
                if choice:
                    rig.reward(trial, choice)
                until = time.perf_counter() + args.iti
                while time.perf_counter() < until:
                    if event.getKeys(keyList=["escape"]):
                        raise Abort
                    win.flip()
    finally:
        win.close()
