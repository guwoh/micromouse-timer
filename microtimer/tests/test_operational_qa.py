"""Operational regression tests for existing functionality."""
import sqlite3
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from PyQt6 import QtWidgets
from core.fsm import TimerSnapshot
from core.models import TimerState
from core.tournament import TournamentStore


def managed(window):
    window.ui_timer.stop()
    window.open_tournament_manager()
    m = window.tournament_manager
    s = m.store
    ev = s.create_event("QA Cup")
    rnd = s.create_round(ev,"Round 1",1)
    s.add_teams(ev,["Alpha","Beta"])
    m.refresh_events(ev)
    m.queue.selectRow(0)
    m.load_button.click()
    return m,s,ev,rnd


def finish(window, elapsed=5.25):
    snap = TimerSnapshot(state=TimerState.FINISHED,start_ts=100.,finish_ts=100.+elapsed,elapsed_s=elapsed)
    window.timer_fsm.snapshot = snap
    window._record_finished_run(snap)


def test_manager_actions_import_review_export_recovery(window, monkeypatch, tmp_path):
    m,s,ev,rnd = managed(window)
    wb = Workbook()
    wb.active.append(["Tên đội"])
    wb.active.append(["Gamma"])
    wb.active.append(["Alpha"])
    path = tmp_path / "teams.xlsx"
    wb.save(path)
    monkeypatch.setattr(QtWidgets.QFileDialog,"getOpenFileName",lambda *a:(str(path),""))
    m.mutations[1].click()
    assert m.queue.rowCount()==3
    assert "1 duplicates skipped" in m.notice.text()
    m.queue.selectRow(2)
    m.mutations[2].click()
    assert [r["name"] for r in s.queue(rnd)]==["Alpha","Gamma","Beta"]
    m.queue.selectRow(0)
    m.load_button.click()
    window.on_start_session()
    finish(window)
    assert m.ranking.item(0,2).text()=="—"
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *a:None)
    window.on_stop_session()
    m.runs.selectRow(0)
    monkeypatch.setattr(QtWidgets.QInputDialog,"getText",lambda *a,**k:("QA confirmed",True))
    m.approve.click()
    assert m.ranking.item(0,2).text()=="5.250"
    m.runs.selectRow(0)
    m.invalidate.click()
    assert m.ranking.item(0,2).text()=="—"
    out = tmp_path/"official.xlsx"
    monkeypatch.setattr(QtWidgets.QFileDialog,"getSaveFileName",lambda *a:(str(out),""))
    m.export_round()
    wb=load_workbook(out)
    assert wb["Runs"]["F2"].value=="invalid"
    assert wb["Audit"].max_row==3
    wb.close()
    s.begin_session("abandoned",rnd,s.queue(rnd)[1]["id"],1)
    s.add_run("abandoned",1,4.,1.,5.)
    m.refresh()
    assert m.resolve_button.isEnabled()
    monkeypatch.setattr(QtWidgets.QInputDialog,"getItem",lambda *a,**k:(a[3][0],True))
    m.resolve_button.click()
    assert not s.open_sessions()
    assert s.queue(rnd)[1]["status"]=="Interrupted"
    assert len(s.runs(rnd))==2


def test_session_expiry_closes_db_and_exports(window, monkeypatch, tmp_path):
    m,s,ev,rnd = managed(window)
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *a:None)
    window.on_start_session()
    finish(window)
    window.competition.started_at_s -= 61
    window.on_ui_tick()
    assert not window.competition.active
    assert not s.open_sessions()
    assert len(s.runs(rnd))==1
    assert list((tmp_path/"exports").glob("*.xlsx"))
    assert list((tmp_path/"exports").glob("*.csv"))


def test_db_write_failure_retries_without_duplicate(window, monkeypatch):
    m,s,ev,rnd = managed(window)
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *a:None)
    window.on_start_session()
    original = s.add_run
    def unavailable(*a):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(s,"add_run",unavailable)
    finish(window)
    assert len(window._unsaved_runs)==1 and s.runs(rnd)==[]
    assert "DATABASE WRITE FAILED" in window.statusBar().currentMessage()
    monkeypatch.setattr(s,"add_run",original)
    window.on_stop_session()
    assert not window._unsaved_runs and not s.open_sessions()
    assert len(s.runs(rnd))==1


def test_export_error_does_not_escape_qt_slot(window, monkeypatch):
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *a:None)
    monkeypatch.setattr(QtWidgets.QMessageBox,"warning",lambda *a:None)
    window.on_start_session()
    finish(window)
    original = window.competition.export_excel
    def unavailable(*a):
        raise PermissionError("locked output")
    monkeypatch.setattr(window.competition,"export_excel",unavailable)
    window.on_stop_session()
    assert not window.competition.export_done
    assert "export" in window.statusBar().currentMessage().lower()
    monkeypatch.setattr(window.competition,"export_excel",original)
    window.on_stop_session()
    assert window.competition.export_done


def test_failed_final_database_save_is_visible_and_retryable(window, monkeypatch):
    m,s,ev,rnd = managed(window)
    monkeypatch.setattr(QtWidgets.QMessageBox,"information",lambda *a:None)
    window.on_start_session()
    finish(window)
    original = s.end_session
    def unavailable(*a):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(s,"end_session",unavailable)
    window.on_stop_session()
    assert window.managed_session_id and window.competition.export_done
    assert "Database save failed" in window.statusBar().currentMessage()
    window.on_ui_tick()
    assert not window.control_panel.start_session_btn.isEnabled()
    assert window.control_panel.stop_session_btn.text()=="Retry save"
    monkeypatch.setattr(s,"end_session",original)
    window.on_stop_session()
    assert not window.managed_session_id and not s.open_sessions()
