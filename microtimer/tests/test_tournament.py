import sqlite3
import pytest
from openpyxl import Workbook, load_workbook
from core.tournament import TournamentStore


def fixture_store(tmp_path):
    store = TournamentStore(tmp_path / "data" / "competition.sqlite3")
    event = store.create_event("SRC Cup")
    rnd = store.create_round(event, "Qualifying", 5)
    assert store.add_teams(event, ["Alpha","Beta","Gamma"]) == (3,0)
    ids = [r["id"] for r in store.queue(rnd)]
    return store,event,rnd,ids


def test_queue_import_and_round_isolation(tmp_path):
    store,event,rnd,ids = fixture_store(tmp_path)
    wb = Workbook()
    wb.active.append(["Team", "Notes"])
    wb.active.append(["alpha", "duplicate"])
    wb.active.append(["Delta", "new"])
    path = tmp_path / "teams.xlsx"
    wb.save(path)
    assert store.import_teams(event,path) == (1,1)
    store.move_team(event,ids[1],-1)
    assert [r["name"] for r in store.queue(rnd)] == ["Beta","Alpha","Gamma","Delta"]
    other = store.create_event("Other")
    foreign_round = store.create_round(other,"Final",10)
    with pytest.raises(ValueError):
        store.begin_session("wrong",foreign_round,ids[0],5)
    assert store.queue(foreign_round) == []


def test_persistent_runs_review_ranking_ties_and_export(tmp_path):
    store,event,rnd,ids = fixture_store(tmp_path)
    store.begin_session("a",rnd,ids[0],5)
    run = store.add_run("a",1,7.5341,100.,107.5341)
    assert store.add_run("a",1,7.5341,100.,107.5341) == run
    with pytest.raises(ValueError):
        store.add_run("a",1,8.,100.,108.)
    with pytest.raises(ValueError):
        store.begin_session("b",rnd,ids[1],5)
    assert store.leaderboard(rnd)[0]["rank"] is None
    store.review(run,"valid","Confirmed")
    store.end_session("a")
    with pytest.raises(ValueError):
        store.add_run("a",2,8.,100.,108.)
    store.begin_session("b",rnd,ids[1],5)
    run_b = store.add_run("b",1,7.5342,100.,107.5342)
    store.review(run_b,"valid","Confirmed")
    store.end_session("b")
    reopened = TournamentStore(store.path)
    assert [r["rank"] for r in reopened.leaderboard(rnd)] == [1,1,None]
    reopened.review(run_b,"invalid","False detection")
    assert [r["rank"] for r in reopened.leaderboard(rnd)] == [1,None,None]
    result = tmp_path / "round.xlsx"
    reopened.export(rnd,result)
    wb = load_workbook(result)
    assert wb.sheetnames == ["Leaderboard","Runs","Audit"]
    assert wb["Audit"].max_row == 4
    assert wb["Runs"].max_row == 3
    assert wb["Runs"]["E2"].value == pytest.approx(7.5341)
    wb.close()


def test_abandoned_session_keeps_measured_runs(tmp_path):
    store,event,rnd,ids = fixture_store(tmp_path)
    store.begin_session("crash",rnd,ids[0],5)
    store.add_run("crash",1,3.2,1.,4.2)
    reopened = TournamentStore(store.path)
    assert reopened.open_sessions()[0]["id"] == "crash"
    reopened.end_session("crash",interrupted=True)
    assert reopened.queue(rnd)[0]["status"] == "Interrupted"
    assert len(reopened.runs(rnd)) == 1


def test_invalid_import_is_atomic(tmp_path):
    store,event,rnd,ids = fixture_store(tmp_path)
    wb = Workbook()
    wb.active.append(["Team"])
    wb.active.append(["New"])
    wb.active.append(["=1+1"])
    path = tmp_path / "bad.xlsx"
    wb.save(path)
    with pytest.raises(ValueError):
        store.import_teams(event,path)
    assert len(store.queue(rnd)) == 3
