# Competition Manager (local SQLite)

Open **Competition** in the top bar. The original standalone timing workflow
remains available without creating a database. The management window can be
opened independently; timing continues when it is visible.

## Organize a round

1. Create a competition, then create a round and choose session minutes.
2. Add team names individually, or import an XLSX file. The first row must
   contain **Team**, **Team Name**, **Name**, or **Tên đội**. Values are plain
   text; blank cells are skipped and duplicate names (ASCII case-insensitive)
   are ignored. At most 2,000 entries per import.
3. Teams are shared by rounds in the same competition. Move up/down to change
   the event-wide queue order. Every round has a separate result list.
4. Select the team and click **Load selected team**. This returns to referee
   mode with the team and round duration filled in. Start the session manually,
   then arm/next run as usual. The app does not automatically start the next
   team or switch rounds.
5. Stop the session, or let it expire. Reopen Competition, select the next
   team and load it. To return to independent timing, use **Standalone timer**.

## Review and ranking

A completed timer measurement is saved with its full elapsed seconds and
capture timestamps, and initially has status **pending**. These timestamps
are from the acquisition clock, not a hardware exposure timestamp.
The referee screen shows measured times, not officially approved times.
Use **Run review** to confirm valid or invalidate a run and enter a reason.
Changes preserve the original measurement and create an audit record. A
decision can be changed with a new reason; measured values cannot be edited
through the UI.

Default rule: lowest confirmed valid run in the selected round, rounded
to milliseconds (half-up for positive times). Equal times share rank
(1, 1, 3); teams without valid runs are unranked. Pending/invalid runs do
not affect rank. This is a project default, not a claim about official
Micromouse competition rules. Other scoring rules and per-round team
eligibility are future work.

**Export round XLSX** produces Leaderboard, Runs and Audit sheets. Existing
per-session CSV/XLSX exports are retained as raw measurements; use the
round export for official review decisions.

## Persistence and recovery

The database is `data/competition.sqlite3` under the app data root:
`microtimer/data/` for a source checkout, or the user's app-data directory
for a packaged app. It is excluded from Git by existing ignore rules.
SQLite uses transactions and foreign keys, with one open managed session
per database. Use one app instance per database. Back up the database while
the app is closed, along with exports.

After a crash, an abandoned open session blocks the next managed session.
**Resolve interrupted session** marks it interrupted without deleting
recorded runs. Only do this when no other app instance is still using it.
If a database write fails, the timer keeps its CSV backup, warns in the
footer, and retries when recording another run or ending the session.
An unrecoverable database failure may require manually reconciling raw
CSV records; automatic historical CSV import is not implemented.

## Scope of this increment

- Local, single-referee management and a fixed ranking policy.
- No networking, livestream, OBS integration or public web server yet.
- No migration/import of historical timing CSVs (team XLSX import only).
- Not intended as a multi-user or multi-arena database.
