import json
from types import SimpleNamespace
import pytest
from MovingBarEyeLink import session_eyelink_raw_settings, verify_loaded_calibration

@pytest.mark.parametrize("source", ["raw", "GAZE", "href"])
def test_snapshot_and_loaded_coefficients(tmp_path, source):
    coefficients = dict(ox=1, oy=2, gx=3, gy=4, gxy=0.5, gyx=-0.25)
    raw = tmp_path / "eyelink_raw_pupil_setting.json"
    raw.write_text(json.dumps(dict(default_right_cal=coefficients)))
    settings = tmp_path / "eyelink_setting.json"
    settings.write_text(json.dumps(dict(sample_source=source, active_eye="left", calibration_file=raw.name if source == "raw" else "missing_gaze.json")))
    before = settings.read_bytes()
    out = tmp_path / "session"
    out.mkdir()
    result = session_eyelink_raw_settings(settings, out / "settings.json")
    config = json.loads(open(result).read())
    assert config["sample_source"] == "raw" and config["active_eye"] == "right"
    assert settings.read_bytes() == before
    assert open(config["calibration_file"]).read() == raw.read_text()
    backend = SimpleNamespace(sample_source="raw", active_eye="right", calibration_file=config["calibration_file"], get_calibration_right=lambda: coefficients.copy())
    verify_loaded_calibration(backend, out)
    coefficients["gx"] = 99
    with pytest.raises(RuntimeError):
        verify_loaded_calibration(backend, out)

@pytest.mark.parametrize("bad", ["missing", "nan"])
def test_invalid_calibration_stops_before_connection(tmp_path, bad):
    (tmp_path / "settings.json").write_text('{"sample_source":"GAZE"}')
    if bad == "nan":
        (tmp_path / "eyelink_raw_pupil_setting.json").write_text(json.dumps(dict(default_right_cal=dict(ox=0,oy=0,gx=float("nan"),gy=1))))
    with pytest.raises((FileNotFoundError, ValueError)):
        session_eyelink_raw_settings(tmp_path / "settings.json", tmp_path / "out.json")
