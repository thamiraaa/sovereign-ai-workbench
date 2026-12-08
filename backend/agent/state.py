"""
SOVEREIGN AI — Agent State Management  (Phase 5)
Defines the structured state model for agent runs and persists workflow
history locally in SQLite. No cloud storage.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)
_DB: Path = config.agent.agent_db


# ── Status constants ──────────────────────────────────────────────────────────

class RunStatus:
    RUNNING           = "running"
    COMPLETED         = "completed"
    FAILED            = "failed"
    CANCELLED         = "cancelled"
    AWAITING_APPROVAL = "awaiting_approval"


# ── Step record ───────────────────────────────────────────────────────────────

@dataclass
class StepRecord:
    step_number:  int
    tool_name:    str
    tool_input:   dict
    tool_output:  dict        = field(default_factory=dict)
    observation:  str         = ""
    status:       str         = "pending"   # pending | success | failed | skipped
    started_at:   str         = ""
    finished_at:  str         = ""

    @property
    def duration_seconds(self) -> float | None:
        if not self.started_at or not self.finished_at:
            return None
        try:
            t0 = datetime.fromisoformat(self.started_at)
            t1 = datetime.fromisoformat(self.finished_at)
            return round(max(0.0, (t1 - t0).total_seconds()), 2)
        except Exception:
            return None


# ── Main agent state ──────────────────────────────────────────────────────────

@dataclass
class AgentState:
    run_id:          str
    user_request:    str
    plan:            list[dict]       = field(default_factory=list)
    steps:           list[StepRecord] = field(default_factory=list)
    current_step:    int              = 0
    final_response:  str              = ""
    validation:      str              = ""
    status:          str              = RunStatus.RUNNING
    error:           str              = ""
    sources:         list[dict]       = field(default_factory=list)
    pending_approval: dict | None     = None   # tool call waiting for human
    created_at:      str              = ""
    updated_at:      str              = ""

    @property
    def is_terminal(self) -> bool:
        return self.status in (RunStatus.COMPLETED, RunStatus.FAILED,
                               RunStatus.CANCELLED)

    @property
    def needs_approval(self) -> bool:
        return self.status == RunStatus.AWAITING_APPROVAL

    @property
    def duration_seconds(self) -> float | None:
        if not self.created_at or not self.updated_at:
            return None
        try:
            t0 = datetime.fromisoformat(self.created_at)
            t1 = datetime.fromisoformat(self.updated_at)
            return round(max(0.0, (t1 - t0).total_seconds()), 2)
        except Exception:
            return None

    def add_step(self, tool_name: str, tool_input: dict) -> StepRecord:
        step = StepRecord(
            step_number=len(self.steps),
            tool_name=tool_name,
            tool_input=tool_input,
            started_at=_now(),
        )
        self.steps.append(step)
        return step

    def complete_step(self, step: StepRecord, output: dict, observation: str) -> None:
        step.tool_output  = output
        step.observation  = observation
        step.finished_at  = _now()
        step.status       = "success" if output.get("success") else "failed"
        self.current_step = len(self.steps)
        self.updated_at   = _now()

    def add_sources(self, sources: list[dict]) -> None:
        seen = {s.get("ref") for s in self.sources}
        for s in sources:
            if s.get("ref") not in seen:
                self.sources.append(s)
                seen.add(s.get("ref"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ── SQLite persistence ────────────────────────────────────────────────────────

_DDL = """
CREATE TABLE IF NOT EXISTS agent_runs (
    run_id        TEXT PRIMARY KEY,
    user_request  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'running',
    plan          TEXT DEFAULT '[]',
    steps         TEXT DEFAULT '[]',
    sources       TEXT DEFAULT '[]',
    final_response TEXT DEFAULT '',
    validation    TEXT DEFAULT '',
    error         TEXT DEFAULT '',
    pending_approval TEXT DEFAULT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_created ON agent_runs(created_at);
"""


def _conn():
    from backend.db_encryption import connect_db
    c = connect_db(_DB)
    c.executescript(_DDL)
    _migrate(c)
    c.commit()
    return c


def _migrate(c: sqlite3.Connection) -> None:
    """Idempotent schema migrations for backward compatibility."""
    # Migration 1: Add pending_approval column if it doesn't exist
    cursor = c.execute("PRAGMA table_info(agent_runs)")
    columns = {row[1] for row in cursor.fetchall()}
    if "pending_approval" not in columns:
        _log.info("Migrating agent_runs: adding pending_approval column")
        c.execute("ALTER TABLE agent_runs ADD COLUMN pending_approval TEXT DEFAULT NULL")
        c.commit()


def new_run(user_request: str) -> AgentState:
    """Create a new AgentState, persist it, and return it."""
    now   = _now()
    state = AgentState(
        run_id       = str(uuid.uuid4()),
        user_request = user_request,
        created_at   = now,
        updated_at   = now,
    )
    _upsert(state)
    return state


def save_run(state: AgentState) -> None:
    """Persist current state (insert or update)."""
    state.updated_at = _now()
    _upsert(state)


def load_run(run_id: str) -> AgentState | None:
    """Load a run from the database. Returns None if not found."""
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (run_id,)
            ).fetchone()
        return _row_to_state(row) if row else None
    except Exception as exc:
        _log.error("load_run failed for %s: %s", run_id, exc)
        return None


def list_runs(limit: int = 50) -> list[dict]:
    """Return summary rows for recent runs (newest first)."""
    try:
        with _conn() as c:
            rows = c.execute(
                """SELECT run_id, user_request, status, created_at, updated_at
                   FROM agent_runs ORDER BY created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        _log.error("list_runs failed: %s", exc)
        return []


def cancel_run(run_id: str) -> bool:
    """Mark a run as cancelled. Returns True on success."""
    try:
        with _conn() as c:
            c.execute(
                "UPDATE agent_runs SET status=?, updated_at=? WHERE run_id=?",
                (RunStatus.CANCELLED, _now(), run_id),
            )
            c.commit()
        return True
    except Exception as exc:
        _log.error("cancel_run failed for %s: %s", run_id, exc)
        return False


# ── Helpers ───────────────────────────────────────────────────────────────────

def _upsert(state: AgentState) -> None:
    try:
        with _conn() as c:
            c.execute(
                """INSERT INTO agent_runs
                   (run_id, user_request, status, plan, steps, sources,
                    final_response, validation, error, pending_approval, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(run_id) DO UPDATE SET
                   status=excluded.status, plan=excluded.plan,
                   steps=excluded.steps, sources=excluded.sources,
                   final_response=excluded.final_response,
                   validation=excluded.validation, error=excluded.error,
                   pending_approval=excluded.pending_approval,
                   updated_at=excluded.updated_at""",
                (
                    state.run_id,
                    state.user_request,
                    state.status,
                    json.dumps(state.plan),
                    json.dumps([vars(s) for s in state.steps]),
                    json.dumps(state.sources),
                    state.final_response,
                    state.validation,
                    state.error,
                    json.dumps(state.pending_approval) if state.pending_approval else None,
                    state.created_at,
                    state.updated_at,
                ),
            )
            c.commit()
    except Exception as exc:
        _log.error("_upsert failed for run_id=%s: %s", state.run_id, exc)


def _row_to_state(row: sqlite3.Row) -> AgentState:
    raw_steps = json.loads(row["steps"] or "[]")
    # Backwards-compat: state stores steps as a list under "plan" key,
    # and actual executed steps under "steps" key.
    # The "steps" column actually holds the executed StepRecord list.
    steps = []
    for s in raw_steps:
        # Allow either "step_number" (current) or "step" (legacy key)
        if "step" in s and "step_number" not in s:
            s = dict(s)
            s["step_number"] = s.pop("step")
        try:
            steps.append(StepRecord(**s))
        except TypeError:
            # Silently skip malformed step records
            pass
    pending_str = None
    try:
        pending_str = row["pending_approval"]
    except (IndexError, KeyError):
        pending_str = None
    pending = None
    if pending_str:
        try:
            pending = json.loads(pending_str)
        except (json.JSONDecodeError, TypeError):
            pending = None
    return AgentState(
        run_id         = row["run_id"],
        user_request   = row["user_request"],
        status         = row["status"],
        plan           = json.loads(row["plan"] or "[]"),
        steps          = steps,
        sources        = json.loads(row["sources"] or "[]"),
        final_response = row["final_response"] or "",
        validation     = row["validation"] or "",
        error          = row["error"] or "",
        pending_approval = pending,
        current_step   = len(steps),
        created_at     = row["created_at"],
        updated_at     = row["updated_at"],
    )
