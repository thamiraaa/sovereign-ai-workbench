#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOVEREIGN AI — Phase 5 Plan-Following Tests
Supports both pytest execution (unit assertions) and standalone live execution.
"""

from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent.orchestrator import _plan, _extract_json_array, _strip_thinking
from backend.agent.tools import registry, _safe_eval
from backend.agent.state import AgentState, RunStatus


def test_calculator_percentage_and_math():
    assert abs(_safe_eval("1.5 * 4") - 6.0) < 0.0001
    assert _safe_eval("2 * 50") == 100
    assert _safe_eval("10 / 2") == 5
    assert _safe_eval("(1.2) * (100)") == 120
    assert _safe_eval("pow(2, 10)") == 1024
    assert _safe_eval("sqrt(16)") == 4


def test_calculator_rejects_unsafe_expressions():
    invalid_cases = [
        "__import__('os').getcwd()",
        "eval('malicious')",
        "exec('x = 1')",
        "open('/etc/passwd')",
        "lambda x: x",
        "x.method()",
        "150% * 4",
    ]
    for expr in invalid_cases:
        res = registry.execute("calculate", {"expression": expr})
        assert not res["success"], f"Expected rejection for {expr}"


def test_plan_following_state_tracking():
    state = AgentState(
        run_id="test-plan-follow",
        user_request="Search KB then calculate",
        status=RunStatus.RUNNING,
        plan=[
            {"step": 1, "goal": "Search knowledge base", "tool": "kb_search"},
            {"step": 2, "goal": "Calculate 150% of 4", "tool": "calculate"},
        ],
    )
    step1 = state.add_step("kb_search", {"query": "safety procedures"})
    step1.status = "success"
    step1.observation = "Found 3 passages"
    completed_count = len([s for s in state.steps if s.status == "success"])
    assert completed_count == 1
    assert state.plan[completed_count]["tool"] == "calculate"


def test_qwen3_thinking_stripped_from_json():
    raw = '<think>Let me plan this carefully.</think>\n[{"step":1,"goal":"Search","tool":"kb_search"}]'
    assert _strip_thinking(raw).startswith("[")
    parsed = _extract_json_array(raw)
    assert isinstance(parsed, list) and parsed[0]["tool"] == "kb_search"


def main() -> int:
    passed, failed = 0, 0

    def report_test(name: str, condition: bool, detail: str = ""):
        nonlocal passed, failed
        if condition:
            passed += 1
        else:
            failed += 1
        status = "PASS" if condition else "FAIL"
        print(f"[{status}] {name}" + (f" - {detail}" if detail else ""))

    print("=" * 72)
    print("PHASE 5 PLAN-FOLLOWING TESTS (LIVE)")
    print(f"Time: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print("=" * 72)

    task_two_step = (
        "Search the knowledge base for confined space safety procedures. "
        "Then calculate 150% of 4 hours."
    )
    plan = _plan(task_two_step, registry)
    report_test("Plan generated for multi-step task", plan is not None and len(plan) >= 2)
    if plan:
        tool_names = [step.get("tool") for step in plan]
        report_test("Plan includes kb_search", "kb_search" in tool_names, f"Tools: {tool_names}")
        report_test("Plan includes calculate", "calculate" in tool_names, f"Tools: {tool_names}")

    kb_ok = registry.execute("kb_search", {"query": "safety procedures", "top_k": "5"})
    report_test("KB search executes with coerced top_k", kb_ok["success"])

    print(f"\nRESULT: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
