"""High-current saccade electrical stimulation test for 6 selected channels (VT 97-102).

Protocol summary:
- Channels: VT_Measure_ID 97-102 mapped via vt.xlsx to Intan RHS native channels
  (D-011, C-016, D-020, C-015, D-010, C-017).
- Currents: For each channel, 5 evenly spaced integer currents from 10 uA to
  (Current_at_Emc600mV_uA + 20 uA) inclusive (half-up rounding), sourced from
  E:\\vt_4\\VT_channel_summary.csv.
- Repeats: 6 repeats per (channel, current) -> 180 electrical stimulation trials.
- Controls: 10 initial positive precontrols, then 1 control after every 4 stim
  trials (45 interleaved controls: 15 positive, 30 negative; 1:2 ratio).
- Total planned conditions: 235 (10 precontrol + 180 stim + 45 interleaved control).
"""

import argparse
import json
import math
import random

from IntanStim import channel_list
import Saccade_Elec_stim_Eyelink_Intan as intan_task
from Saccade_Elec_stim_Eyelink_Intan import DEFAULTS as INTAN_DEFAULTS, ROOT, bounds, launch


TASK_NAME = "Saccade_elec_stim_20261211_High_cur_test"
PLAN_PROTOCOL = "high_cur_6ch_5levels_6repeats_ctrl1to2_v1"

MIN_CURRENT_UA = 10
SAFETY_MARGIN_UA = 20
CURRENT_LEVELS = 5
REPEATS_PER_CURRENT = 6
PRECONTROL_COUNT = 10
STIM_PER_CONTROL = 4
POSITIVE_CONTROL_RATIO = 1
NEGATIVE_CONTROL_RATIO = 2


def round_half_up(value):
    return int(math.floor(value + 0.5))


def evenly_spaced_currents(min_uA, max_uA, count=CURRENT_LEVELS):
    if count < 2:
        raise ValueError("count must be at least 2.")
    if max_uA <= min_uA:
        raise ValueError("max_uA must be greater than min_uA.")
    step = (max_uA - min_uA) / (count - 1)
    return [round_half_up(min_uA + i * step) for i in range(count)]


def intan_hw_index(channel):
    """Map RHX native channel (A-000..D-031) to legacy 0..127 hw index."""
    port, index_text = channel.split("-")
    port_index = "ABCD".index(port)
    index = int(index_text)
    if not 0 <= index < 32:
        raise ValueError(f"Expected 32-channel RHS port index (0..31), got {channel}.")
    return port_index * 32 + index


# Verified against E:\vt_4\VT_channel_summary.csv and
# D:\chenghang\project_33_shanghaipostdoc\组会汇报\shared\20261028_channelmaporganization\My_Result\vt.xlsx
_RAW_CHANNEL_TABLE = (
    # (vt_measure_id, vt_folder, gold_finger_id, intan_channel, emc600mV_uA)
    (97, "P1_97", 65, "D-011", 39),
    (98, "P1_98", 128, "C-016", 56),
    (99, "P1_99", 67, "D-020", 38),
    (100, "P1_100", 126, "C-015", 60),
    (101, "P1_101", 69, "D-010", 28),
    (102, "P1_102", 124, "C-017", 59),
)

CHANNEL_SPECS = tuple(
    dict(
        vt_measure_id=vt_id,
        vt_folder=vt_folder,
        gold_finger_id=gf_id,
        intan_channel=intan_ch,
        hw=intan_hw_index(intan_ch),
        ntrode=intan_hw_index(intan_ch) + 1,
        emc600mV_uA=emc_uA,
        max_stim_uA=emc_uA + SAFETY_MARGIN_UA,
        currents_uA=tuple(evenly_spaced_currents(MIN_CURRENT_UA, emc_uA + SAFETY_MARGIN_UA)),
    )
    for vt_id, vt_folder, gf_id, intan_ch, emc_uA in _RAW_CHANNEL_TABLE
)

EXPECTED_CHANNELS = tuple(spec["intan_channel"] for spec in CHANNEL_SPECS)
EXPECTED_CHANNELS_STR = ",".join(EXPECTED_CHANNELS)
CHANNEL_ERROR = (
    f"Intan channels must contain exactly these 6 channels: {EXPECTED_CHANNELS_STR}."
)

# Defaults aligned with 2026-12-02 Saccade_elec_stim_repeat settings (fixed fixation).
DEFAULTS = {
    **INTAN_DEFAULTS,
    "Subject ID": "Monkey_H18",
    "Simulate stimulation": False,
    "Random seed": 20261211,
    "RF x_min (deg)": 0.0,
    "RF x_max (deg)": 18.0,
    "RF y_min (deg)": -18.0,
    "RF y_max (deg)": 0.0,
    "Control calibrated level": 150,
    "Target diameter (deg)": 0.1,
    "Wait Time (s)": 5.0,
    "Fixation Position X (deg)": -3.0,
    "Fixation Position Y (deg)": 5.0,
    "Fixation Point Radius (deg)": 0.04,
    "Fix Window Radius (deg)": 2.5,
    "Fixation Duration Min (ms)": 300.0,
    "Fixation Duration Max (ms)": 800.0,
    "Gap Duration (ms)": 100.0,
    "Control window radius (deg)": 3.0,
    "Control hold (ms)": 1.0,
    "Saccade threshold (deg)": 0.75,
    "Negative control hold (ms)": 400.0,
    "Response after stim (ms)": 300.0,
    "Reward electrical nofix_2": True,
    "Reward Length (s)": 0.5,
    "ITI (s)": 2.5,
    "Timeout (s)": 0.5,
    "Viewing Distance (cm)": 60.0,
    "Subject Monitor Width (cm)": 54.0,
    "Subject Monitor Height (cm)": 30.0,
    "Intan address": "tcp://127.0.0.1:5000",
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
        raise ValueError("Interleaved control count must divide cleanly into the 1:2 positive:negative ratio.")

    positive_count = control_count * POSITIVE_CONTROL_RATIO // ratio_sum
    negative_count = control_count - positive_count

    control_kinds = ["control"] * positive_count + ["negative_control"] * negative_count
    rng.shuffle(control_kinds)

    # 5 x 3 stratified jittered grid across the RF rectangle for the 15 positive controls.
    grid_cols, grid_rows = 5, 3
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
        help="Save the 235-condition schedule preview JSON without starting the task",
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
