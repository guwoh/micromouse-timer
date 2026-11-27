import time

import numpy as np
from core.models import FramePacket, TimerState

from PyQt6 import QtTest

from pipeline.capture_worker import CaptureWorker
from pipeline.shared_state import SharedFrameState


class FailingCamera:
    def __init__(self):
        self.released = False

    def is_opened(self):
        return False

    def open(self):
        return False

    def release(self):
        self.released = True


def test_capture_worker_reports_failure_and_releases():
    camera = FailingCamera()
    worker = CaptureWorker(camera, SharedFrameState())
    worker.start()
    worker.thread.join(1)
    assert not worker.thread.is_alive()
    assert "Cannot open camera" in worker.error
    assert camera.released


def test_failed_connection_restores_connect_button(window, monkeypatch):
    camera = FailingCamera()
    monkeypatch.setattr("ui.main_window.build_camera_source", lambda config: camera)
    window.on_connect()
    deadline = time.monotonic() + 2
    while window.camera is not None and time.monotonic() < deadline:
        QtTest.QTest.qWait(30)
    assert window.camera is None
    assert window.capture_worker is None
    assert window.shared_state.latest is None
    assert window.video_panel.connect_btn.text() == "Connect"
    assert not window.camera_panel.disconnect_btn.isEnabled()
    assert "Cannot open camera" in window.statusBar().currentMessage()


def test_disconnect_invalidates_unfinished_run_and_isolates_old_frames(window, monkeypatch):
    monkeypatch.setattr("ui.main_window.build_camera_source", lambda config: FailingCamera())
    old = window.shared_state
    window.timer_fsm.arm()
    window.timer_fsm.on_start_trigger(time.perf_counter() + 1)
    assert window.timer_fsm.tick().state == TimerState.RUNNING
    window.on_connect()
    assert window.timer_fsm.tick().state == TimerState.IDLE
    old.publish(FramePacket(np.zeros((10, 10, 3), np.uint8), time.perf_counter(), 0))
    assert window.shared_state is not old and window.shared_state.latest is None
