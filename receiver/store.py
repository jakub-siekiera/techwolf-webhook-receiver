"""SQLite stand-in for the customer's data warehouse.

events:   one row per event id (deduplication; delivery is at-least-once)
entities: latest known state per (tenant, entity, external_id)
"""
import json
import sqlite3
import threading


class Store:
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, tenant TEXT, type TEXT, time TEXT,
                data TEXT, status TEXT DEFAULT 'received', error TEXT,
                received_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS entities (
                tenant TEXT, entity TEXT, external_id TEXT, event_time TEXT,
                deleted INTEGER DEFAULT 0, state TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (tenant, entity, external_id));
            """)

    def record_event(self, event_id: str, tenant: str, type_: str, time: str, data: dict) -> bool:
        """Returns False if this event id was already seen."""
        with self._lock:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO events (id, tenant, type, time, data) VALUES (?,?,?,?,?)",
                (event_id, tenant, type_, time, json.dumps(data)))
            self._db.commit()
            return cur.rowcount == 1

    def mark(self, event_id: str, status: str, error: str | None = None) -> None:
        with self._lock:
            self._db.execute("UPDATE events SET status=?, error=? WHERE id=?", (status, error, event_id))
            self._db.commit()

    def upsert(self, tenant: str, entity: str, external_id: str, event_time: str,
               state: dict | None, deleted: bool = False) -> bool:
        """Writes only if this event is not older than what we hold (ordering is not guaranteed)."""
        with self._lock:
            row = self._db.execute(
                "SELECT event_time FROM entities WHERE tenant=? AND entity=? AND external_id=?",
                (tenant, entity, external_id)).fetchone()
            if row and row[0] and event_time and event_time < row[0]:
                return False
            self._db.execute(
                "INSERT INTO entities (tenant, entity, external_id, event_time, deleted, state) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(tenant, entity, external_id) DO UPDATE SET "
                "event_time=excluded.event_time, deleted=excluded.deleted, state=excluded.state, "
                "updated_at=CURRENT_TIMESTAMP",
                (tenant, entity, external_id, event_time, int(deleted), json.dumps(state)))
            self._db.commit()
            return True

    def entity(self, tenant: str, entity: str, external_id: str) -> dict | None:
        row = self._db.execute(
            "SELECT state, deleted, event_time FROM entities WHERE tenant=? AND entity=? AND external_id=?",
            (tenant, entity, external_id)).fetchone()
        if not row:
            return None
        return {"state": json.loads(row[0]), "deleted": bool(row[1]), "event_time": row[2]}

    def event_status(self, event_id: str) -> str | None:
        row = self._db.execute("SELECT status FROM events WHERE id=?", (event_id,)).fetchone()
        return row[0] if row else None
