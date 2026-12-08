#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test SQLite schema migration for pending_approval column.

Verifies that:
1. Old databases without pending_approval can be safely migrated
2. Existing workflow records are preserved
3. New workflows can save pending_approval
4. Old workflows load with pending_approval=None
"""

import sys
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent.state import AgentState, RunStatus, save_run, load_run, list_runs


def test_migration_from_old_schema():
    """Create an old-schema database, verify migration adds column safely."""
    with tempfile.TemporaryDirectory() as tmpdir:
        old_db = Path(tmpdir) / "old_sovereign.db"
        
        # Create OLD schema (without pending_approval)
        conn = sqlite3.connect(str(old_db))
        conn.execute("""
            CREATE TABLE agent_runs (
                run_id        TEXT PRIMARY KEY,
                user_request  TEXT NOT NULL,
                status        TEXT NOT NULL DEFAULT 'running',
                plan          TEXT DEFAULT '[]',
                steps         TEXT DEFAULT '[]',
                sources       TEXT DEFAULT '[]',
                final_response TEXT DEFAULT '',
                validation    TEXT DEFAULT '',
                error         TEXT DEFAULT '',
                created_at    TEXT NOT NULL,
                updated_at    TEXT NOT NULL
            )
        """)
        
        # Insert a record with OLD schema
        conn.execute("""
            INSERT INTO agent_runs 
            (run_id, user_request, status, created_at, updated_at)
            VALUES ('old-123', 'Test task', 'completed', '2026-12-01T12:00:00', '2026-12-01T12:05:00')
        """)
        conn.commit()
        conn.close()
        
        # Verify old record exists
        conn = sqlite3.connect(str(old_db))
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT run_id, user_request FROM agent_runs WHERE run_id='old-123'")
        row = cursor.fetchone()
        assert row["run_id"] == "old-123"
        assert row["user_request"] == "Test task"
        
        # Check columns BEFORE migration
        cursor = conn.execute("PRAGMA table_info(agent_runs)")
        columns_before = {row[1] for row in cursor.fetchall()}
        assert "pending_approval" not in columns_before
        print(f"[OK] OLD schema has {len(columns_before)} columns (no pending_approval)")
        
        conn.close()
        
        # NOW apply migration by importing with new code
        import backend.agent.state as state_module
        original_db = state_module._DB
        try:
            state_module._DB = old_db
            
            # This should trigger _migrate()
            conn = state_module._conn()
            
            # Check columns AFTER migration
            cursor = conn.execute("PRAGMA table_info(agent_runs)")
            columns_after = {row[1] for row in cursor.fetchall()}
            assert "pending_approval" in columns_after
            print(f"[OK] MIGRATED schema has {len(columns_after)} columns (pending_approval added)")
            
            # Verify old record still exists and loads
            cursor = conn.execute("SELECT * FROM agent_runs WHERE run_id='old-123'")
            row = cursor.fetchone()
            assert row["run_id"] == "old-123"
            assert row["user_request"] == "Test task"
            # pending_approval should be NULL for old records
            assert row["pending_approval"] is None
            print(f"[OK] Old record preserved: {row['run_id']}")
            
            conn.close()
        finally:
            state_module._DB = original_db
        
        print("[PASS] Migration test PASSED")


def test_pending_approval_persistence():
    """Verify pending_approval is saved and restored correctly."""
    import backend.agent.state as state_module
    from datetime import datetime, timezone
    
    # Create a new state with pending_approval
    state = AgentState(
        run_id="test-pending-123",
        user_request="Test approval",
        status=RunStatus.AWAITING_APPROVAL,
        pending_approval={"tool": "generate_report", "inputs": {"title": "Test"}},
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        updated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    
    # Save it
    save_run(state)
    print(f"[OK] Saved state with pending_approval: {state.pending_approval}")
    
    # Reload it
    loaded = load_run("test-pending-123")
    assert loaded is not None
    assert loaded.pending_approval is not None
    assert loaded.pending_approval["tool"] == "generate_report"
    assert loaded.pending_approval["inputs"]["title"] == "Test"
    print(f"[OK] Loaded state with pending_approval: {loaded.pending_approval}")
    
    # Clear pending_approval and save again
    loaded.pending_approval = None
    loaded.status = RunStatus.COMPLETED
    save_run(loaded)
    
    # Reload and verify it's None
    final = load_run("test-pending-123")
    assert final.pending_approval is None
    assert final.status == RunStatus.COMPLETED
    print(f"[OK] Cleared pending_approval persisted correctly")
    
    print("[PASS] Pending approval persistence test PASSED")


if __name__ == "__main__":
    print("=" * 70)
    print("MIGRATION & PERSISTENCE TESTS")
    print("=" * 70)
    
    print("\n1. Testing migration from old schema...")
    test_migration_from_old_schema()
    
    print("\n2. Testing pending_approval persistence...")
    test_pending_approval_persistence()
    
    print("\n" + "=" * 70)
    print("ALL MIGRATION TESTS PASSED")
    print("=" * 70)
