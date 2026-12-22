"""12-channel high-current saccade electrical stimulation task with fixation-ON overlap.

Protocol summary:
- Channels (12 total, avoiding previously stimulated C/D channels in High_cur_test):
  - Port A (4, from E:\\vt_1_3\\VT_channel_summary.csv): A-024, A-016, A-025, A-014
  - Port B (4, from E:\\vt_1_3\\VT_channel_summary.csv): B-005, B-022, B-020, B-024
  - Port C (2, from E:\\vt_4\\VT_channel_summary.csv): C-019, C-010
  - Port D (2, from E:\\vt_4\\VT_channel_summary.csv): D-017, D-016
- Currents & repeats: 5 evenly spaced integer currents from 10 uA to
  (Max_Safe_Current_uA + 20 uA) inclusive (half-up rounding), x 7 repeats = 420 stim trials.
- Controls: 10 initial positive precontrols, then 1 control after every 7 stim trials
  (60 interleaved controls: 30 positive, 30 negative; 1:1 ratio).
- Total planned conditions: 490 (10 precontrol + 420 stim + 60 interleaved control).
- Fixation-ON overlap: after 300-800 ms fixation, fixation stays ON for 300 ms during/after stim on;
  saccade judgment window matches that 300 ms duration based on saccade start time
  (adjustable via "Fixation on after stim (ms)").
- Electrical nofix_2 reward: 60% water when the monkey keeps fixating.
- Photodiode: top-right corner, 120x120 px (75% size), intensity 191 (75% of 255).
"""

import argparse
import json
import random

from IntanStim import channel_list
import Saccade_elec_stim_20261211_High_cur_test as high_cur
import Saccade_Elec_stim_Eyelink_Intan as intan_task
from Saccade_Elec_stim_Eyelink_Intan import ROOT, bounds, launch


TASK_NAME = "Saccade_elec_stim_fixationON_repeat"
PLAN_PROTOCOL = "high_cur_12ch_5levels_7repeats_ctrl1to1_fixationON_v1"

MIN_CURRENT_UA = 10
SAFETY_MARGIN_UA = 20
CURRENT_LEVELS = 5
REPEATS_PER_CURRENT = 7
PRECONTROL_COUNT = 10
STIM_PER_CONTROL = 7
POSITIVE_CONTROL_RATIO = 1
NEGATIVE_CONTROL_RATIO = 1

# Verified against E:\vt_1_3\VT_channel_summary.csv (Ports A, B),
# E:\vt_4\VT_channel_summary.csv (Ports C, D), and vt.xlsx.
_RAW_CHANNEL_TABLE = (
    # (vt_measure_id, vt_folder, gold_finger_id, intan_channel, max_safe_uA, vt_source)
    # Port A (4 channels)
    (67, "P1_67", 29, "A-024", 42, "vt_1_3"),
    (68, "P1_68", 30, "A-016", 34, "vt_1_3"),
    (71, "P1_71", 25, "A-025", 34, "vt_1_3"),
    (70, "P1_70", 28, "A-014", 26, "vt_1_3"),
    # Port B (4 channels)
    (8, "P1_8", 58, "B-005", 50, "vt_1_3"),
    (5, "P1_5", 59, "B-022", 42, "vt_1_3"),
    (13, "P1_13", 51, "B-020", 42, "vt_1_3"),
    (14, "P1_14", 52, "B-024", 42, "vt_1_3"),
    # Port C (2 channels, excluding C-015/C-016/C-017)
    (110, "P1_110", 116, "C-019", 88, "vt_4"),
    (120, "P1_120", 106, "C-010", 55, "vt_4"),
    # Port D (2 channels, excluding D-010/D-011/D-020)
    (121, "P1_121", 89, "D-017", 61, "vt_4"),
    (125, "P1_125", 93, "D-016", 57, "vt_4"),
)

CHANNEL_SPECS = tuple(
    dict(
        vt_measure_id=vt_id,
        vt_folder=vt_folder,
        vt_source=vt_source,
        gold_finger_id=gf_id,
        intan_channel=intan_ch,
        hw=high_cur.intan_hw_index(intan_ch),
        ntrode=high_cur.intan_hw_index(intan_ch) + 1,
        emc600mV_uA=safe_uA,
        max_stim_uA=safe_uA + SAFETY_MARGIN_UA,
        currents_uA=tuple(
            high_cur.evenly_spaced_currents(
                MIN_CURRENT_UA, safe_uA + SAFETY_MARGIN_UA, count=CURRENT_LEVELS
            )
        ),
    )
    for vt_id, vt_folder, gf_id, intan_ch, safe_uA, vt_source in _RAW_CHANNEL_TABLE
)

EXPECTED_CHANNELS = tuple(spec["intan_channel"] for spec in CHANNEL_SPECS)
EXPECTED_CHANNELS_STR = ",".join(EXPECTED_CHANNELS)
CHANNEL_ERROR = (
    f"Intan channels must contain exactly these 12 channels: {EXPECTED_CHANNELS_STR}."
)

DEFAULTS = {
    **high_cur.DEFAULTS,
    "Random seed": 20261215,
    "Fixation Duration Min (ms)": 300.0,
    "Fixation Duration Max (ms)": 800.0,
    "Gap Duration (ms)": 0.0,
    "Fixation on after stim (ms)": 300.0,
    "Negative control hold (ms)": 300.0,
    "Electrical nofix_2 reward fraction": 0.60,
    "Photodiode corner": "top_right",
    "Photodiode size (px)": 120,
    "Photodiode intensity": 191,
    "Intan channels": EXPECTED_CHANNELS_STR,
}


def make_session_plan(parameters):
    try:
        selected = channel_list(parameters["Intan channels"])
    except ValueError as exc:
        raise ValueError(CHANNEL_ERROR) from exc
    if set(selected) != set(EXPECTED_CHANNELS):
        raise ValueError(CHANNEL_ERROR)

    xmin, xmax, ymin, ymax = bounds(parameters)
    if not xmin < xmax or not ymin < ymax:
        raise ValueError("RF minima must be smaller than maxima.")

    seed = int(parameters["Random seed"])
    rng = random.Random(seed)

    def random_point():
        return [rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)]

    stim_conditions = [
        (spec, level_idx, current_uA, repeat)
        for spec in CHANNEL_SPECS
        for level_idx, current_uA in enumerate(spec["currents_uA"], 1)
        for repeat in range(1, REPEATS_PER_CURRENT + 1)
    ]
    rng.shuffle(stim_conditions)

    if len(stim_conditions) % STIM_PER_CONTROL != 0:
        raise ValueError("Stimulation trial count must be divisible by STIM_PER_CONTROL.")
    control_count = len(stim_conditions) // STIM_PER_CONTROL
    ratio_sum = POSITIVE_CONTROL_RATIO + NEGATIVE_CONTROL_RATIO
    if control_count % ratio_sum != 0:
        raise ValueError("Interleaved control count must divide cleanly into the 1:1 positive:negative ratio.")

    positive_count = control_count * POSITIVE_CONTROL_RATIO // ratio_sum
    negative_count = control_count - positive_count

    control_kinds = ["control"] * positive_count + ["negative_control"] * negative_count
    rng.shuffle(control_kinds)

    # 6 x 5 stratified jittered grid across the RF rectangle for the 30 positive controls.
    grid_cols, grid_rows = 6, 5
    if grid_cols * grid_rows != positive_count:
        raise ValueError("Positive control grid size does not match positive_count.")
    positive_targets = [
        [
            xmin + (x + rng.random()) * (xmax - xmin) / grid_cols,
            ymin + (y + rng.random()) * (ymax - ymin) / grid_rows,
        ]
        for x in range(grid_cols)
        for y in range(grid_rows)
    ]
    rng.shuffle(positive_targets)

    plan = [dict(kind="precontrol", target_deg=random_point()) for _ in range(PRECONTROL_COUNT)]
    control_iter = iter(control_kinds)
    for idx, (spec, level_idx, current_uA, repeat) in enumerate(stim_conditions, 1):
        plan.append(
            dict(
                kind="stim",
                hw=spec["hw"],
                ntrode=spec["ntrode"],
                intan_channel=spec["intan_channel"],
                vt_measure_id=spec["vt_measure_id"],
                vt_folder=spec["vt_folder"],
                vt_source=spec["vt_source"],
                gold_finger_id=spec["gold_finger_id"],
                emc600mV_uA=spec["emc600mV_uA"],
                max_stim_uA=spec["max_stim_uA"],
                current_level_index=level_idx,
                current_uA=current_uA,
                repeat=repeat,
                target_deg=random_point(),
            )
        )
        if idx % STIM_PER_CONTROL == 0:
            control_kind = next(control_iter)
            if control_kind == "control":
                plan.append(dict(kind="control", target_deg=positive_targets.pop()))
            else:
                plan.append(dict(kind="negative_control"))

    for plan_id, row in enumerate(plan, 1):
        row["plan_id"] = plan_id
    return plan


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
