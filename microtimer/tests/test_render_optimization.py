import numpy as np

from core.models import FramePacket


def test_bgr_preview_preserves_channels(window):
    frame = np.zeros((10, 10, 3), np.uint8)
    frame[:] = (17, 91, 230)
    window.preview_label.set_frame(frame)
    color = window.preview_label._image.pixelColor(0, 0)
    assert (color.red(), color.green(), color.blue()) == (230, 91, 17)


def test_unchanged_preview_is_not_recopied(window, monkeypatch):
    import time
    window.ui_timer.stop()
    frame = np.zeros((20, 20, 3), np.uint8)
    calls = []
    monkeypatch.setattr(window.preview_label, "set_frame", lambda frame: calls.append(frame))
    window.shared_state.publish(FramePacket(frame, time.perf_counter(), 0))
    window.on_ui_tick()
    window.on_ui_tick()
    assert len(calls) == 1
    window.shared_state.publish(FramePacket(frame, time.perf_counter(), 1))
    window.on_ui_tick()
    assert len(calls) == 2
