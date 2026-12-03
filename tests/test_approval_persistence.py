#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test approval and rejection workflow with SQLite persistence.

This test creates a REAL workflow that:
1. Starts an agent that requires approval
2. Saves state to SQLite (AWAITING_APPROVAL)
3. Reloads the state from SQLite
4. Tests both approval and rejection flows
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent import start_agent, resume_after_approval, load_run, RunStatus
from backend.agent.tools import _build_registry
import backend.agent.orchestrator as orch


class FakeResponse:
    def __init__(self, content):
        self.json_data = {"message": {"content": content}}
        self.status_code = 200
    
    def json(self):
        return self.json_data
    
    def raise_for_status(self):
        pass


class FakeRequests:
    class exceptions:
        class RequestException(Exception):
            pass
    
    def __init__(self, plan=None, think=None, complete=None):
        self.call_count = 0
        self.responses = [
            plan or '[{"step":1,"goal":"Generate report","tool":"generate_report"}]',
            # For inputs-only response (plan-following mode)
            '{"title":"Test Report","sections":[{"heading":"Introduction","body":"Test body"}]}',
            # Task complete
            "DONE",
            # Final synthesis
            "Report generated successfully."
        ]
        self.response_index = 0
    
    @staticmethod
    def post(url, json=None, timeout=None, **kw):
        req = FakeRequests._instance
        response = req.responses[min(req.response_index, len(req.responses)-1)]
        req.response_index += 1
        return FakeResponse(response)


def test_approval_workflow():
    """Test approval gate with SQLite persistence and reload."""
    print("\n1. Testing APPROVAL workflow...")
    
    # Monkeypatch requests
    reg = _build_registry()
    FakeRequests._instance = FakeRequests()
    
    import requests as rq
    old_requests = orch._requests
    try:
        orch._requests = type("R", (), {
            "post": staticmethod(FakeRequests.post),
            "exceptions": rq.exceptions
        })()
        
        # Start agent - should hit approval gate
        state = start_agent("Generate a report", registry=reg)
        
        assert state.status == RunStatus.AWAITING_APPROVAL
        assert state.pending_approval is not None
        assert state.pending_approval["tool"] == "generate_report"
        print(f"[OK] Agent paused at approval gate: {state.pending_approval['tool']}")
        
        run_id = state.run_id
        
        # Reload from database to verify persistence
        loaded = load_run(run_id)
        assert loaded is not None
        assert loaded.status == RunStatus.AWAITING_APPROVAL
        assert loaded.pending_approval is not None
        assert loaded.pending_approval["tool"] == "generate_report"
        print(f"[OK] State reloaded from SQLite with pending_approval intact")
        
        # Now APPROVE and continue
        resumed = resume_after_approval(run_id, approved=True, registry=reg)
        
        assert resumed.status in (RunStatus.COMPLETED, RunStatus.RUNNING)
        assert len(resumed.steps) > 0
        # Find the generate_report step
        report_step = next((s for s in resumed.steps if s.tool_name == "generate_report"), None)
        assert report_step is not None
        assert report_step.status == "success"
        print(f"[OK] Approval granted, tool executed: {report_step.tool_name}")
        
        # Verify pending_approval was cleared
        final = load_run(run_id)
        assert final.pending_approval is None
        print(f"[OK] pending_approval cleared after execution")
        
    finally:
        orch._requests = old_requests
    
    print("[PASS] Approval workflow test PASSED\n")


def test_rejection_workflow():
    """Test rejection with SQLite persistence."""
    print("2. Testing REJECTION workflow...")
    
    reg = _build_registry()
    FakeRequests._instance = FakeRequests()
    
    import requests as rq
    old_requests = orch._requests
    try:
        orch._requests = type("R", (), {
            "post": staticmethod(FakeRequests.post),
            "exceptions": rq.exceptions
        })()
        
        # Start agent - should hit approval gate
        state = start_agent("Generate a report", registry=reg)
        
        assert state.status == RunStatus.AWAITING_APPROVAL
        run_id = state.run_id
        print(f"[OK] Agent paused at approval gate")
        
        # Reload from database
        loaded = load_run(run_id)
        assert loaded.pending_approval is not None
        print(f"[OK] State reloaded with pending_approval")
        
        # Now REJECT
        resumed = resume_after_approval(run_id, approved=False, registry=reg)
        
        # Find the skipped step
        skipped = next((s for s in resumed.steps if s.status == "skipped"), None)
        assert skipped is not None
        assert skipped.tool_name == "generate_report"
        assert "rejected" in skipped.observation.lower()
        print(f"[OK] Rejection created skipped step: {skipped.observation}")
        
        # Verify pending_approval was cleared
        final = load_run(run_id)
        assert final.pending_approval is None
        print(f"[OK] pending_approval cleared after rejection")
        
    finally:
        orch._requests = old_requests
    
    print("[PASS] Rejection workflow test PASSED\n")


if __name__ == "__main__":
    print("=" * 70)
    print("APPROVAL & REJECTION PERSISTENCE TESTS")
    print("=" * 70)
    
    test_approval_workflow()
    test_rejection_workflow()
    
    print("=" * 70)
    print("ALL APPROVAL PERSISTENCE TESTS PASSED")
    print("=" * 70)
