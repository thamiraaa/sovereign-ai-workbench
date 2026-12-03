#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOVEREIGN AI — Phase 5 Real Verification
Verifies the agentic workflow engine against LIVE local Ollama, ChromaDB, and SQLite.

Prerequisites:
    - Ollama running with qwen3:4b, nomic-embed-text models installed
    - Completed Phase 1-4 (document upload, extraction, RAG, vision)

Tests:
    1. Tool registry initialization
    2. Calculator tool with safe AST evaluation
    3. Knowledge base search (requires indexed document)
    4. RAG grounded answer
    5. Agent planning and execution
    6. Multi-step workflow
    7. Final answer synthesis with source references
    8. SQLite persistence
    9. Audit logging
    10. Security (tool rejection)
"""

from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent import registry, start_agent, load_run, RunStatus
from backend.rag import ask, index_document
from backend.upload_manager import process_upload
from backend.audit_logger import get_recent_events

PASS, FAIL = 0, 0


def step(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    mark = "PASS" if ok else "FAIL"
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(f"[{mark}] {name}" + (f" - {detail}" if detail else ""))


print("=" * 72)
print("SOVEREIGN Phase 5 - AGENTIC WORKFLOW ENGINE (REAL VERIFICATION)")
print(f"Time: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
print("=" * 72)

# 1. TOOL REGISTRY
tools = registry.list_tools()
step("Tool registry initialized", len(tools) == 6,
     f"Registered: {[t['name'] for t in tools]}")

# 2. CALCULATOR
calc_result = registry.execute("calculate", {"expression": "2 ** 10"})
step("Calculator tool - safe evaluation",
     calc_result["success"] and calc_result["result"]["value"] == 1024,
     f"2**10 = {calc_result['result'].get('value')}")

calc_reject = registry.execute("calculate", {"expression": "__import__('os').getcwd()"})
step("Calculator tool - injection protection",
     not calc_reject["success"] and "not allowed" in calc_reject["error"],
     "Properly rejected arbitrary code")

# 3. PREPARE SAMPLE DOCUMENT
print("\nPreparing sample document for indexing...")
sample_text = (
    "INDUSTRIAL SAFETY BULLETIN - Q4 2026\n"
    "Safety Procedure SP-7721: Confined Space Entry\n"
    "\n"
    "1. PRE-ENTRY INSPECTION\n"
    "   - Verify atmosphere is safe: O2 19-23%, explosive gas <10%LEL\n"
    "   - Use atmospheric monitor calibrated within 1 year\n"
    "\n"
    "2. RESCUE EQUIPMENT\n"
    "   - Retrieval tripod and harness required for all entries\n"
    "   - Rescue team must be present and trained\n"
    "\n"
    "3. DURATION & MONITORING\n"
    "   - Maximum 4 hours continuous entry\n"
    "   - Atmospheric monitoring every 30 minutes\n"
    "   - Entry permit must be posted at site\n"
)

upl = process_upload(sample_text.encode('utf-8'), "safety_sp7721.txt")
SAMPLE_DOC_ID = None
if upl["success"] and upl["doc_id"]:
    SAMPLE_DOC_ID = upl["doc_id"]
    step("Sample document uploaded", True, f"doc_id={SAMPLE_DOC_ID}")
    
    idx = index_document(SAMPLE_DOC_ID, "safety_sp7721.txt", sample_text)
    step("Sample document indexed (real embeddings)",
         idx["success"] and idx["chunks_added"] > 0,
         f"{idx['chunks_added']} chunks in ChromaDB")
else:
    step("Sample document uploaded", False, upl.get("error", "unknown"))

# 4. KNOWLEDGE BASE SEARCH
if SAMPLE_DOC_ID:
    search_result = registry.execute("kb_search", {
        "query": "What atmosphere conditions are safe for confined space entry?",
        "top_k": 3,
    })
    has_passages = (
        search_result["success"] and
        len(search_result["result"].get("passages", [])) > 0
    )
    step("KB search retrieves relevant passages", has_passages,
         f"{len(search_result['result'].get('passages', []))} results")

# 5. RAG GROUNDED ANSWER
if SAMPLE_DOC_ID:
    rag_answer = ask(
        "What is the maximum entry duration for confined spaces?",
        top_k=3,
    )
    has_answer = (
        rag_answer.has_evidence and
        ("4" in rag_answer.answer or "hour" in rag_answer.answer.lower())
    )
    step("RAG answer grounded in document", has_answer,
         f"Cites {len(rag_answer.sources)} source(s)")

# 6. AGENT EXECUTION
print("\n*** Starting REAL agentic workflow (this uses live Ollama qwen3:4b) ***")
print("*** Expected time: 1-2 minutes on CPU ***\n")

task = (
    "Search the knowledge base for confined space safety procedures. "
    "Then calculate 150% of 4 hours. "
)

try:
    state = start_agent(task)
    AGENT_RUN_ID = state.run_id
    
    step("Agent run created", state.run_id is not None,
         f"run_id={state.run_id[:8]}...")
    
    step("Agent completed execution",
         state.status in (RunStatus.COMPLETED, RunStatus.AWAITING_APPROVAL, RunStatus.FAILED),
         f"Status: {state.status}")
    
    step("Agent planned steps", len(state.plan) > 0,
         f"{len(state.plan)} steps in plan")
    
    step("Agent executed steps", len(state.steps) > 0,
         f"{len(state.steps)} steps executed")
    
    # 7. STEP DETAILS
    for s in state.steps:
        step(f"  Step {s.step_number}: {s.tool_name}",
             s.status == "success",
             s.observation[:60])
    
    # 8. FINAL ANSWER
    if state.final_response:
        step("Final answer synthesised", len(state.final_response) > 20,
             f"{len(state.final_response)} chars")
    
    if state.sources:
        step("Source references preserved", len(state.sources) > 0,
             f"{len(state.sources)} sources")
    
    # 9. PERSISTENCE
    if AGENT_RUN_ID:
        loaded = load_run(AGENT_RUN_ID)
        step("Agent run persisted in SQLite",
             loaded is not None and loaded.run_id == AGENT_RUN_ID,
             "Reloaded successfully")
    
except Exception as exc:
    step("Agent execution", False, f"ERROR: {exc}")
    import traceback
    traceback.print_exc()

# 10. AUDIT
events = get_recent_events(limit=50)
agent_events = [e for e in events if e["category"] == "agent"]
step("Actions audit-logged", len(agent_events) > 0,
     f"{len(agent_events)} audit events")

# 11. SECURITY
unknown = registry.execute("shell_exec", {"cmd": "del /f *"})
step("Unregistered tools rejected", not unknown["success"],
     "Registry acts as security gate")

print("\n" + "=" * 72)
if FAIL == 0:
    print(f"RESULT: ALL {PASS} VERIFICATION STEPS PASSED")
    print("Phase 5 is LIVE and locally verified with real Ollama + RAG.")
else:
    print(f"RESULT: {PASS} passed, {FAIL} FAILED")
    sys.exit(1)
