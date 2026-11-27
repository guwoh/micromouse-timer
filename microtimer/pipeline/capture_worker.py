from __future__ import annotations

import logging
import threading

from core.models import FramePacket
from core.timing import now_s
from pipeline.shared_state import SharedFrameState
from vision.camera.base import CameraSource


class CaptureWorker:
    def __init__(self, camera: CameraSource, shared_state: SharedFrameState):
        self.camera = camera
        self.shared_state = shared_state
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.frame_index = 0
        self.error: str | None = None

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.error = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1.0)

    def _run(self) -> None:
        try:
            if not self.camera.is_opened() and not self.camera.open():
                self.error = "Cannot open camera · Check the source and try again"
                return
            last_frame = now_s()
            while not self.stop_event.is_set():
                ok, frame = self.camera.read()
                if self.stop_event.is_set():
                    break
                if not ok or frame is None:
                    if now_s() - last_frame >= 3.0:
                        self.error = "Camera stopped delivering frames · Reconnect the source"
                        break
                    self.stop_event.wait(0.01)
                    continue
                last_frame = now_s()
                packet = FramePacket(frame=frame, capture_ts=last_frame, frame_index=self.frame_index)
                self.frame_index += 1
                with self.shared_state.changed:
                    if not self.stop_event.is_set():
                        self.shared_state.latest = packet
                        self.shared_state.changed.notify_all()
        except Exception as exc:
            logging.warning("capture failed: %s", type(exc).__name__)
            self.error = "Camera capture failed · Check the source and try again"
        finally:
            self.camera.release()
