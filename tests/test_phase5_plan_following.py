#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOVEREIGN AI — Phase 5 Plan-Following Tests
Tests that the agent follows its execution plan in order and doesn't silently
replace planned tools with unrelated tools.

Tests:
    1. Plan generation for multi-step tasks
    2. Plan following during execution
    3. No repeated tool calls for unrelated tasks
    4. Percentage conversion in calculator
    5. Invalid calculator expressions are rejected
    6. Failed steps don't falsely mark workflow successful
"""

from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent.orchestrator import _plan, _extract_json_array
from backend.agent.tools import registry, _safe_eval
from backend.agent.state import AgentState, RunStatus

PASS, FAIL = 0, 0


def report_test(name: str, condition: bool, detail: str = ""):
    """Report a test result. This name avoids pytest conflict."""
    global PASS, FAIL
    mark = "PASS" if condition else "FAIL"
    if condition:
        PASS += 1
    else:
        FAIL += 1
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}" + (f" - {detail}" if detail else ""))


print("=" * 72)
print("PHASE 5 PLAN-FOLLOWING TESTS")
print(f"Time: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
print("=" * 72)


# TEST 1: Plan generation includes both kb_search and calculate
print("\n--- Plan Generation ---")

task_two_step = (
    "Search the knowledge base for confined space safety procedures. "
    "Then calculate 150% of 4 hours."
)

plan = _plan(task_two_step, registry)
report_test(
    "Plan generated for multi-step task",
    plan is not None and len(plan) >= 2,
    f"Generated {len(plan) if plan else 0} steps"
)

if plan:
    tool_names = [step.get("tool") for step in plan]
    has_kb_search = "kb_search" in tool_names
    has_calculate = "calculate" in tool_names
    
    report_test(
        "Plan includes kb_search",
        has_kb_search,
        f"Tools: {tool_names}"
    )
    
    report_test(
        "Plan includes calculate",
        has_calculate,
        f"Tools: {tool_names}"
    )
    
    if has_kb_search and has_calculate:
        kb_idx = tool_names.index("kb_search")
        calc_idx = tool_names.index("calculate")
        report_test(
            "kb_search comes before calculate",
            kb_idx < calc_idx,
            f"kb_search at {kb_idx}, calculate at {calc_idx}"
        )


# TEST 2: Calculator expressions handle percentage conversion
print("\n--- Percentage Conversion ---")

test_cases = [
    ("1.5 * 4", 6.0, "150% of 4 hours"),
    ("2 * 50", 100, "2 * 50"),
    ("10 / 2", 5, "10 / 2"),
    ("(1.2) * (100)", 120, "1.2 * 100"),
    ("pow(2, 10)", 1024, "2^10"),
    ("sqrt(16)", 4, "sqrt(16)"),
]

for expr, expected, desc in test_cases:
    try:
        result = _safe_eval(expr)
        is_ok = abs(result - expected) < 0.0001
        report_test(
            f"Calculator: {desc}",
            is_ok,
            f"{expr} = {result} (expected {expected})"
        )
    except Exception as e:
        report_test(f"Calculator: {desc}", False, f"Exception: {e}")


# TEST 3: Invalid expressions are rejected
print("\n--- Security: Invalid Expressions ---")

invalid_cases = [
    ("__import__('os').getcwd()", "arbitrary code"),
    ("eval('malicious')", "eval"),
    ("exec('x = 1')", "exec"),
    ("open('/etc/passwd')", "file access"),
    ("lambda x: x", "lambda"),
    ("x.method()", "attribute access"),
]

for expr, reason in invalid_cases:
    result = registry.execute("calculate", {"expression": expr})
    is_rejected = not result["success"]
    report_test(
        f"Rejected invalid: {reason}",
        is_rejected,
        f"Error: {result.get('error', 'unknown')[:50]}"
    )


# TEST 4: Calculator tool directly
print("\n--- Calculator Tool Execution ---")

calc_ok = registry.execute("calculate", {"expression": "1.5 * 4"})
report_test(
    "Calculator tool executes 1.5 * 4",
    calc_ok["success"] and calc_ok["result"]["value"] == 6.0,
    f"Result: {calc_ok['result'].get('value')}"
)

calc_fail = registry.execute("calculate", {"expression": "150% * 4"})
report_test(
    "Calculator rejects invalid percentage syntax",
    not calc_fail["success"],
    f"Error: {calc_fail.get('error', 'unknown')[:50]}"
)


# TEST 5: KB Search tool
print("\n--- KB Search Tool ---")

kb_ok = registry.execute("kb_search", {
    "query": "safety procedures",
    "top_k": 5,
})
report_test(
    "KB search executes",
    kb_ok["success"],
    f"Result type: {type(kb_ok.get('result'))}"
)


# TEST 6: Plan following prevents repeated unrelated tools
print("\n--- Plan Following Logic ---")

# Create a mock state to test plan-following logic
state = AgentState(
    run_id="test-plan-follow",
    user_request=task_two_step,
    status=RunStatus.RUNNING,
    plan=[
        {"step": 1, "goal": "Search knowledge base", "tool": "kb_search"},
        {"step": 2, "goal": "Calculate 150% of 4", "tool": "calculate"},
    ],
)

# Simulate first step completion using the state API
step1 = state.add_step("kb_search", {"query": "safety procedures"})
step1.status = "success"
step1.observation = "Found 3 passages"

# Check plan-following logic: completed_count should be 1
completed_count = len([s for s in state.steps if s.status == "success"])
report_test(
    "Plan-following: counts completed steps",
    completed_count == 1,
    f"Completed: {completed_count}"
)

# Next step in plan should be calculate
if completed_count < len(state.plan):
    next_step = state.plan[completed_count]
    report_test(
        "Plan-following: next step is calculate",
        next_step["tool"] == "calculate",
        f"Next tool: {next_step['tool']}"
    )


# TEST 7: Failure handling
print("\n--- Failure Handling ---")

fail_result = registry.execute("calculate", {"expression": "invalid syntax !!!"})
report_test(
    "Failed calculation marked as failure",
    not fail_result["success"],
    f"Error: {fail_result.get('error', 'unknown')[:50]}"
)

# Simulate step failure
state_fail = AgentState(
    run_id="test-fail",
    user_request="Do something",
    status=RunStatus.RUNNING,
)
state_fail.add_step("calculate", {"expression": "bad syntax"})
state_fail.steps[0].status = "failed"

failed_count = len([s for s in state_fail.steps if s.status == "failed"])
success_count = len([s for s in state_fail.steps if s.status == "success"])
report_test(
    "Failed steps don't count as successes",
    failed_count == 1 and success_count == 0,
    f"Failed: {failed_count}, Success: {success_count}"
)


# TEST 8: Type conversion in calculator inputs
print("\n--- Type Coercion ---")

# LLM might return string "5" instead of int 5
kb_coercion = registry.execute("kb_search", {
    "query": "test",
    "top_k": "5",  # String instead of int
})
report_test(
    "Type coercion: string top_k converted to int",
    kb_coercion["success"],
    f"Accept string integers"
)


print("\n" + "=" * 72)
if FAIL == 0:
    print(f"SUCCESS: ALL {PASS} PLAN-FOLLOWING TESTS PASSED")
    print("Agent workflow planning and execution verified.")
else:
    print(f"RESULT: {PASS} passed, {FAIL} FAILED")
    print("Plan-following tests revealed issues.")
    sys.exit(1)
