from __future__ import annotations

import time

from PyQt6 import QtCore, QtGui, QtWidgets

from app.paths import data_root, resource_root
from app.preferences import (
    save_processing_preferences, roi_source_key, load_roi_preferences,
    save_roi_preferences, clear_roi_preferences,
)
from core.competition import CompetitionSession
from core.tournament import TournamentStore
from core.fsm import TimerFSM
from pipeline.capture_worker import CaptureWorker
from pipeline.process_worker import ProcessWorker
from pipeline.shared_state import SharedFrameState
from ui.panels.control_panel import ControlPanel
from ui.panels.status_panel import StatusPanel
from ui.components.video_panel import VideoPanel
from ui.components.camera_settings import CameraSettingsDialog
from ui.components.dashboard import STYLE, AppHeader, ActiveTeam, DashboardBody, DashboardFooter, RunHistory
from ui.components.detection_settings import DetectionSettingsDialog
from ui.components.tournament_manager import TournamentManager
from ui.components.dashboard import button
from vision.camera.factory import build_camera_source
from vision.camera.video_file import VideoFileSource
from vision.overlay import draw_overlay


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, config: dict):
        super().__init__()
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.GeneralFont)
        font.setPixelSize(13)
        self.setFont(font)
        self.setWindowTitle("Micromouse Timer 1.2.2")
        self.setWindowIcon(QtGui.QIcon(str(resource_root() / "assets" / "icons" / "micromouse.png")))
        self.resize(1440, 960)
        self.setMinimumSize(760, 480)
        self.config = config
        self.timer_fsm = TimerFSM(
            debounce_ms=int(config.get("processing", {}).get("debounce_ms", 80)),
            min_run_ms=200,
        )
        self.shared_state = SharedFrameState()
        self.capture_worker: CaptureWorker | None = None
        self.process_worker: ProcessWorker | None = None
        self.camera = None
        self.competition = CompetitionSession()
        self.tournament_store = None
        self.tournament_manager = None
        self.managed_selection = None
        self.managed_session_id = None
        self._unsaved_runs = []
        self.saved_rois = None
        self.saved_frame_size = None
        self.roi_profile_key = None
        self._last_recorded_finish = None
        self._rendered_source = None
        self._rendered_stamp = None

        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = AppHeader()
        self.club_banner = self.header.logo
        self.manager_btn = button("Competition")
        self.manager_btn.setToolTip("Manage competitions, teams, rounds and results")
        self.header.layout().insertWidget(self.header.layout().count()-1, self.manager_btn)
        self.manager_btn.clicked.connect(self.open_tournament_manager)
        self.camera_dialog = CameraSettingsDialog(config.get("camera", {}), self)
        self.camera_panel = self.camera_dialog.camera_panel
        self.control_panel = ControlPanel()
        self.status_panel = StatusPanel(self.control_panel)
        self.active_team = ActiveTeam()
        self.history_panel = RunHistory()
        self.video_panel = VideoPanel()
        self.preview_label = self.video_panel.preview
        self.preview_label.roi_updated.connect(self.on_roi_updated)
        self.dashboard = DashboardBody(
            self.video_panel, self.history_panel, self.active_team, self.status_panel, self.control_panel,
        )
        self.dashboard_scroll = QtWidgets.QScrollArea()
        self.dashboard_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.dashboard_scroll.setWidgetResizable(True)
        self.dashboard_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.dashboard_scroll.setWidget(self.dashboard)
        self.footer = DashboardFooter()
        layout.addWidget(self.header)
        layout.addWidget(self.dashboard_scroll, 1)
        layout.addWidget(self.footer)
        self.setCentralWidget(central)
        self.setStyleSheet(STYLE)

        self.video_panel.source_combo.setCurrentIndex(self.camera_panel.source_combo.currentIndex())
        self.video_panel.source_combo.currentIndexChanged.connect(self.camera_panel.source_combo.setCurrentIndex)
        self.camera_panel.source_combo.currentIndexChanged.connect(self.video_panel.source_combo.setCurrentIndex)
        self.video_panel.connect_btn.clicked.connect(self.on_toggle_connection)
        self.video_panel.configure_btn.clicked.connect(self.camera_dialog.open)
        self.camera_panel.connect_btn.clicked.connect(self.on_connect)
        self.camera_panel.disconnect_btn.clicked.connect(self.on_disconnect)
        self.control_panel.arm_btn.clicked.connect(self.on_arm)
        self.control_panel.reset_btn.clicked.connect(self.on_reset)
        self.control_panel.next_run_btn.clicked.connect(self.on_next_run)
        self.control_panel.start_session_btn.clicked.connect(self.on_start_session)
        self.control_panel.stop_session_btn.clicked.connect(self.on_stop_session)
        self.video_panel.reset_rois_btn.clicked.connect(self.on_reset_rois)
        self.control_panel.settings_btn.clicked.connect(self.on_detection_settings)
        self.statusBar().hide()
        self.statusBar().messageChanged.connect(self.footer.note.setText)
        self.statusBar().showMessage("Ready · Select USB, IP, or Mock")

        self.ui_timer = QtCore.QTimer(self)
        self.ui_timer.timeout.connect(self.on_ui_tick)
        self.ui_timer.start(33)

    def open_tournament_manager(self):
        try:
            if self.tournament_store is None:
                self.tournament_store = TournamentStore(data_root() / "data" / "competition.sqlite3")
            if self.tournament_manager is None:
                self.tournament_manager = TournamentManager(self.tournament_store, self)
                self.tournament_manager.load_team.connect(self.load_managed_team)
                self.tournament_manager.standalone.connect(self.clear_managed_team)
            self.tournament_manager._active_session = self.competition.active or bool(self.managed_session_id)
            self.tournament_manager.refresh_safe()
            self.tournament_manager.show()
            self.tournament_manager.raise_()
            self.tournament_manager.activateWindow()
        except Exception as exc:
            self.statusBar().showMessage("Competition database unavailable · " + str(exc))

    def load_managed_team(self, selection):
        if self.competition.active:
            return
        self.managed_selection = dict(selection)
        self.control_panel.team_name_edit.setText(selection["name"])
        self.control_panel.team_name_edit.setReadOnly(True)
        self.control_panel.duration_spin.setValue(selection["duration"])
        self.control_panel.duration_spin.setReadOnly(True)
        self.manager_btn.setText("Competition •")
        self.manager_btn.setToolTip(f'{selection["event"]} / {selection["round"]} / {selection["name"]}')
        self.statusBar().showMessage("Managed session · " + self.manager_btn.toolTip())

    def clear_managed_team(self):
        if self.competition.active:
            return
        self.managed_selection = None
        self.control_panel.team_name_edit.setReadOnly(False)
        self.control_panel.duration_spin.setReadOnly(False)
        self.manager_btn.setText("Competition")
        self.manager_btn.setToolTip("Manage competitions, teams, rounds and results")
        self.statusBar().showMessage("Standalone timer · Results exported as CSV/XLSX")

    def _refresh_manager(self):
        if self.tournament_manager:
            self.tournament_manager._active_session = self.competition.active or bool(self.managed_session_id)
            self.tournament_manager.refresh_safe()

    def _flush_managed_runs(self):
        if not self._unsaved_runs:
            return True
        try:
            while self._unsaved_runs:
                self.tournament_store.add_run(*self._unsaved_runs[0])
                self._unsaved_runs.pop(0)
            return True
        except Exception as exc:
            self.statusBar().showMessage("DATABASE WRITE FAILED · Preserve CSV backup · " + str(exc))
            return False

    def _end_managed_session(self, interrupted=False):
        if not self.managed_session_id:
            self._refresh_manager()
            return True
        if not self._flush_managed_runs():
            return False
        try:
            self.tournament_store.end_session(self.managed_session_id, interrupted)
            self.managed_session_id = None
            self._refresh_manager()
            return True
        except Exception as exc:
            self.statusBar().showMessage("Database session not closed · " + str(exc))
            return False

    def on_toggle_connection(self):
        if self.camera is None:
            self.on_connect()
        else:
            self.on_disconnect()

    def on_roi_updated(self, mode: str, rect: tuple[int, int, int, int]) -> None:
        if self.competition.active:
            # Ignore edits during an active competition match
            return
        if not self.process_worker:
            return
        if self.process_worker.rois is None:
            return

        self.process_worker.set_roi(mode, rect)
        self.saved_rois = self.process_worker.rois
        self.saved_frame_size = self.process_worker._frame_size
        if self.roi_profile_key is not None and self.saved_frame_size is not None:
            try:
                save_roi_preferences(self.roi_profile_key, self.saved_rois, self.saved_frame_size)
                self.statusBar().showMessage("ROI saved · Verify alignment before the next session")
            except (OSError, ValueError):
                self.statusBar().showMessage("ROI applied; settings could not be saved")

    def on_connect(self) -> None:
        self.on_disconnect()
        source_type = self.camera_panel.source_combo.currentText().strip()
        text = self.camera_panel.input_edit.text().strip()
        self.config.setdefault("camera", {})
        self.config["camera"]["source_type"] = source_type
        if source_type == "ip":
            self.config["camera"]["ip_url"] = text
        elif source_type == "mock":
            self.config["camera"]["mock_video"] = text
        elif source_type == "usb":
            self.config["camera"]["usb_index"] = int(text) if text.isdigit() else 0

        # A previous backend may still be returning from a blocked read.
        # Never share its frame buffer with the next connection.
        self.shared_state = SharedFrameState()
        self.camera = build_camera_source(self.config)
        if isinstance(self.camera, VideoFileSource) and not self.camera.open():
            self.statusBar().showMessage(f"Cannot open video: {self.camera.path}")
            self.camera = None
            return
        self.capture_worker = CaptureWorker(self.camera, self.shared_state)
        self.process_worker = ProcessWorker(self.shared_state, self.config, self.timer_fsm)

        self.roi_profile_key = roi_source_key(self.config["camera"])
        profile = load_roi_preferences(self.roi_profile_key)
        self.saved_rois, self.saved_frame_size = profile if profile else (None, None)
        if self.saved_rois is not None:
            self.process_worker.rois = self.saved_rois
            self.process_worker._frame_size = self.saved_frame_size
            self.process_worker._rois_user_set = True

        self.capture_worker.start()
        self.process_worker.start()
        self.camera_panel.disconnect_btn.setEnabled(True)
        self.video_panel.connect_btn.setText("Disconnect")
        self.statusBar().showMessage(
            "Mock video playing · Next Run replays from the beginning" if source_type == "mock" else "Camera connection started"
        )

    def on_disconnect(self) -> None:
        if self.capture_worker:
            self.capture_worker.stop()
        if self.process_worker:
            self.process_worker.stop()
        # The capture thread owns the camera while alive; avoid releasing it
        # concurrently with a blocking read/open.
        if self.camera and (not self.capture_worker or not self.capture_worker.thread
                            or not self.capture_worker.thread.is_alive()):
            self.camera.release()
        self.capture_worker = self.process_worker = self.camera = None
        self._record_finished_run()
        # A run interrupted by loss of its timing source is not a valid result.
        if self.timer_fsm.tick().state.value in ("ARMED", "RUNNING"):
            self.timer_fsm.reset()
        with self.shared_state.lock:
            self.shared_state.latest = None
        self.preview_label.clear_frame()
        self._rendered_source = self._rendered_stamp = None
        self.camera_panel.disconnect_btn.setEnabled(False)
        self.video_panel.connect_btn.setText("Connect")
        self.header.set_connection(False)
        self.statusBar().showMessage("Disconnected")

    def on_reset(self) -> None:
        self._record_finished_run()
        self.timer_fsm.reset()
        if isinstance(self.camera, VideoFileSource):
            self.camera.rewind()
        if self.process_worker:
            self.process_worker.reset_detector()

    def on_arm(self) -> None:
        if isinstance(self.camera, VideoFileSource):
            self.on_next_run()
        else:
            self._record_finished_run()
            self.timer_fsm.arm()

    def on_next_run(self) -> None:
        self.on_reset()
        self.timer_fsm.arm()

    def on_start_session(self) -> None:
        if self.competition.active:
            return
        if self.competition.session_id and not self.competition.export_done:
            if not self._export_results():
                return
        team = self.control_panel.team_name_edit.text().strip()
        minutes = int(self.control_panel.duration_spin.value())
        if self.managed_session_id and not self._end_managed_session(interrupted=True):
            return
        self.competition.start(team_name=team, duration_minutes=minutes, output_dir=data_root() / "exports")
        if self.managed_selection:
            try:
                self.tournament_store.begin_session(self.competition.session_id,
                    self.managed_selection["round_id"], self.managed_selection["team_id"], minutes)
                self.managed_session_id = self.competition.session_id
            except Exception as exc:
                self.competition.stop()
                self.statusBar().showMessage("Cannot start managed session · " + str(exc))
                return
        self._refresh_manager()
        self.history_panel.set_managed(bool(self.managed_session_id))
        self.status_panel.best_label.setToolTip("Fastest measured run; official rank requires referee review"
                                              if self.managed_session_id else "Fastest run")
        self.history_panel.sync_runs([])
        self._last_recorded_finish = None
        self.timer_fsm.reset()
        if isinstance(self.camera, VideoFileSource):
            self.camera.rewind()
        if self.process_worker:
            self.process_worker.reset_detector()

    def on_stop_session(self) -> None:
        if self.competition.active:
            self._record_finished_run()
            self.competition.stop()
        saved = not self.managed_session_id or self._end_managed_session()
        if self.competition.session_id and not self.competition.export_done:
            self._export_results()
        if not saved:
            self.statusBar().showMessage("Database save failed · Retry save to finish the managed session")

    def on_reset_rois(self) -> None:
        if self.competition.active:
            # Ignore edits during an active competition match
            return

        self.saved_rois = None
        self.saved_frame_size = None

        # Reload only ROI defaults; do not reset camera or processing preferences.
        try:
            from app.config_loader import load_config
            defaults = load_config(resource_root() / "config" / "default.yaml").get("processing", {})
            for key in ("start_corner", "start_line_thickness_pct", "goal_size_pct", "map_inset_pct"):
                if key in defaults:
                    self.config.setdefault("processing", {})[key] = defaults[key]
        except (OSError, ValueError):
            pass

        if self.process_worker:
            self.process_worker.reset_rois()
        if self.roi_profile_key is not None:
            try:
                clear_roi_preferences(self.roi_profile_key)
                self.statusBar().showMessage("Default ROIs restored · Saved profile cleared")
            except OSError:
                self.statusBar().showMessage("Default ROIs restored; saved profile could not be cleared")

    def _format_mmss(self, seconds: float) -> str:
        total = int(max(0, seconds))
        mm = total // 60
        ss = total % 60
        return f"{mm:02d}:{ss:02d}"

    def on_detection_settings(self):
        if self.competition.active:
            self.statusBar().showMessage("Stop the session before changing detection settings")
            return
        dialog = DetectionSettingsDialog(self.config.get("processing", {}), self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            sample_ms, goal_ms, transition_ms = dialog.values()
            self.config.setdefault("processing", {}).update(
                sample_interval_ms=sample_ms, goal_hold_ms=goal_ms, transition_timeout_ms=transition_ms,
            )
            if self.process_worker:
                self.process_worker.configure_timing(sample_ms, goal_ms, transition_ms)
            try:
                save_processing_preferences(self.config["processing"])
            except OSError:
                self.statusBar().showMessage("Applied for this session; settings could not be saved")

    def _export_results(self, notify=True) -> bool:
        try:
            output_path = self.competition.export_excel(data_root() / "exports")
        except (OSError, ValueError) as exc:
            self.statusBar().showMessage("Export failed · close the output file or check storage, then retry · " + str(exc))
            return False
        self.statusBar().showMessage("Session results exported")
        if not notify:
            return True
        QtWidgets.QMessageBox.information(
            self,
            "Competition ended",
            f"Session results saved:\n{output_path}",
        )
        return True

    def on_ui_tick(self) -> None:
        if self.capture_worker and self.capture_worker.error:
            error = self.capture_worker.error
            self.on_disconnect()
            self.statusBar().showMessage(error)
        out = self.process_worker.latest_output if self.process_worker else None
        if out is not None:
            self.camera_dialog.vision_label.setText(out.result.vision_status)
            self.camera_dialog.goal_label.setText(out.result.goal_status)
            self.camera_dialog.comparison_label.setText(
                f"Start A/B: {out.result.start_outside_ratio:.3f} / {out.result.start_inside_ratio:.3f}\n"
                f"Goal out/in: {out.result.goal_outside_ratio:.3f} / {out.result.goal_changed_ratio:.3f}"
            )
            requested = float(self.config.get("processing", {}).get("sample_interval_ms", 30))
            measured = out.result.sample_dt_ms
            actual = f"{measured:.1f} ms measured ({1000 / measured:.1f} Hz)" if measured > 0 else "Waiting for next sample"
            self.camera_dialog.sampling_label.setText(f"{requested:g} ms requested\n{actual}")
        else:
            self.camera_dialog.vision_label.setText("Not connected")
            self.camera_dialog.goal_label.setText("-")
            self.camera_dialog.comparison_label.setText("-")
            self.camera_dialog.sampling_label.setText("-")
        self.control_panel.settings_btn.setEnabled(not self.competition.active)
        self.video_panel.roi_target_combo.setEnabled(not self.competition.active)
        self.video_panel.reset_rois_btn.setEnabled(not self.competition.active)
        self.control_panel.start_session_btn.setEnabled(not self.competition.active and not self.managed_session_id and not (self.competition.session_id and not self.competition.export_done))
        retry = bool(self.managed_session_id or (self.competition.session_id and not self.competition.export_done))
        self.control_panel.stop_session_btn.setEnabled(self.competition.active or retry)
        self.control_panel.stop_session_btn.setText("Retry save" if retry and not self.competition.active else "Stop Session")
        self.control_panel.team_name_edit.setEnabled(not self.competition.active)
        self.control_panel.duration_spin.setEnabled(not self.competition.active)
        with self.shared_state.lock:
            packet = self.shared_state.latest
        connected = packet is not None and time.perf_counter() - packet.capture_ts < 2
        mock = isinstance(self.camera, VideoFileSource)
        self.header.set_connection(connected, mock, connecting=self.camera is not None and not connected)
        self.video_panel.set_health(
            connected, bool(out and out.result.vision_ready),
            out.result.vision_status if connected and out else "",
            connecting=self.camera is not None and not connected,
        )
        source = "Mock video" if mock else self.config.get("camera", {}).get("source_type", "usb").upper()
        measured = out.result.sample_dt_ms if out else 0
        if connected and measured > 0:
            vision = "Ready" if out.result.vision_ready else "Calibrating" if "Calibrat" in out.result.vision_status else "Check vision"
            self.footer.sampling.setText(f"{source} · {vision} · {1000 / measured:.1f} Hz")
            self.footer.sampling.setToolTip(out.result.vision_status)
        else:
            self.footer.sampling.setText("Waiting for frames" if self.camera else "No source")
            self.footer.sampling.setToolTip("")
        rois = self.process_worker.rois if self.process_worker else self.saved_rois
        self.footer.rois.setText("✓ Start line set   ·   ✓ Goal area set" if rois is not None else "○ Start line   ·   ○ Goal area")
        snap = self.timer_fsm.tick()

        # Detection remains full-rate even when the preview is minimized.
        # Do not copy and convert an unchanged image just to repaint it.
        if self.isMinimized():
            self._rendered_source = self._rendered_stamp = None
        else:
            has_overlay = out is not None and out.overlay_frame is not None
            source = out if has_overlay else packet
            stamp = (snap.state, f"{snap.elapsed_s:.3f}") if has_overlay else None
            if source is not None and (source is not self._rendered_source or stamp != self._rendered_stamp):
                frame_to_show = (draw_overlay(out.overlay_frame, out.result, snap.state, snap.elapsed_s)
                                 if has_overlay else packet.frame)
                self.preview_label.set_frame(frame_to_show)
                self._rendered_source, self._rendered_stamp = source, stamp

        self._record_finished_run(snap)

        if self.competition.active:
            remaining = self.competition.remaining_seconds()
            self.status_panel.countdown_label.setText(self._format_mmss(remaining))
            if self.competition.is_time_up():
                self.competition.stop()
                self.on_stop_session()
        else:
            self.status_panel.countdown_label.setText("00:00")

        best = self.competition.best_time_s()
        name = (self.competition.team_name if self.competition.active else
                self.control_panel.team_name_edit.text().strip() or self.competition.team_name)
        self.active_team.set_team(name or "No active team")
        self.status_panel.best_label.setText("-" if best is None else f"{best:.3f} s")
        self.status_panel.run_count_label.setText(str(len(self.competition.runs)))

        self.status_panel.set_state(snap.state.value)
        self.status_panel.elapsed_label.setText(f"{snap.elapsed_s:.3f} s")

    def _record_finished_run(self, snap=None) -> None:
        snap = self.timer_fsm.tick() if snap is None else snap
        key = (snap.start_ts, snap.finish_ts)
        if self.competition.active and snap.state.value == "FINISHED" and key != self._last_recorded_finish:
            self._last_recorded_finish = key
            run_no = self.competition.add_run(snap.elapsed_s)
            if self.managed_session_id:
                self._unsaved_runs.append((self.managed_session_id, run_no, snap.elapsed_s,
                                           snap.start_ts, snap.finish_ts))
                if self._flush_managed_runs():
                    self._refresh_manager()
                    self.statusBar().showMessage("Measured run saved · Pending referee review")
            self.history_panel.sync_runs(self.competition.runs)

    def closeEvent(self, event) -> None:
        if self.competition.active:
            self._record_finished_run()
            self.competition.stop()
            self._end_managed_session(interrupted=True)
        if self.competition.session_id and not self.competition.export_done and not self._export_results(notify=False):
            QtWidgets.QMessageBox.warning(self, "Export failed", "Results remain in memory. Fix the output location and retry saving before closing.")
            event.ignore()
            return
        if self.managed_session_id and not self._end_managed_session(interrupted=True):
            QtWidgets.QMessageBox.warning(self, "Database save failed",
                "Some tournament records could not be saved. Keep the CSV backup in exports; "
                "retry saving before closing.")
            event.ignore()
            return
        if self.tournament_manager:
            self.tournament_manager.close()
        self.on_disconnect()
        super().closeEvent(event)
