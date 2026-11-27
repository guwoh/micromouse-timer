import json

import pytest

from app import preferences as prefs
from core.models import RoiBundle


@pytest.fixture(autouse=True)
def local_preferences(monkeypatch, tmp_path):
    monkeypatch.setattr(prefs, "data_root", lambda: tmp_path)


def test_roi_roundtrip_and_processing_settings_coexist(tmp_path):
    key = prefs.roi_source_key({"source_type": "ip", "ip_url": "rtsp://user:secret@camera/live"})
    other = prefs.roi_source_key({"source_type": "usb", "usb_index": 0})
    rois = RoiBundle((10, 20, 30, 5), (50, 60, 20, 20), (10, 10, 30, 10), (10, 25, 30, 10), (40, 50, 40, 40))
    prefs.save_roi_preferences(key, rois, (100, 100))
    settings = {"sample_interval_ms": 40, "goal_hold_ms": 100, "transition_timeout_ms": 900}
    prefs.save_processing_preferences(settings)
    assert prefs.load_roi_preferences(key) == (rois, (100, 100))
    assert prefs.load_roi_preferences(other) is None
    assert prefs.load_processing_preferences() == settings
    assert "secret" not in (tmp_path / "preferences.json").read_text()
    prefs.save_roi_preferences(other, rois, (100, 100))
    prefs.clear_roi_preferences(key)
    assert prefs.load_roi_preferences(key) is None
    assert prefs.load_roi_preferences(other) == (rois, (100, 100))
    assert prefs.load_processing_preferences() == settings


def test_invalid_or_corrupt_roi_is_ignored(tmp_path):
    path = tmp_path / "preferences.json"
    path.write_text("{")
    assert prefs.load_roi_preferences("test") is None
    assert prefs.load_processing_preferences() == {}
    path.write_text(json.dumps({"roi_profiles": {"test": {
        "frame_size": [100, 100],
        "rois": {"start_line": [90, 0, 20, 10], "goal_area": [10, 10, 20, 20]},
    }}, "sample_interval_ms": 30}))
    assert prefs.load_roi_preferences("test") is None
    assert prefs.load_processing_preferences() == {"sample_interval_ms": 30}
    with pytest.raises(ValueError):
        prefs.save_roi_preferences("test", RoiBundle((0, 0, 0, 10), (10, 10, 20, 20)), (100, 100))


def test_source_keys_distinguish_sources(tmp_path):
    a = prefs.roi_source_key({"source_type": "mock", "mock_video": str(tmp_path / "a.mp4")})
    b = prefs.roi_source_key({"source_type": "mock", "mock_video": str(tmp_path / "b.mp4")})
    assert a != b
    assert prefs.roi_source_key({"source_type": "usb", "usb_index": 0}) != prefs.roi_source_key({"source_type": "usb", "usb_index": 1})
