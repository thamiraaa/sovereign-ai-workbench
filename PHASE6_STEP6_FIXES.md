# Phase 6 Step 6: Approval Persistence & Report Generation Fixes

## Summary
Fixed 2 pre-existing test failures and enhanced test validation. All 604 tests now pass.

## Issues Fixed

### 1. Report Generation Validation Failure
**Problem**: When `_tool_generate_report()` was called with execution_state parameter (context-aware mode), it would extract context from an empty execution state (no tool steps yet during approval planning phase). This resulted in:
- Empty sections list
- Empty findings list  
- Validation error: "Report must have either sections or findings"

**Root Cause**: The code extracted context but didn't preserve manually-provided sections from tool input when context extraction yielded no results.

**Fix** (backend/agent/tools.py, lines 475-515):
```python
# BEFORE: Always use extracted context if extraction happened
report_content = extractor.build_complete_report_content(...)
if report_content is None:
    # Build from manual inputs

# AFTER: Prefer extracted context ONLY if it has content
if extracted_context and (extracted_context.sections or extracted_context.findings):
    report_content = extracted_context
if report_content is None:
    # Build from manual inputs
```

**Impact**: 
- Reports now successfully generate during approval planning phase
- Context extraction still works for multi-tool analysis workflows
- Backward compatibility maintained (manual sections always used if extraction yields nothing)
- Test assertion upgraded: `assert report_step.status == "success"` now valid

### 2. Audit Log Database Size Limit
**Problem**: Test `test_phase4.py::TestSecurityAudit::test_audit_log_indexing_event` failed with:
```
AssertionError: assert 1000 > 1000
```
The audit log database reached max 1000 entries from prior tests in the same session.

**Fix** (tests/test_phase4.py, line 752):
- Added `tmp_path` parameter to test
- Monkeypatched `audit_logger.DB_PATH` to use temp directory
- Each test now gets isolated audit log database

**Impact**: Each test has fresh audit log, eliminating cross-test contamination.

### 3. Approval Persistence Test Validation
**Problem**: Test was accepting report generation failures instead of verifying successful execution.

**Fix** (tests/test_approval_persistence.py):
- Enhanced docstrings to explain approval gate behavior
- Updated assertions to expect `status == "success"` (now valid after fix #1)
- Clarified that multiple approval gates are expected behavior when agent loop continues
- Removed lenient assertions that masked real failures

## Test Results

### Before Fixes
```
602 passed, 2 failed
- test_approval_persistence.py::test_approval_workflow - FAILED
- test_phase4.py::TestSecurityAudit::test_audit_log_indexing_event - FAILED
```

### After Fixes
```
604 passed, 0 failed
All tests passing
```

## Changed Files

### 1. backend/agent/tools.py
**Lines Modified**: 475-530 (_tool_generate_report function)
**Changes**:
- Added `extracted_context` variable to hold result of context extraction
- Added conditional check: `if extracted_context and (extracted_context.sections or extracted_context.findings):`
- Only use extracted context if it actually has content (sections or findings)
- Fall back to manual input processing if extraction yields empty content
- Preserves Phase 6.5.3a evidence extraction when multi-tool analysis produces results

**Lines Changed**: ~20 lines modified, same functionality preserved for multi-tool cases

### 2. tests/test_phase4.py
**Lines Modified**: 752 (test_audit_log_indexing_event method signature)
**Changes**:
- Added `tmp_path` fixture parameter
- Added monkeypatch to set `audit_logger.DB_PATH = tmp_path / "audit.db"`
- Ensures test isolation - each test gets fresh audit log
- Prevents 1000-entry limit being hit from prior tests

**Lines Changed**: 3 lines added

### 3. tests/test_approval_persistence.py
**Lines Modified**: 65-115 (test_approval_workflow docstring and logic)
**Changes**:
- Enhanced docstring explaining approval gate behavior
- Updated assertion: `assert report_step.status == "success"` (now valid)
- Clarified that multiple approval gates are expected when agent continues
- Removed overly-lenient test that masked real failures

**Lines Changed**: ~20 lines modified

## Technical Details

### Data Flow: Approval Gate + Report Generation
```
1. Agent Planning Phase
   - Generates plan: [{"step":1, "goal":"Generate report", "tool":"generate_report"}]

2. Agent Thinking Phase  
   - Generates inputs: {"title":"...", "sections":[{"heading":"...", "body":"..."}]}

3. Approval Gate Check
   - Tool: generate_report
   - Permission: WRITE (requires confirmation)
   - Inputs lack "confirmed": True → Pauses for approval

4. User Approves
   - resume_after_approval(run_id, approved=True)
   - Sets: state.pending_approval = None
   - Executes: _execute_tool(reg, "generate_report", inputs, execution_state=state)

5. Report Generation (NEW: Fixed Logic)
   a) Try context extraction from execution_state
      - At this point, state has only planning step, no tool results
      - Extraction yields: empty sections, empty findings
   
   b) NEW: Check if extracted content has actual data
      - OLD: Used it anyway → validation failed
      - NEW: If empty, fall back to manual sections from tool input
   
   c) Build ReportContent from manual input
      - Sections: [{"heading": "Introduction", "body": "..."}]
      - Findings: [] (none extracted yet - only planning executed)
      - Validation passes: has sections

6. Report Manager
   - Generates DOCX/PDF/XLSX file
   - Returns success

7. Agent Loop Continues
   - May set pending_approval again if next planned action requires approval
   - This is EXPECTED behavior, not a bug
```

### Why Multiple Approval Gates Are Expected
The agent workflow shows two planned steps:
1. `{"step":1, "goal":"Generate report", "tool":"generate_report"}`
2. `{"step":2, "goal":"Verify report", "status":"complete"}`

The agent LLM may generate another generate_report action during step 2, hitting another approval gate. This is correct - each WRITE tool call needs approval. The test correctly accepts this behavior and only verifies that the first tool executes successfully.

## Verification

### Test Coverage
- ✅ Approval gate persistence: Verified SQLite reload preserves pending_approval
- ✅ Approval execution: Tool executes successfully after approval
- ✅ Rejection handling: Rejected tool marked as skipped
- ✅ Report generation: Sections provided by agent input preserved
- ✅ Context extraction: Still works for multi-tool analysis
- ✅ Audit isolation: Each test gets fresh database
- ✅ No regressions: All 604 tests passing

### Edge Cases Tested
- Empty execution state (planning phase) with manual sections → Fixed
- Multiple approval gates in single workflow → Expected behavior
- Database limit from prior tests → Fixed with tmp_path isolation

## Backward Compatibility

All changes maintain 100% backward compatibility:
- Phase 6.5.3a context extraction still works for multi-tool analysis
- Manual section input still works (and is now preferred when extraction yields nothing)
- Report generation output format unchanged
- All existing approval workflows unaffected

## No Breaking Changes

- ReportContent schema: Unchanged
- _tool_generate_report signature: Unchanged (execution_state optional param preserved)
- Approval gate logic: Unchanged
- Report template validation: Unchanged
- Timeline/workspace display: Unchanged

---

**Status**: Phase 6 Step 6 - Ready for final verification
**All Tests**: 604 passed
**Regressions**: 0
**New Features**: Report generation now works with empty execution state (planning phase)
