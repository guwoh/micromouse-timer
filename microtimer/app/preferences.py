import hashlib
import json
import math
from dataclasses import asdict
from pathlib import Path

from app.paths import data_root, resource_root
from core.models import RoiBundle


LIMITS = {
    "sample_interval_ms": (5, 250),
    "goal_hold_ms": (0, 1000),
    "transition_timeout_ms": (100, 5000),
}
ROI_FIELDS = ("start_line", "goal_area", "start_before", "start_after", "goal_outer")


def _load():
    try:
        data = json.loads((data_root() / "preferences.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save(data):
    path = data_root() / "preferences.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_processing_preferences():
    data = _load()
    return {
        key: int(data[key]) for key, (low, high) in LIMITS.items()
        if type(data.get(key)) in (int, float)
        and low <= data[key] <= high and math.isfinite(data[key])
    }


def save_processing_preferences(processing):
    data = _load()
    data.update({key: processing[key] for key in LIMITS})
    _save(data)


def roi_source_key(camera):
    kind = camera.get("source_type", "usb").lower()
    if kind == "mock":
        value = str(Path(camera.get("mock_video") or resource_root() / "samples" / "mock_run_real.mp4").resolve())
    elif kind == "ip":
        value = camera.get("ip_url", "")
    else:
        value = str(camera.get("usb_index", 0))
    # Do not store stream URLs (which can contain credentials) in preferences.
    return hashlib.sha256(json.dumps([kind, value]).encode("utf-8")).hexdigest()


def _decode_profile(profile):
    if not isinstance(profile, dict):
        return None
    size = profile.get("frame_size")
    if not isinstance(size, (list, tuple)) or len(size) != 2:
        return None
    if any(type(v) is not int or v <= 0 for v in size):
        return None
    width, height = size
    raw = profile.get("rois")
    if not isinstance(raw, dict):
        return None
    values = {}
    for field in ROI_FIELDS:
        rect = raw.get(field)
        if rect is None and field not in ("start_line", "goal_area"):
            values[field] = None
            continue
        if not isinstance(rect, (list, tuple)) or len(rect) != 4 or any(type(v) is not int for v in rect):
            return None
        x, y, w, h = rect
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
            return None
        values[field] = tuple(rect)
    return RoiBundle(**values), tuple(size)


def load_roi_preferences(source_key):
    profiles = _load().get("roi_profiles")
    if isinstance(profiles, dict):
        return _decode_profile(profiles.get(source_key))
    return None


def save_roi_preferences(source_key, rois, frame_size):
    profile = {"frame_size": frame_size, "rois": asdict(rois)}
    if _decode_profile(profile) is None:
        raise ValueError("Invalid ROI geometry")
    data = _load()
    profiles = data.get("roi_profiles")
    if not isinstance(profiles, dict):
        profiles = {}
    profiles[source_key] = profile
    data["roi_profiles"] = profiles
    _save(data)


def clear_roi_preferences(source_key):
    data = _load()
    profiles = data.get("roi_profiles")
    if isinstance(profiles, dict) and source_key in profiles:
        del profiles[source_key]
        _save(data)
