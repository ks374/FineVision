"""12-channel high-current saccade electrical stimulation task (2026-12-16).

Protocol summary:
- Channels & currents: Same 12 channels and 5 current levels as 2026-12-15
  (Saccade_elec_stim_fixationON_repeat.py), x 7 repeats = 420 stim trials.
  - Port A (4, from E:\\vt_1_3\\VT_channel_summary.csv): A-024, A-016, A-025, A-014
  - Port B (4, from E:\\vt_1_3\\VT_channel_summary.csv): B-005, B-022, B-020, B-024
  - Port C (2, from E:\\vt_4\\VT_channel_summary.csv): C-019, C-010
  - Port D (2, from E:\\vt_4\\VT_channel_summary.csv): D-017, D-016
- Controls: 10 initial positive precontrols, then 1 control after every 7 stim trials
  (60 interleaved controls: 30 positive, 30 negative; 1:1 ratio).
- Total planned conditions: 490 (10 precontrol + 420 stim + 60 interleaved control).
- Fixation / saccade timing: Classic 2026-12-11 High_cur_test timing
  (fixation turns OFF before a 100 ms gap, response window = nominal train + 300 ms).
- Photodiode: Same as 2026-12-15 (top-right corner, 120x120 px, intensity 191).
"""

import argparse
import json

import Saccade_elec_stim_20261211_High_cur_test as high_cur
import Saccade_elec_stim_fixationON_repeat as fix_on_task
import Saccade_Elec_stim_Eyelink_Intan as intan_task
from Saccade_Elec_stim_Eyelink_Intan import ROOT, launch


TASK_NAME = "Saccade_elec_stim_20261216_High_cur_test"
PLAN_PROTOCOL = "high_cur_12ch_5levels_7repeats_ctrl1to1_gap100_v1"

CHANNEL_SPECS = fix_on_task.CHANNEL_SPECS
EXPECTED_CHANNELS = fix_on_task.EXPECTED_CHANNELS
EXPECTED_CHANNELS_STR = fix_on_task.EXPECTED_CHANNELS_STR

DEFAULTS = {
    **high_cur.DEFAULTS,
    "Random seed": 20261216,
    "Intan channels": EXPECTED_CHANNELS_STR,
    "Photodiode corner": "top_right",
    "Photodiode size (px)": 120,
    "Photodiode intensity": 191,
}


def make_session_plan(parameters):
    return fix_on_task.make_session_plan(parameters)


def _apply_waveform_metadata():
    intan_task.WAVEFORM["currents_uA"] = sorted(
        {current for spec in CHANNEL_SPECS for current in spec["currents_uA"]}
    )
    intan_task.WAVEFORM["currents_uA_by_channel"] = {
        spec["intan_channel"]: list(spec["currents_uA"]) for spec in CHANNEL_SPECS
    }
    intan_task.WAVEFORM["channel_specs"] = [
        {**spec, "currents_uA": list(spec["currents_uA"])} for spec in CHANNEL_SPECS
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mouse",
        action="store_true",
        help="Mouse rehearsal, no electrical stimulation or water",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Save the 490-condition schedule preview JSON without starting the task",
    )
    args = parser.parse_args()
    if args.preview:
        plan = make_session_plan(DEFAULTS)
        path = ROOT / f"Saccade_Elec_plan_preview_{TASK_NAME}.json"
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        print(path)
    else:
        _apply_waveform_metadata()
        launch(
            args,
            task_name=TASK_NAME,
            default_params=DEFAULTS,
            plan_builder=make_session_plan,
            plan_protocol=PLAN_PROTOCOL,
        )


if __name__ == "__main__":
    main()
