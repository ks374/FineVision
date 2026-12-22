"""17-channel high-current saccade electrical stimulation task (2026-12-21).

Protocol summary:
- Channels (17 total, all from E:\\vt_4\\VT_channel_summary.csv, excluding previously
  tested High_cur_test C/D channels as well as D-004 and D-010, prioritized by highest
  Emc600mV safe current):
  - Port D (7, Shank_3): D-012, D-014, D-015, D-019, D-013, D-018, D-022
  - Port C (10, Shank_4): C-009, C-023, C-018, C-022, C-012, C-014, C-021, C-013, C-011, C-008
- Currents & repeats: 5 evenly spaced integer currents from 10 uA to 75 uA inclusive
  (half-up rounding: [10, 26, 43, 59, 75] uA), x 5 repeats = 425 stim trials.
- Controls: 10 initial positive precontrols, then 1 control after every 7 stim trials
  (60 interleaved controls: 30 positive, 30 negative; 1:1 ratio; last 5 stim trials
  follow the 60th control).
- Total planned conditions: 495 (10 precontrol + 425 stim + 60 interleaved control).
- Fixation / saccade timing: Classic 100 ms gap timing (matching 2026-12-16 High_cur_test:
  fixation turns OFF before a 100 ms gap, response window = nominal train + 300 ms).
- Photodiode: Same as 2026-12-15/16 (top-right corner, 120x120 px, intensity 191).
"""

import argparse
import json
import random

from IntanStim import channel_list
import Saccade_elec_stim_20261211_High_cur_test as high_cur
import Saccade_Elec_stim_Eyelink_Intan as intan_task
from Saccade_Elec_stim_Eyelink_Intan import ROOT, bounds, launch


TASK_NAME = "Saccade_elec_stim_20261221_High_cur_test"
PLAN_PROTOCOL = "high_cur_17ch_5levels_10to75uA_5repeats_ctrl1to1_gap100_v1"

MIN_CURRENT_UA = 10
MAX_CURRENT_UA = 75
CURRENT_LEVELS = 5
REPEATS_PER_CURRENT = 5
PRECONTROL_COUNT = 10
STIM_PER_CONTROL = 7
POSITIVE_CONTROL_RATIO = 1
NEGATIVE_CONTROL_RATIO = 1

FIXED_CURRENTS_UA = tuple(
    high_cur.evenly_spaced_currents(MIN_CURRENT_UA, MAX_CURRENT_UA, count=CURRENT_LEVELS)
)

# Verified against E:\vt_4\VT_channel_summary.csv and Summary.xlsx.
# Port C = Shank_4 (长外), Port D = Shank_3 (长内).
# Excluded: D-004, D-010 (explicitly forbidden), plus previously tested High_cur_test
# channels (C-010, C-015, C-016, C-017, C-019, D-011, D-016, D-017, D-020).
_RAW_CHANNEL_TABLE = (
    # (vt_measure_id, vt_folder, gold_finger_id, intan_channel, emc600mV_uA, vt_source)
    # Port D (7 channels, Shank_3)
    (115, "P1_115", 83, "D-012", 55, "vt_4"),
    (123, "P1_123", 91, "D-014", 54, "vt_4"),
    (127, "P1_127", 95, "D-015", 54, "vt_4"),
    (113, "P1_113", 81, "D-019", 51, "vt_4"),
    (119, "P1_119", 87, "D-013", 45, "vt_4"),
    (117, "P1_117", 85, "D-018", 43, "vt_4"),
    (107, "P1_107", 75, "D-022", 35, "vt_4"),
    # Port C (10 channels, Shank_4)
    (124, "P1_124", 102, "C-009", 54, "vt_4"),
    (126, "P1_126", 100, "C-023", 54, "vt_4"),
    (106, "P1_106", 120, "C-018", 51, "vt_4"),
    (122, "P1_122", 104, "C-022", 51, "vt_4"),
    (112, "P1_112", 114, "C-012", 49, "vt_4"),
    (104, "P1_104", 122, "C-014", 49, "vt_4"),
    (118, "P1_118", 108, "C-021", 47, "vt_4"),
    (108, "P1_108", 118, "C-013", 46, "vt_4"),
    (116, "P1_116", 110, "C-011", 44, "vt_4"),
    (128, "P1_128", 98, "C-008", 43, "vt_4"),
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
        max_stim_uA=MAX_CURRENT_UA,
        currents_uA=FIXED_CURRENTS_UA,
    )
    for vt_id, vt_folder, gf_id, intan_ch, safe_uA, vt_source in _RAW_CHANNEL_TABLE
)

EXPECTED_CHANNELS = tuple(spec["intan_channel"] for spec in CHANNEL_SPECS)
EXPECTED_CHANNELS_STR = ",".join(EXPECTED_CHANNELS)
CHANNEL_ERROR = (
    f"Intan channels must contain exactly these {len(EXPECTED_CHANNELS)} channels: "
    f"{EXPECTED_CHANNELS_STR}."
)

DEFAULTS = {
    **high_cur.DEFAULTS,
    "Random seed": 20261221,
    "Reward Length (s)": 0.7,
    "Intan channels": EXPECTED_CHANNELS_STR,
    "Photodiode corner": "top_right",
    "Photodiode size (px)": 120,
    "Photodiode intensity": 191,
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

    control_count = len(stim_conditions) // STIM_PER_CONTROL
    ratio_sum = POSITIVE_CONTROL_RATIO + NEGATIVE_CONTROL_RATIO
    if control_count % ratio_sum != 0:
        raise ValueError(
            "Interleaved control count must divide cleanly into the 1:1 positive:negative ratio."
        )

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
    inserted_controls = 0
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
        if idx % STIM_PER_CONTROL == 0 and inserted_controls < control_count:
            inserted_controls += 1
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
        help="Save the 495-condition schedule preview JSON without starting the task",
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
