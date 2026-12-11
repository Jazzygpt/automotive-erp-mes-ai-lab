"""SQLite persists captured samples until a database-level acknowledgement."""
import json
import sqlite3
from pathlib import Path
from .model import validate_sample, event_id, utc_now


class Outbox:
    def __init__(self, path, max_pending=50000):
        self.path = str(path)
        self.max_pending = max_pending
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, event TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0)")
            db.execute("CREATE TABLE IF NOT EXISTS cursors (source TEXT, session TEXT, seq INTEGER, PRIMARY KEY(source,session))")

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def capture(self, sample, endpoint, ua_status="Good"):
        validate_sample(sample)
        key = event_id(sample)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT event FROM events WHERE id=?", (key,)).fetchone()
            if existing:
                old = json.loads(existing[0])
                if any(old[k] != v for k, v in sample.items()):
                    raise ValueError("Conflicting payload for an existing source/session/sequence")
                return None
            cursor = db.execute("SELECT seq FROM cursors WHERE source=? AND session=?", (sample["source_id"], sample["session_id"])).fetchone()
            if cursor and sample["sequence"] <= cursor[0]:
                # Old subscription notifications/replays never create a new event.
                return None
            if db.execute("SELECT COUNT(*) FROM events WHERE confirmed=0").fetchone()[0] >= self.max_pending:
                raise RuntimeError("Outbox capacity reached; sample NOT captured. Restore MES delivery.")
            event = dict(sample, event_id=key, received_at=utc_now(), opcua_endpoint=endpoint,
                         ua_status=ua_status, baseline=cursor is None,
                         gap_before=0 if cursor is None else max(0, sample["sequence"] - cursor[0] - 1))
            db.execute("INSERT INTO events(id,event) VALUES (?,?)", (key, json.dumps(event, allow_nan=False)))
            db.execute("INSERT INTO cursors VALUES (?,?,?) ON CONFLICT(source,session) DO UPDATE SET seq=excluded.seq",
                       (sample["source_id"], sample["session_id"], sample["sequence"]))
            return event

    def pending(self, limit=25):
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT event FROM events WHERE confirmed=0 ORDER BY rowid LIMIT ?", (limit,))]

    def confirm(self, key):
        with self.connect() as db:
            db.execute("UPDATE events SET confirmed=1 WHERE id=?", (key,))
            db.execute("DELETE FROM events WHERE confirmed=1 AND rowid NOT IN (SELECT rowid FROM events WHERE confirmed=1 ORDER BY rowid DESC LIMIT 1000)")

    def counts(self):
        with self.connect() as db:
            pending = db.execute("SELECT COUNT(*) FROM events WHERE confirmed=0").fetchone()[0]
            confirmed = db.execute("SELECT COUNT(*) FROM events WHERE confirmed=1").fetchone()[0]
            return dict(pending=pending, retained_confirmed=confirmed)
