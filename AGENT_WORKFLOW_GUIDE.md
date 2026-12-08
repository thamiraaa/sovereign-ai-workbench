# SOVEREIGN AI Workbench — Agent Workflow Guide

## 1. Execution Lifecycle

The orchestrator (`backend/agent/orchestrator.py`) executes a deterministic, persisted state machine stored in `logs/agents.db`:

`PLAN → THINK → [APPROVAL GATE] → ACT → OBSERVE → VALIDATE → COMPLETE`

1. **PLAN**: `_plan()` prompts the local planning model to return a structured JSON array of `{step, goal, tool}` steps.
2. **THINK**: `_think()` enforces the generated plan step-by-step, asking the LLM only for valid JSON tool inputs matching the tool's schema.
3. **APPROVAL GATE**: Any `Permission.WRITE` (without `confirmed=True`) or `Permission.DELETE` tool pauses the run (`RunStatus.AWAITING_APPROVAL`), saves `pending_approval`, and waits for explicit user approval (`resume_after_approval`).
4. **ACT**: `_execute_tool()` validates inputs against `ToolParam` schemas (including safe string-to-int/float coercion), executes the registered tool, and retries up to `max_retries`.
5. **OBSERVE & COLLECT SOURCES**: `_observe()` summarizes tool results and `_collect_sources()` records document/page/sheet citations.
6. **VALIDATE & COMPLETE**: `_synthesise()` and `_final_validate()` produce the final grounded answer and execution summary.

## 2. Registered Agent Tools (`backend/agent/tools.py`)

| Tool Name | Permission | Purpose |
|---|---|---|
| `kb_search` | `read` | Semantic search over ChromaDB with optional `doc_id_filter` |
| `read_document` | `read` | Read extracted document text inside `_SAFE_DIRS` (path traversal guarded) |
| `calculate` | `compute` | Safe AST arithmetic evaluator (no `eval`/`exec`/imports) |
| `analyse_spreadsheet` | `read` | Multi-sheet XLSX/CSV statistics and missing-value counts |
| `vision_analysis` | `read` | Local image inspection via `moondream:1.8b` |
| `generate_report` | `write` | Context-aware DOCX/PDF/XLSX generation + `ApprovalManager` registration |

## 3. Human-in-the-Loop Governance

1. Agent execution approval (`RunStatus.AWAITING_APPROVAL`) gates running `generate_report` or `delete_document`.
2. Report release approval (`ApprovalManager` status `pending` → `approved` / `rejected`) separately gates downloading any generated report.
