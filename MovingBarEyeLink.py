"""Moving-bar EyeLink configuration, matched to the Intan saccade task."""
import json
import math
from pathlib import Path

GAZE_PROTOCOL = "movingbar_raw_right_affine_v1"


def session_eyelink_raw_settings(source, destination):
    source, destination = Path(source), Path(destination)
    settings = json.loads(source.read_text(encoding="utf-8"))
    if settings.get("sample_source", "").lower() == "raw":
        calibration = Path(settings.get("calibration_file", "eyelink_raw_pupil_setting.json"))
    else:
        calibration = source.parent / "eyelink_raw_pupil_setting.json"
    if not calibration.is_absolute():
        calibration = source.parent / calibration
    snapshot = destination.parent / "eyelink_raw_calibration_snapshot.json"
    calibration_text = calibration.read_text(encoding="utf-8")
    coefficients = json.loads(calibration_text)["default_right_cal"]
    for key in ("ox", "oy", "gx", "gy", "gxy", "gyx"):
        value = coefficients.get(key, 0.0) if key in ("gxy", "gyx") else coefficients[key]
        if not math.isfinite(float(value)):
            raise ValueError("RAW right-eye calibration must contain finite coefficients.")
    snapshot.write_text(calibration_text, encoding="utf-8")
    settings.update(sample_source="raw", active_eye="right",
                    calibration_file=str(snapshot.resolve()),
                    notes="Moving bar: RAW right-eye pupil + FineVision affine calibration.")
    destination.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(destination.resolve())


def verify_loaded_calibration(backend, save_dir):
    if backend.sample_source != "raw" or backend.active_eye != "right":
        raise RuntimeError("Moving bar requires RAW right-eye coordinates.")
    loaded = backend.get_calibration_right()
    expected = json.loads(Path(backend.calibration_file).read_text(encoding="utf-8"))["default_right_cal"]
    if any(not math.isfinite(float(loaded[k])) or
           float(loaded[k]) != float(expected.get(k, 0.0))
           for k in ("ox", "oy", "gx", "gy", "gxy", "gyx")):
        raise RuntimeError("Loaded EyeLink RAW calibration differs from the session snapshot.")
    metadata = dict(gaze_protocol=GAZE_PROTOCOL, sample_source=backend.sample_source,
                    active_eye=backend.active_eye, calibration_file=backend.calibration_file,
                    right_eye_coefficients=loaded)
    (Path(save_dir) / "eyelink_loaded_calibration.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return metadata
