"""Repeat task with independent X/Y translations and screen-centered red error feedback."""
import argparse
import json
import math
import random

import Saccade_elec_stim_repeat as repeat
from Saccade_Elec_stim_Eyelink_Intan import ROOT, launch

JITTER_DEG = 2.0
TASK_NAME = "Saccade_elec_stim_repeat_vortex"


def make_session_plan(p):
    plan = repeat.make_session_plan(p)
    for axis, dimension in (("x", "Width"), ("y", "Height")):
        center = p[f"Fixation Position {axis.upper()} (deg)"]
        screen = p[f"Subject Monitor {dimension} (cm)"]
        limit = math.degrees(math.atan(screen / (2 * p["Viewing Distance (cm)"]))) if p["Viewing Distance (cm)"] > 0 else 0
        fix_extent = abs(center) + p["Fixation Point Radius (deg)"]
        target_extent = max(abs(center + p[f"RF {axis}_{edge} (deg)"]) for edge in ("min", "max"))
        extent = max(fix_extent, target_extent + p["Target diameter (deg)"] / 2)
        if extent + JITTER_DEG >= limit:
            raise ValueError(f"Allow 2 deg of jitter on the {axis} axis. Adjust the fixation or RF bounds so both points fit within +/-{limit:.2f} deg.")
    return plan


def position_attempt(task, p):
    rng = random.Random(f"vortex-v1/{int(p['Random seed'])}/{task.attempt}")
    dx, dy = rng.uniform(-JITTER_DEG, JITTER_DEG), rng.uniform(-JITTER_DEG, JITTER_DEG)
    task.fix_x_deg = p["Fixation Position X (deg)"] + dx
    task.fix_y_deg = p["Fixation Position Y (deg)"] + dy
    task.fix_x_px = task._to_x_pixels(task.fix_x_deg)
    task.fix_y_px = task._to_y_pixels(task.fix_y_deg)
    task.fix_sub.pos = (task.fix_x_px, task.fix_y_px)
    task.fix_ctl.pos = (task.fix_x_px * task.scale_x, task.fix_y_px * task.scale_y)
    task.fix_window_ctl.pos = task.fix_ctl.pos
    return dict(position_jitter_deg=[dx, dy], fixation_reference_deg=[task.fix_x_deg, task.fix_y_deg])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mouse", action="store_true", help="Mouse rehearsal without stimulation or water")
    parser.add_argument("--preview", choices=list("ABCD"), metavar="PORT", help="Preview the initial schedule, assuming no retries")
    args = parser.parse_args()
    if args.preview:
        p = {**repeat.DEFAULTS, "Intan channels": f"{args.preview}-000:{args.preview}-031"}
        path = ROOT / "Saccade_Elec_plan_preview_repeat_vortex.json"
        path.write_text(json.dumps(make_session_plan(p), indent=2), encoding="utf-8")
        print(path)
    else:
        launch(args, task_name=TASK_NAME, default_params=repeat.DEFAULTS,
               plan_builder=make_session_plan, plan_protocol="single_intan_port_three_repeats_vortex_v2",
               position_attempt=position_attempt)


if __name__ == "__main__":
    main()
