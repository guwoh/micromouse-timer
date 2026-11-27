"""Local tournament records. Only the GUI thread writes; detection stays independent."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import math
import sqlite3

from openpyxl import Workbook, load_workbook


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def clean_name(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 120:
        raise ValueError("Enter a name of 1–120 characters.")
    return value.strip()


class TournamentStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise ValueError("Database was created by a newer app.")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS teams (
                    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
                    name TEXT NOT NULL COLLATE NOCASE, position INTEGER NOT NULL,
                    UNIQUE(event_id,name));
                CREATE TABLE IF NOT EXISTS rounds (
                    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
                    name TEXT NOT NULL COLLATE NOCASE, duration INTEGER NOT NULL CHECK(duration BETWEEN 1 AND 180),
                    UNIQUE(event_id,name));
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, round_id INTEGER NOT NULL REFERENCES rounds(id),
                    team_id INTEGER NOT NULL REFERENCES teams(id), started_at TEXT NOT NULL,
                    duration INTEGER NOT NULL, ended_at TEXT, status TEXT NOT NULL DEFAULT 'open'
                    CHECK(status IN ('open','complete','interrupted')));
                CREATE UNIQUE INDEX IF NOT EXISTS one_open_session ON sessions(status) WHERE status='open';
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
                    run_no INTEGER NOT NULL, elapsed_s REAL NOT NULL CHECK(elapsed_s>0),
                    capture_start REAL NOT NULL, capture_finish REAL NOT NULL,
                    measured_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','valid','invalid')), UNIQUE(session_id,run_no));
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
                    old_status TEXT NOT NULL, new_status TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL);
                PRAGMA user_version=1;
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=0.25)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def rows(self, sql, args=()):
        with self.db() as db:
            return [dict(row) for row in db.execute(sql, args)]

    def create_event(self, name):
        with self.db() as db:
            return db.execute("INSERT INTO events(name,created_at) VALUES (?,?)",
                              (clean_name(name), utc_now())).lastrowid

    def events(self):
        return self.rows("SELECT * FROM events ORDER BY id DESC")

    def create_round(self, event, name, duration):
        if not 1 <= int(duration) <= 180:
            raise ValueError("Duration must be 1–180 minutes.")
        with self.db() as db:
            return db.execute("INSERT INTO rounds(event_id,name,duration) VALUES (?,?,?)",
                              (event, clean_name(name), int(duration))).lastrowid

    def rounds(self, event):
        return self.rows("SELECT * FROM rounds WHERE event_id=? ORDER BY id", (event,))

    def add_teams(self, event, names):
        names = [clean_name(name) for name in names]
        if not names:
            raise ValueError("No team names found.")
        if len(names) > 2000:
            raise ValueError("Import at most 2,000 teams at a time.")
        with self.db() as db:
            pos = db.execute("SELECT COALESCE(MAX(position),0) FROM teams WHERE event_id=?", (event,)).fetchone()[0]
            added = 0
            for name in names:
                cursor = db.execute("INSERT OR IGNORE INTO teams(event_id,name,position) VALUES (?,?,?)",
                                    (event, name, pos + 1))
                if cursor.rowcount:
                    added += 1
                    pos += 1
        return added, len(names) - added

    def import_teams(self, event, path):
        wb = load_workbook(path, read_only=True, data_only=False)
        try:
            rows = wb.active.iter_rows(values_only=True)
            headers = next(rows, ())
            column = next((i for i,h in enumerate(headers) if isinstance(h,str) and
                           h.strip().casefold() in ("team", "team name", "name", "tên đội")), None)
            if column is None:
                raise ValueError("First row must contain Team, Team Name, Name or Tên đội.")
            names = []
            for row in rows:
                value = row[column] if column < len(row) else None
                if value is None or value == "":
                    continue
                if not isinstance(value,str) or value.startswith("="):
                    raise ValueError("Team names must be plain text, not formulas or numbers.")
                names.append(value)
                if len(names) > 2000:
                    raise ValueError("Import at most 2,000 teams at a time.")
            return self.add_teams(event,names)
        finally:
            wb.close()

    def queue(self, round_id):
        return self.rows("""
            SELECT t.id,t.name,t.position,
              CASE WHEN EXISTS(SELECT 1 FROM sessions s WHERE s.round_id=r.id AND s.team_id=t.id AND s.status='open') THEN 'Open'
                   WHEN EXISTS(SELECT 1 FROM sessions s WHERE s.round_id=r.id AND s.team_id=t.id AND s.status='complete') THEN 'Complete'
                   WHEN EXISTS(SELECT 1 FROM sessions s WHERE s.round_id=r.id AND s.team_id=t.id AND s.status='interrupted') THEN 'Interrupted'
                   ELSE 'Waiting' END AS status
            FROM rounds r JOIN teams t ON t.event_id=r.event_id WHERE r.id=?
            ORDER BY t.position,t.id""", (round_id,))

    def move_team(self, event, team, direction):
        with self.db() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM teams WHERE event_id=? ORDER BY position,id",(event,))]
            index = ids.index(team)
            other = index + direction
            if 0 <= other < len(ids):
                ids[index], ids[other] = ids[other], ids[index]
                db.executemany("UPDATE teams SET position=? WHERE id=?", [(i+1,t) for i,t in enumerate(ids)])

    def begin_session(self, session_id, round_id, team_id, duration):
        with self.db() as db:
            match = db.execute("SELECT 1 FROM rounds r JOIN teams t ON t.event_id=r.event_id WHERE r.id=? AND t.id=?",
                               (round_id, team_id)).fetchone()
            if not match:
                raise ValueError("Team and round must belong to the same event.")
            if db.execute("SELECT 1 FROM sessions WHERE status='open'").fetchone():
                raise ValueError("An open session exists. Resolve it in Competition Manager first.")
            db.execute("INSERT INTO sessions(id,round_id,team_id,started_at,duration) VALUES (?,?,?,?,?)",
                       (session_id,round_id,team_id,utc_now(),duration))

    def end_session(self, session_id, interrupted=False):
        with self.db() as db:
            db.execute("UPDATE sessions SET status=?,ended_at=? WHERE id=? AND status='open'",
                       ("interrupted" if interrupted else "complete",utc_now(),session_id))

    def open_sessions(self):
        return self.rows("""SELECT s.id,t.name AS team,r.name AS round_name,s.started_at FROM sessions s
                          JOIN teams t ON t.id=s.team_id JOIN rounds r ON r.id=s.round_id WHERE s.status='open'""")

    def add_run(self, session_id, run_no, elapsed, start, finish):
        if (not all(v is not None and math.isfinite(v) for v in (elapsed,start,finish))
                or elapsed <= 0 or finish <= start or run_no < 1
                or not math.isclose(finish-start,elapsed,rel_tol=0,abs_tol=1e-6)):
            raise ValueError("Invalid measured timestamps.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT id,elapsed_s,capture_start,capture_finish FROM runs WHERE session_id=? AND run_no=?",
                               (session_id,run_no)).fetchone()
            if prior is not None:
                if tuple(prior)[1:] != (elapsed,start,finish):
                    raise ValueError("Run number already contains different measurements.")
                return prior["id"]
            session = db.execute("SELECT status FROM sessions WHERE id=?",(session_id,)).fetchone()
            if session is None or session["status"] != "open":
                raise ValueError("Cannot record a new run outside an open session.")
            db.execute("""INSERT INTO runs(session_id,run_no,elapsed_s,capture_start,capture_finish,measured_at)
                          VALUES (?,?,?,?,?,?) ON CONFLICT(session_id,run_no) DO NOTHING""",
                       (session_id,run_no,elapsed,start,finish,utc_now()))
            row = db.execute("SELECT id,elapsed_s,capture_start,capture_finish FROM runs WHERE session_id=? AND run_no=?",
                             (session_id,run_no)).fetchone()
            if tuple(row)[1:] != (elapsed,start,finish):
                raise ValueError("Run number already contains different measurements.")
            return row["id"]

    def runs(self, round_id):
        return self.rows("""SELECT v.*,t.name AS team FROM runs v JOIN sessions s ON s.id=v.session_id
                          JOIN teams t ON t.id=s.team_id WHERE s.round_id=? ORDER BY v.id""",(round_id,))

    def review(self, run_id, status, reason):
        if status not in ("valid","invalid") or not reason.strip():
            raise ValueError("Select a decision and give a reason.")
        with self.db() as db:
            row = db.execute("SELECT status FROM runs WHERE id=?",(run_id,)).fetchone()
            if row is None:
                raise ValueError("Run not found.")
            if row["status"] == status:
                return
            db.execute("UPDATE runs SET status=? WHERE id=?",(status,run_id))
            db.execute("INSERT INTO audit(run_id,old_status,new_status,reason,at) VALUES (?,?,?,?,?)",
                       (run_id,row["status"],status,reason.strip(),utc_now()))

    def leaderboard(self, round_id):
        result = self.rows("""
            SELECT t.name AS team,t.id AS team_id,
                   MIN(CASE WHEN v.status='valid' THEN ROUND(v.elapsed_s*1000) END) AS best_ms,
                   SUM(CASE WHEN v.status='valid' THEN 1 ELSE 0 END) AS valid_runs,
                   SUM(CASE WHEN v.status='pending' THEN 1 ELSE 0 END) AS pending_runs
            FROM rounds r JOIN teams t ON t.event_id=r.event_id
            LEFT JOIN sessions s ON s.round_id=r.id AND s.team_id=t.id
            LEFT JOIN runs v ON v.session_id=s.id
            WHERE r.id=? GROUP BY t.id ORDER BY best_ms IS NULL,best_ms,t.position,t.id""",(round_id,))
        prior, rank = None, None
        for index,row in enumerate(result,1):
            if row["best_ms"] is None:
                row["rank"] = None
            else:
                if row["best_ms"] != prior:
                    rank = index
                prior = row["best_ms"]
                row["rank"] = rank
        return result

    def export(self, round_id, path):
        wb = Workbook()
        def sheet(ws, headers, rows):
            ws.append(headers)
            for row in rows:
                ws.append(row)
                for cell in ws[ws.max_row]:
                    if isinstance(cell.value,str):
                        cell.data_type = "s"  # Treat user-supplied strings as literal data.
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
        ws = wb.active
        ws.title = "Leaderboard"
        sheet(ws, ["Rank","Team","Best (s)","Valid","Pending"],
              [(r["rank"],r["team"],None if r["best_ms"] is None else r["best_ms"]/1000,
                r["valid_runs"],r["pending_runs"]) for r in self.leaderboard(round_id)])
        sheet(wb.create_sheet("Runs"),["ID","Team","Session","Run","Measured (s)","Status","UTC","Capture start","Capture finish"],
              [(r["id"],r["team"],r["session_id"],r["run_no"],r["elapsed_s"],r["status"],r["measured_at"],
                r["capture_start"],r["capture_finish"]) for r in self.runs(round_id)])
        audit = self.rows("""SELECT a.* FROM audit a JOIN runs v ON v.id=a.run_id JOIN sessions s ON s.id=v.session_id
                            WHERE s.round_id=? ORDER BY a.id""",(round_id,))
        sheet(wb.create_sheet("Audit"),["Run ID","Old","New","Reason","UTC"],
              [(r["run_id"],r["old_status"],r["new_status"],r["reason"],r["at"]) for r in audit])
        wb.save(path)
