from app.config_loader import load_config
from app.paths import resource_root
from pipeline.capture_worker import CaptureWorker
from pipeline.process_worker import ProcessWorker
from ui.main_window import MainWindow


def test_roi_restored_after_reopening_and_reset_clears_it(window, qapp, monkeypatch):
    monkeypatch.setattr(CaptureWorker, "start", lambda self: None)
    monkeypatch.setattr(ProcessWorker, "start", lambda self: None)
    window.camera_panel.source_combo.setCurrentText("mock")
    window.on_connect()
    worker = window.process_worker
    worker._frame_size = (1920, 1080)
    worker.rois = worker.default_rois(worker._frame_size)
    window.on_roi_updated("start", (354, 865, 55, 14))
    window.on_roi_updated("goal", (889, 369, 114, 96))
    expected = worker.rois
    window.close()

    reopened = MainWindow(load_config(resource_root() / "config" / "default.yaml"))
    try:
        reopened.camera_panel.source_combo.setCurrentText("mock")
        reopened.on_connect()
        assert reopened.process_worker.rois == expected
        assert reopened.process_worker._frame_size == (1920, 1080)
        reopened.on_reset_rois()
        assert reopened.process_worker.rois != expected
        reopened.on_connect()
        assert reopened.process_worker.rois is None
    finally:
        reopened.close()
        qapp.processEvents()
