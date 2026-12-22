"""Run one brightness-matching block for a single target point."""
import argparse
import json
from math import isfinite
from pathlib import Path
import random
from threading import Condition, Thread
import time
from uuid import uuid4

from .core import Model, Session, atomic_json
from .task import Abort, run


MOUSE_CONFIG = {
    "size_px": [800, 600], "left_xy": [-180, 0], "right_xy": [180, 0],
    "fix_radius_px": 45, "choice_radius_px": 65,
}


class Telemetry:
    def __init__(self, path):
        self.path = path
        self.last = 0
        self.pending = None
        self.closed = False
        self.ready = Condition()
        if path:
            path.touch(exist_ok=False)
            self.worker = Thread(target=self.write_latest, daemon=True)
            self.worker.start()

    def send(self, session, phase, sample=None, layout=None, force=False):
        current = time.perf_counter()
        if not self.path or (not force and current - self.last < 0.1):
            return
        self.last = current
        state = session.public()
        state["rounds"] = list(state["rounds"])
        state["phase"] = phase
        if layout:
            state["layout"] = vars(layout)
        state["gaze"] = [sample.x, sample.y] if sample else None
        with self.ready:
            self.pending = state
            self.ready.notify()

    def write_latest(self):
        while True:
            with self.ready:
                self.ready.wait_for(lambda: self.pending is not None or self.closed)
                state, self.pending = self.pending, None
            if state is None:
                return
            try:
                atomic_json(self.path, state)
            except OSError:
                # A busy or unavailable preview file never interrupts the task.
                pass

    def close(self):
        if self.path:
            with self.ready:
                self.closed = True
                self.ready.notify()
            self.worker.join(timeout=1)


def simulate(session, rng, telemetry, pace):
    # The simulated observer is independent of the model used for inference.
    observer = Model.simulation()
    while (trial := session.begin()) is not None:
        telemetry.send(session, "SIMULATED CHOICE", force=True)
        time.sleep(pace)
        likelihood = observer.probability(session.hidden, trial.reference, trial.test_side)
        opposite = "R" if trial.test_side == "L" else "L"
        choice = trial.test_side if rng.random() < likelihood else opposite
        session.finish("choice", choice)
        telemetry.send(session, "RESULT", force=True)
        print(f"{trial.number} ref={trial.reference} choice={choice} "
              f"gain={trial.gains[trial.reference]:.3f} bits", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("sim", "mouse", "real"), default="sim")
    parser.add_argument("--scope")
    parser.add_argument("--point", default="P1")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--output", type=Path, default=Path("brightness_runs"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--rig", help="module:factory for real mode")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--monitor-file", type=Path, help="Local operator preview JSON path")
    parser.add_argument("--pace", type=float, default=0.0, help="Simulation seconds per round")
    parser.add_argument("--fix-hold", type=float, default=0.30)
    parser.add_argument("--fix-timeout", type=float, default=4.0)
    parser.add_argument("--choice-hold", type=float, default=0.20)
    parser.add_argument("--choice-timeout", type=float, default=3.0)
    parser.add_argument("--max-gap", type=float, default=0.075)
    parser.add_argument("--iti", type=float, default=0.40)
    args = parser.parse_args()
    if args.mode == "real" and (not all((args.rig, args.config, args.model, args.scope))
                                or args.seed is not None):
        parser.error("Real mode requires --rig, --config, --model and --scope, with no --seed")
    args.scope = args.scope or "demo"
    intervals = (args.pace, args.fix_hold, args.fix_timeout, args.choice_hold,
                 args.choice_timeout, args.max_gap, args.iti)
    if (not all(isfinite(x) and x >= 0 for x in intervals)
            or not 0 < args.fix_hold < args.fix_timeout
            or not 0 < args.choice_hold < args.choice_timeout or args.max_gap <= 0):
        parser.error("Invalid timing")
    try:
        if args.monitor_file and (not args.monitor_file.parent.is_dir()
                                  or args.monitor_file.exists()):
            raise ValueError("Use a new monitor file in an existing directory")
        if args.monitor_file and args.monitor_file.resolve() in {
            p.resolve() for p in (args.model, args.config) if p
        }:
            raise ValueError("Monitor file must be separate from model and configuration")
        config = (json.loads(args.config.read_text(encoding="utf-8-sig"))
                  if args.config else MOUSE_CONFIG)
        model = (Model.from_json(json.loads(args.model.read_text(encoding="utf-8-sig")))
                 if args.model else Model.simulation())
        if args.model and (model.scope, model.point) != (args.scope, args.point):
            raise ValueError("Model scope and point must match the requested run")
        if args.mode == "real" and model.training_modes != ("real",):
            raise ValueError("Real mode requires a snapshot trained only on real observations")
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.error(str(exc))

    folder = args.output / f"run-{uuid4().hex}"
    folder.mkdir(parents=True)
    protocol = {key: getattr(args, key) for key in (
        "seed", "rig", "fix_hold", "fix_timeout", "choice_hold",
        "choice_timeout", "max_gap", "iti", "pace",
    )}
    if args.mode != "sim":
        protocol["display_and_rig"] = config
    rng = random.SystemRandom() if args.seed is None else random.Random(args.seed)
    session = Session(folder, model, args.mode, args.scope, args.point, rng, protocol)
    print(f"Session log: {folder / 'session.json'}", flush=True)
    telemetry = Telemetry(args.monitor_file)
    try:
        if args.mode == "sim":
            simulate(session, rng, telemetry, args.pace)
        else:
            run(session, args, config, telemetry)
    except (Abort, KeyboardInterrupt):
        session.stop("aborted")
        return 130
    except Exception:
        session.stop("error")
        raise
    finally:
        telemetry.send(session, session.status.upper(), force=True)
        telemetry.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
