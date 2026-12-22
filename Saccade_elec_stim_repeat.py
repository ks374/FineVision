"""Repeat Intan saccade task for one 32-contact port, with red error feedback."""

import argparse
import json

from IntanStim import channel_list
from Saccade_Elec_stim_Eyelink_Intan import DEFAULTS as INTAN_DEFAULTS, ROOT, launch
from Saccade_Elec_stim_Eyelink_Intan import make_session_plan as make_intan_plan


TASK_NAME = "Saccade_elec_stim_repeat"
PLAN_PROTOCOL = "single_intan_port_three_repeats_v2"
DEFAULTS = {**INTAN_DEFAULTS, "Intan channels": "", "Negative control hold (ms)": 600.0}
CHANNEL_ERROR = "Select the electrode's full Intan port (A-000:A-031, B-000:B-031, C-000:C-031 or D-000:D-031)."


def make_session_plan(parameters):
    try:
        channels = channel_list(parameters["Intan channels"])
    except ValueError as exc:
        raise ValueError(CHANNEL_ERROR) from exc
    port = channels[0][0]
    if channels != [f"{port}-{index:03d}" for index in range(32)]:
        raise ValueError(CHANNEL_ERROR)
    return make_intan_plan(parameters, repeats=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mouse", action="store_true",
                        help="Mouse rehearsal, no electrical stimulation or water")
    parser.add_argument("--preview", choices=list("ABCD"), metavar="PORT",
                        help="Save a 370-condition example for port A, B, C or D without starting a task")
    args = parser.parse_args()
    if args.preview:
        parameters = {**DEFAULTS, "Intan channels": f"{args.preview}-000:{args.preview}-031"}
        path = ROOT / "Saccade_Elec_plan_preview_repeat.json"
        path.write_text(json.dumps(make_session_plan(parameters), indent=2), encoding="utf-8")
        print(path)
    else:
        launch(args, task_name=TASK_NAME, default_params=DEFAULTS,
               plan_builder=make_session_plan, plan_protocol=PLAN_PROTOCOL)


if __name__ == "__main__":
    main()
