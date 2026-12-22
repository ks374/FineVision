"""Reuse FineVision's calibrated EyeLink runtime and Arduino reward protocol."""
from contextlib import ExitStack
import json
from math import isfinite
from pathlib import Path
import time

from .core import SIDES, Sample
from .eyelink import CalibratedPairRig


class FineVisionRig(CalibratedPairRig):
    def __init__(self, win, layout, config, output, *, scope, point):
        super().__init__(win, layout, config, output, scope=scope, point=point)
        self.site = config["finevision"]
        self.settings_path = Path(self.site["eyelink_settings_path"])
        if not self.settings_path.is_absolute():
            raise ValueError("FineVision EyeLink settings must use an absolute path")
        self.settings = json.loads(self.settings_path.read_text(encoding="utf-8"))
        self.sample_source = self.settings.get("sample_source", "href").lower()
        if not self.settings.get("host_ip") or self.settings.get("active_eye", "right") != "right":
            raise ValueError("Use the lab EyeLink Host and FineVision's calibrated right eye")
        if self.sample_source == "gaze":
            required = {"viewing_distance_cm", "monitor_width_cm", "monitor_height_cm",
                        "max_eccentricity_deg", "fixation_point_radius_deg"}
            calibration = self.site.get("native_calibration", {})
            if not required <= calibration.keys() or not all(
                isfinite(calibration[key]) and calibration[key] > 0 for key in required
            ):
                raise ValueError("Native GAZE requires calibrated screen and target geometry")
            self.calibration = {key: calibration[key] for key in required}
        elif self.sample_source in {"href", "raw"}:
            calibration_file = self.settings_path.parent / self.settings.get(
                "calibration_file", "eyelink_default_setting.json")
            if not calibration_file.is_file():
                raise ValueError("RAW/HREF requires an existing FineVision calibration file")
        else:
            raise ValueError("Unsupported FineVision sample source")
        self.reward_config = self.site.get("reward")
        if self.reward_config is not None:
            duration = self.reward_config["duration_ms"]
            speed = self.reward_config["speed"]
            if (self.reward_config["policy"] != "valid_choice"
                    or not self.reward_config["port"]
                    or type(duration) is not int or not 1 <= duration <= 65535
                    or type(speed) is not int or not 1 <= speed <= 255):
                raise ValueError("Set the validated pump port, duration, speed and policy")
        self.runtime = None
        self.arduino = None
        self.active_round = None
        self.choice_on = False
        self.resources = ExitStack()

    def __enter__(self):
        from eyetracker import create_tracker_runtime

        with ExitStack() as startup:
            self.runtime = create_tracker_runtime(
                "eyelink", is_simulating=False, session_id=self.output.name,
                save_dir=str(self.output), session_t0=time.perf_counter(),
                screen_size=self.layout.size, eyelink_settings_path=str(self.settings_path),
            )
            startup.callback(self.runtime.close)
            if self.sample_source == "gaze":
                from psychopy import event

                if not self.runtime.recalibrate(
                    self.win, **self.calibration,
                    background_color=self.config.get("background_rgb", [-1, -1, -1]),
                    arduino=None, reward_mode="off",
                ):
                    raise RuntimeError("FineVision native EyeLink calibration did not complete")
                event.clearEvents()
            if self.reward_config is not None:
                from FineVision_Util import ArduinoController

                self.arduino = ArduinoController()
                startup.callback(self.arduino.close)
                conn = self.arduino.conn
                if (conn is None or not conn.is_open
                        or conn.port.casefold() != self.reward_config["port"].casefold()):
                    raise RuntimeError("FineVision did not connect to the specified reward Arduino")
                startup.callback(self.end_active_round)
            self.resources = startup.pop_all()
        return self

    def __exit__(self, *error):
        self.resources.close()

    def sample(self):
        if not self.runtime.is_running:
            raise RuntimeError("FineVision EyeLink recording stopped")
        gaze = self.runtime.gaze_source.get_latest_cal()
        if not gaze or not gaze.get("valid"):
            return None
        t, x, y = (gaze[key] for key in ("timestamp", "x", "y"))
        width, height = self.layout.size
        if (all(isfinite(v) for v in (t, x, y)) and abs(x) <= width / 2
                and abs(y) <= height / 2):
            return Sample(t, x, y)
        return None

    def marker(self, message):
        self.runtime.send_event(message)
        if self.arduino is None:
            return
        _, number, event, *values = message.split()
        if event == "FIX_ON":
            self.active_round = number
            self.choice_on = False
            self.arduino.trial_start()
        elif event == "CHOICE_ON":
            self.choice_on = True
        elif event == "END":
            if values[0] in SIDES:
                self.arduino.trial_success()
            elif self.choice_on:
                self.arduino.trial_break()
            else:
                self.arduino.trial_nofix()
            self.end_active_round()

    def end_active_round(self):
        if self.active_round is not None:
            self.active_round = None
            self.arduino.trial_end()

    def reward(self, trial, choice):
        if self.arduino is not None:
            duration = self.reward_config["duration_ms"]
            self.runtime.send_event(f"BRIGHT {trial.number} REWARD_COMMAND_MS {duration}")
            self.arduino.reward(duration, self.reward_config["speed"])
