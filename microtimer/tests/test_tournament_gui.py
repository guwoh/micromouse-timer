import pytest
from PyQt6 import QtWidgets, QtTest
from core.fsm import TimerSnapshot
from core.models import TimerState


def test_managed_session_handoff_and_persistence(window, monkeypatch):
    window.ui_timer.stop()
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *args:None)
    window.open_tournament_manager()
    manager = window.tournament_manager
    assert manager is not None
    store = manager.store
    event = store.create_event("Cup")
    rnd = store.create_round(event,"Final",4)
    store.add_teams(event,["Team A","Team B"])
    manager.refresh_events(event)
    manager.queue.selectRow(0)
    manager.load_selected()
    assert window.control_panel.team_name_edit.text() == "Team A"
    assert window.control_panel.team_name_edit.isReadOnly()
    assert window.control_panel.duration_spin.value() == 4
    window.on_start_session()
    assert window.competition.active
    assert not manager.load_button.isEnabled()
    snap = TimerSnapshot(state=TimerState.FINISHED,start_ts=10.,finish_ts=17.5,elapsed_s=7.5)
    window.timer_fsm.snapshot = snap
    window._record_finished_run(snap)
    window._record_finished_run(snap)
    rows = store.runs(rnd)
    assert len(rows)==1 and rows[0]["status"]=="pending"
    assert rows[0]["elapsed_s"]==pytest.approx(7.5)
    assert window.history_panel.table.item(0,2).text()=="Fastest measured"
    window.on_stop_session()
    assert store.queue(rnd)[0]["status"]=="Complete"
    assert manager.load_button.isEnabled()
    store.review(rows[0]["id"],"valid","Approved")
    manager.refresh()
    assert manager.ranking.item(0,2).text()=="7.500"
    window.clear_managed_team()
    assert not window.control_panel.team_name_edit.isReadOnly()


def test_standalone_does_not_create_database(window, monkeypatch):
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *args:None)
    window.on_start_session()
    window.on_stop_session()
    assert window.tournament_store is None
