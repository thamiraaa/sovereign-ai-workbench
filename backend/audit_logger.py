"""
SOVEREIGN AI - Audit Logger
SQLite-backed audit trail for all platform actions.
"""

import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path

from backend.configuration import config

DB_PATH = config.paths.audit_db


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT    NOT NULL,
            category  TEXT    NOT NULL,
            action    TEXT    NOT NULL,
            detail    TEXT,
            status    TEXT    DEFAULT 'ok'
        )
    """)
    conn.commit()
    return conn


def log_event(category: str, action: str, detail: dict | str | None = None, status: str = "ok") -> None:
    """Insert one audit record. Silently ignores DB errors to never crash the caller."""
    try:
        detail_str = json.dumps(detail) if isinstance(detail, dict) else (detail or "")
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO audit_log (timestamp, category, action, detail, status) VALUES (?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), category, action, detail_str, status),
            )
    except Exception:
        pass


def get_recent_events(limit: int = 200) -> list[dict]:
    """Return the most recent audit records as a list of dicts."""
    try:
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, timestamp, category, action, detail, status "
                "FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"id": r[0], "timestamp": r[1], "category": r[2],
             "action": r[3], "detail": r[4], "status": r[5]}
            for r in rows
        ]
    except Exception:
        return []


def export_csv(path: Path) -> None:
    """Export full audit log to CSV."""
    import csv
    events = get_recent_events(limit=100_000)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "timestamp", "category", "action", "detail", "status"])
        writer.writeheader()
        writer.writerows(events)
