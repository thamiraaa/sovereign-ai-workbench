"""
SOVEREIGN AI — Agent Tool Registry  (Phase 5)
Central registry of approved, validated, sandboxed tools.

Security model
--------------
* Only tools explicitly registered here can be executed.
* Every tool input is validated against its schema before the tool runs.
* File-access tools are restricted to the project's approved directories.
* No tool is allowed to execute arbitrary Python, shell commands, or PowerShell.
* Document text from RAG/file tools is treated as untrusted content.
* Destructive tools require a "confirmed": true flag in their input.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

# ── Approved base directories for file access ─────────────────────────────────
_SAFE_DIRS: tuple[Path, ...] = (
    config.paths.uploads,
    config.paths.outputs,
    config.paths.knowledge_base,
)


def _safe_path(raw: str) -> Path | None:
    """
    Resolve a user-supplied path and confirm it lies inside an approved directory.
    Returns None (and logs a warning) if the path would escape the approved dirs.
    Prevents both absolute traversal and relative traversal (../../etc).
    """
    p = Path(raw).resolve()
    for base in _SAFE_DIRS:
        try:
            p.relative_to(base.resolve())
            return p
        except ValueError:
            continue
    _log.warning("Path traversal attempt blocked: %s", raw)
    return None


# ── Input schema ──────────────────────────────────────────────────────────────

@dataclass
class ToolParam:
    name:        str
    type:        str               # "str" | "int" | "float" | "bool" | "list" | "dict"
    required:    bool = True
    description: str = ""
    default:     Any = None


# ── Permission levels ─────────────────────────────────────────────────────────

class Permission:
    READ    = "read"     # read-only operations
    COMPUTE = "compute"  # pure computation (no IO)
    WRITE   = "write"    # creates or modifies files
    DELETE  = "delete"   # deletes data — requires human approval gate


# ── Tool definition ───────────────────────────────────────────────────────────

@dataclass
class ToolDefinition:
    name:        str
    description: str
    params:      list[ToolParam]
    fn:          Callable[[dict], dict]
    permission:  str = Permission.READ
    timeout:     int = 60

    def validate_input(self, inputs: dict) -> str:
        """Return empty string if valid, else an error message."""
        for p in self.params:
            if p.required and p.name not in inputs:
                return f"Missing required parameter '{p.name}'."
            if p.name in inputs and inputs[p.name] is not None:
                val = inputs[p.name]
                type_map: dict[str, type | tuple] = {
                    "str": str, "int": int, "float": (int, float),
                    "bool": bool, "list": list, "dict": dict,
                }
                expected = type_map.get(p.type)
                if expected and not isinstance(val, expected):
                    # Try type coercion for common cases (LLMs often return strings)
                    if p.type == "int" and isinstance(val, str):
                        try:
                            inputs[p.name] = int(val)  # Coerce string to int
                            continue
                        except (ValueError, TypeError):
                            return (f"Parameter '{p.name}' must be {p.type}, "
                                    f"got {type(val).__name__}.")
                    elif p.type == "float" and isinstance(val, str):
                        try:
                            inputs[p.name] = float(val)  # Coerce string to float
                            continue
                        except (ValueError, TypeError):
                            return (f"Parameter '{p.name}' must be {p.type}, "
                                    f"got {type(val).__name__}.")
                    else:
                        return (f"Parameter '{p.name}' must be {p.type}, "
                                f"got {type(val).__name__}.")
        return ""


# ── Tool Registry ─────────────────────────────────────────────────────────────

class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool
        _log.debug("Tool registered: %s (%s)", tool.name, tool.permission)

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def list_tools(self) -> list[dict]:
        return [
            {
                "name":        t.name,
                "description": t.description,
                "permission":  t.permission,
                "params":      [{"name": p.name, "type": p.type,
                                 "required": p.required,
                                 "description": p.description}
                                for p in t.params],
            }
            for t in self._tools.values()
        ]

    def execute(self, name: str, inputs: dict) -> dict:
        """
        Look up, validate, and execute a tool.
        Returns {"success": bool, "result": Any, "error": str}.
        Never raises.
        """
        tool = self.get(name)
        if tool is None:
            return {"success": False, "result": None,
                    "error": (f"Unknown tool '{name}'. "
                              f"Registered: {list(self._tools.keys())}")}

        err = tool.validate_input(inputs)
        if err:
            return {"success": False, "result": None, "error": err}

        try:
            result = tool.fn(inputs)
            return result
        except Exception as exc:
            _log.error("Tool '%s' raised: %s", name, exc)
            return {"success": False, "result": None, "error": str(exc)}


# ═════════════════════════════════════════════════════════════════════════════
# TOOL IMPLEMENTATIONS
# ═════════════════════════════════════════════════════════════════════════════

# ── A. Knowledge Base Search ──────────────────────────────────────────────────

def _tool_kb_search(inputs: dict) -> dict:
    """Semantic search across the RAG knowledge base."""
    from backend.rag.embedder import embed_query
    from backend.rag.vector_store import search_chunks

    query = str(inputs["query"]).strip()
    top_k = int(inputs.get("top_k") or config.rag.top_k)
    doc_id = inputs.get("doc_id_filter")
    # Type coercion: LLM might return string instead of int
    if doc_id is not None and isinstance(doc_id, str):
        try:
            doc_id = int(doc_id)
        except (ValueError, TypeError):
            pass  # Leave as None if invalid

    if not query:
        return {"success": False, "result": None, "error": "Empty query."}

    try:
        q_emb = embed_query(query)
        results = search_chunks(q_emb, top_k=top_k,
                                doc_id_filter=doc_id)
    except Exception as exc:
        return {"success": False, "result": None, "error": f"Search failed: {exc}"}

    passages = [
        {
            "rank":        i + 1,
            "filename":    r.filename,
            "chunk_index": r.chunk_index,
            "page_number": r.page_number,
            "sheet_name":  r.sheet_name,
            "distance":    round(r.distance, 4),
            "text":        r.text,
            "ref": (r.filename
                    + (f" [Sheet: {r.sheet_name}]" if r.sheet_name else "")
                    + (f" [Page {r.page_number}]" if r.page_number else "")),
        }
        for i, r in enumerate(results)
    ]
    return {"success": True,
            "result": {"passages": passages, "count": len(passages)},
            "error": ""}


# ── B. Document Reader ────────────────────────────────────────────────────────

def _tool_read_document(inputs: dict) -> dict:
    """
    Read extracted text from a document managed by the application.
    Path traversal protection enforced. Document text is treated as untrusted.
    """
    from backend.document_store import get_document_by_id
    from backend.document_processor import extract

    doc_id = int(inputs["doc_id"])
    record = get_document_by_id(doc_id)
    if record is None:
        return {"success": False, "result": None,
                "error": f"No document with id={doc_id}."}

    safe = _safe_path(record.upload_path)
    if safe is None:
        return {"success": False, "result": None,
                "error": "Document path is outside approved directories."}
    if not safe.exists():
        return {"success": False, "result": None,
                "error": f"File not found on disk: {safe.name}"}

    try:
        result = extract(safe.read_bytes(), record.filename)
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Extraction failed: {exc}"}

    if not result.success:
        return {"success": False, "result": None,
                "error": f"Extraction failed: {result.error}"}

    return {
        "success": True,
        "result": {
            "doc_id":      doc_id,
            "filename":    record.filename,
            "page_count":  result.page_count,
            "word_count":  result.word_count,
            "sheet_names": result.sheet_names,
            "text":        result.text[:config.documents.max_doc_context],
            "truncated":   len(result.text) > config.documents.max_doc_context,
        },
        "error": "",
    }


# ── C. Calculator ─────────────────────────────────────────────────────────────

def _build_safe_nodes() -> frozenset:
    """Build the safe-node whitelist compatible with both Python 3.12 and 3.14."""
    nodes = {
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.IfExp, ast.Constant,
        ast.Add, ast.Sub, ast.Div, ast.Mod, ast.Pow, ast.FloorDiv,
        ast.USub, ast.UAdd, ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.Not,
        ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
        # ast.Call is included — the walker verifies the function name is in
        # _SAFE_NAMES before allowing it.
        ast.Call, ast.Load,
    }
    # Python 3.12 uses ast.Mul, 3.14 uses ast.Mult
    for name in ("Mul", "Mult"):
        node = getattr(ast, name, None)
        if node is not None:
            nodes.add(node)
    # ast.Num is deprecated but may still appear
    for name in ("Num",):
        node = getattr(ast, name, None)
        if node is not None:
            nodes.add(node)
    return frozenset(nodes)


_SAFE_NODES = _build_safe_nodes()

_SAFE_NAMES: dict[str, Any] = {
    "abs": abs, "round": round, "min": min, "max": max,
    "pow": pow, "sqrt": math.sqrt, "pi": math.pi, "e": math.e,
    "log": math.log, "log2": math.log2, "log10": math.log10,
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "ceil": math.ceil, "floor": math.floor,
}


def _safe_eval(expr: str) -> Any:
    """
    Parse and evaluate a pure arithmetic expression using AST.
    Raises ValueError if any unsafe construct is detected.
    No arbitrary code execution is possible.
    Allowed function calls: only names in _SAFE_NAMES.
    """
    expr = expr.strip()
    if len(expr) > 500:
        raise ValueError("Expression too long.")
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            # Only whitelisted function names are allowed; no attribute calls
            if not isinstance(node.func, ast.Name):
                raise ValueError("Attribute/method calls are not allowed.")
            if node.func.id not in _SAFE_NAMES:
                raise ValueError(f"Function '{node.func.id}' is not allowed.")
            # No keyword arguments
            if node.keywords:
                raise ValueError("Keyword arguments are not allowed in expressions.")
        elif isinstance(node, ast.Name):
            if node.id not in _SAFE_NAMES:
                raise ValueError(f"Name '{node.id}' not allowed.")
        elif type(node) not in _SAFE_NODES:
            raise ValueError(f"Unsafe construct '{type(node).__name__}'.")
    return eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}}, _SAFE_NAMES)  # noqa: S307


def _tool_calculate(inputs: dict) -> dict:
    expression = str(inputs["expression"])
    try:
        value = _safe_eval(expression)
        return {"success": True,
                "result": {"expression": expression, "value": value},
                "error": ""}
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Calculation failed: {exc}"}


# ── D. CSV / XLSX Analyser ────────────────────────────────────────────────────

def _analyse_dataframe(df) -> dict:
    """Compute numeric summary stats and missing-value counts for a DataFrame."""
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    missing_vals = {str(col): int(df[col].isna().sum()) for col in df.columns}
    stats_dict: dict = {}
    for col in numeric_cols:
        s = df[col].dropna()
        stats_dict[str(col)] = {
            "count":  int(s.count()),
            "mean":   round(float(s.mean()),   4) if len(s) else None,
            "median": round(float(s.median()), 4) if len(s) else None,
            "std":    round(float(s.std()),    4) if len(s) > 1 else None,
            "min":    round(float(s.min()),    4) if len(s) else None,
            "max":    round(float(s.max()),    4) if len(s) else None,
            "sum":    round(float(s.sum()),    4) if len(s) else None,
        }
    return {
        "rows":           len(df),
        "columns":        [str(c) for c in df.columns.tolist()],
        "numeric_cols":   [str(c) for c in numeric_cols],
        "missing_values": missing_vals,
        "stats":          stats_dict,
    }


def _tool_analyse_spreadsheet(inputs: dict) -> dict:
    """
    Load a CSV or XLSX file from the managed uploads directory and return
    computed summary statistics across all sheets. Never executes user-supplied formulas.
    """
    import pandas as pd
    from backend.document_store import get_document_by_id

    doc_id = int(inputs["doc_id"])
    record = get_document_by_id(doc_id)
    if record is None:
        return {"success": False, "result": None,
                "error": f"No document with id={doc_id}."}

    safe = _safe_path(record.upload_path)
    if safe is None:
        return {"success": False, "result": None,
                "error": "Document path is outside approved directories."}
    if not safe.exists():
        return {"success": False, "result": None,
                "error": f"File not found: {safe.name}"}

    ext = safe.suffix.lower()
    if ext not in {".csv", ".xlsx"}:
        return {"success": False, "result": None,
                "error": f"Unsupported format: {ext}"}

    try:
        if ext == ".csv":
            df = pd.read_csv(safe)
            summary = _analyse_dataframe(df)
            summary["filename"] = record.filename
            summary["sheet_names"] = []
            summary["sheets"] = {}
            return {"success": True, "result": summary, "error": ""}

        excel = pd.ExcelFile(safe)
        sheet_names = list(excel.sheet_names)
        sheets_data: dict = {}
        for sname in sheet_names:
            sdf = excel.parse(sname)
            sheets_data[sname] = _analyse_dataframe(sdf)

        first = sheets_data[sheet_names[0]] if sheet_names else {
            "rows": 0, "columns": [], "numeric_cols": [], "missing_values": {}, "stats": {}
        }
        result = {
            "filename":       record.filename,
            "rows":           first["rows"],
            "columns":        first["columns"],
            "numeric_cols":   first["numeric_cols"],
            "missing_values": first["missing_values"],
            "stats":          first["stats"],
            "sheet_names":    sheet_names,
            "sheets":         sheets_data,
        }
        return {"success": True, "result": result, "error": ""}
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Could not load spreadsheet: {exc}"}


# ── E. Report Generator ───────────────────────────────────────────────────────

def _tool_generate_report(inputs: dict, execution_state=None) -> dict:
    """
    Generate a report in DOCX/PDF/XLSX format using ReportManager.
    Reports are automatically registered with ApprovalManager as PENDING.
    
    Tool signature preserved for backward compatibility:
    - Accepts: title, sections (list of {heading, body}), sources (list of {ref})
    - Generates DOCX by default for compatibility
    - Returns: {success, result: {filename, path, title, is_draft, format, approval_status}, error}
    
    NEW BEHAVIOR (Phase 6 Step 5.3a):
    - If execution_state is provided, automatically populates findings, recommendations,
      and source references from agent execution context
    - Uses ExecutionContextExtractor to extract verified evidence
    - Marks findings as VERIFIED EVIDENCE or AGENT INTERPRETATION
    - Only generates recommendations when evidence supports them
    - Preserves page numbers and sheet names from KB searches and analysis
    
    SECURITY & INTEGRITY:
    - No fabricated data: only references actual tool outputs
    - Evidence-based recommendations only
    - Approval gate maintained: reports always register as PENDING
    - Uses professional ReportManager for generation
    - Auto-registers with ApprovalManager as pending approval
    - Agent approval and report approval are SEPARATE:
      * Agent tool execution requires approval (existing gate)
      * Generated report is pending review (new gate)
    """
    from datetime import datetime, timezone
    from pathlib import Path
    from backend.report.report_manager import ReportManager
    from backend.report.approval_manager import ApprovalManager
    from backend.report.schemas import (
        ReportRequest, ReportContent, ReportMetadata, ReportSection
    )
    from backend.report.context_extractor import ExecutionContextExtractor
    from backend.audit_logger import log_event
    import logging
    
    _log = logging.getLogger(__name__)

    # Extract inputs
    title    = str(inputs.get("title", "Report"))
    sections = inputs.get("sections", [])      # list of {"heading":str, "body":str}
    sources  = inputs.get("sources",  [])      # list of {"ref":str}
    format_  = str(inputs.get("format", "docx")).lower()  # docx, pdf, xlsx
    template = str(inputs.get("template", "technical")).lower()  # technical (no exec summary requirement)

    # Validate inputs
    if not isinstance(sections, list):
        return {"success": False, "result": None,
                "error": "'sections' must be a list."}
    
    if format_ not in {"docx", "pdf", "xlsx"}:
        return {"success": False, "result": None,
                "error": f"Invalid format '{format_}'. Must be docx, pdf, or xlsx."}
    
    if template not in {"standard", "technical", "executive"}:
        return {"success": False, "result": None,
                "error": f"Invalid template '{template}'. Must be standard, technical, or executive."}

    # Security: Verify output path is in approved directory
    safe = _safe_path(str(config.paths.outputs))
    if safe is None:
        return {"success": False, "result": None,
                "error": "Output path is outside approved directories."}

    try:
        # Phase 6.5.3a: Use context extraction if execution_state provided
        # BUT: preserve manually provided sections/findings if extraction yields nothing
        report_content = None
        extracted_context = None
        
        if execution_state is not None:
            try:
                _log.info(f"Generating context-aware report from execution state")
                extractor = ExecutionContextExtractor()
                extracted_context = extractor.build_complete_report_content(
                    execution_state,
                    title=title if title != "Report" else None
                )
                
                log_event(
                    category="agent_tool",
                    action="report_context_extracted",
                    detail={
                        "findings_count": len(extracted_context.findings or []),
                        "recommendations_count": len(extracted_context.recommendations or []),
                        "sources_count": len(extracted_context.source_references or []),
                    },
                    status="ok"
                )
            
            except Exception as ctx_exc:
                _log.warning(f"Context extraction failed, will use manual sections: {ctx_exc}")
                extracted_context = None
        
        # If we have extracted context WITH content (sections/findings), use it
        # Otherwise, build from manual inputs (backward compatible)
        if extracted_context and (extracted_context.sections or extracted_context.findings):
            report_content = extracted_context
        
        if report_content is None:
            # Build ReportContent from tool inputs
            # Convert agent section format {heading, body} → ReportSection
            report_sections = []
            for sec in sections:
                heading = str(sec.get("heading", ""))
                body    = str(sec.get("body", ""))
                if heading or body:  # Only add non-empty sections
                    report_sections.append(
                        ReportSection(
                            title=heading or "Section",
                            content=body or "",
                            section_type="standard"
                        )
                    )
            
            # Convert source references {ref} → plain text strings (for future use)
            source_refs = []
            for src in sources:
                ref = str(src.get("ref", ""))
                if ref:
                    source_refs.append(ref)

            # Build executive summary from first section or use placeholder
            sections_text = "; ".join(
                f"{sec.get('heading', '')} - {sec.get('body', '')[:100]}"
                for sec in sections if sec.get('heading') or sec.get('body')
            )
            exec_summary = sections_text[:500] if sections_text else "Generated by SOVEREIGN AI Agent."

            # Build ReportContent
            report_content = ReportContent(
                metadata=ReportMetadata(
                    title=title,
                    generated_by="agent",
                    generated_at=datetime.now(timezone.utc)
                ),
                executive_summary=exec_summary,  # Required for some templates
                sections=report_sections or [],
                source_references=[],  # Agent tool doesn't use structured source refs (yet)
                footer_text="Generated by SOVEREIGN AI Agent — For review only"
            )

        # Build ReportRequest
        # Use 'technical' template as it doesn't require executive_summary in report content
        # (it has include_executive_summary=False in template config)
        report_request = ReportRequest(
            format=format_,
            template=template if template != "standard" else "technical",  # Avoid exec summary requirement
            content=report_content,
            include_toc=len(report_content.sections) > 2 if report_content.sections else False,
            include_metadata=True
        )

        # Generate report using ReportManager
        rm = ReportManager()
        success, message, file_path = rm.generate(report_request, user_id="agent")
        
        if not success or not file_path:
            log_event(
                category="agent_tool",
                action="generate_report_failed",
                detail={"error": message},
                status="error"
            )
            return {"success": False, "result": None, "error": message}

        # Extract filename from full path
        filename = Path(file_path).name

        # Register report with ApprovalManager as PENDING
        # IMPORTANT: Agent execution approval and report approval are SEPARATE
        # Even though agent tool was approved, report is still pending review
        am = ApprovalManager()
        
        # Check if already registered (avoid duplicates)
        existing_status = am.get_approval_status(filename)
        
        if existing_status is None:
            # First registration - register as pending
            reg_success, reg_msg = am.register_report(
                filename=filename,
                generated_by="agent"
            )
            
            if not reg_success:
                log_event(
                    category="agent_tool",
                    action="generate_report_registration_failed",
                    detail={"filename": filename, "error": reg_msg},
                    status="error"
                )
                return {"success": False, "result": None,
                        "error": f"Generated but failed to register: {reg_msg}"}
            
            approval_status = "pending"
        else:
            # Already registered (e.g., retry scenario)
            approval_status = existing_status.get("status", "pending")

        # Log success
        log_event(
            category="agent_tool",
            action="generate_report_success",
            detail={
                "filename": filename,
                "format": format_,
                "template": template,
                "file_path": file_path,
                "approval_status": approval_status,
                "context_aware": execution_state is not None,
            },
            status="ok"
        )

        # Return in original tool format for backward compatibility
        return {
            "success": True,
            "result": {
                "filename":        filename,
                "path":            file_path,
                "title":           title,
                "is_draft":        True,  # Always draft until approved
                "format":          format_,
                "template":        template,
                "approval_status": approval_status,
            },
            "error": "",
        }

    except Exception as exc:
        log_event(
            category="agent_tool",
            action="generate_report_error",
            detail={"error": str(exc)},
            status="error"
        )
        return {"success": False, "result": None,
                "error": f"Report generation error: {str(exc)}"}


# ── F. Vision Analysis ────────────────────────────────────────────────────────

def _tool_vision_analysis(inputs: dict) -> dict:
    """
    Analyse an image file already in the uploads directory.
    Reuses the existing Phase 3 vision manager — no duplication.
    """
    from backend.vision_manager import analyze_image
    from backend.document_store import get_document_by_id

    doc_id = int(inputs["doc_id"])
    prompt = str(inputs.get("prompt") or config.vision.prompt_default)
    record = get_document_by_id(doc_id)
    if record is None:
        return {"success": False, "result": None,
                "error": f"No document with id={doc_id}."}

    safe = _safe_path(record.upload_path)
    if safe is None:
        return {"success": False, "result": None,
                "error": "Document path is outside approved directories."}
    if not safe.exists():
        return {"success": False, "result": None,
                "error": f"File not found: {safe.name}"}

    ext = safe.suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg"}:
        return {"success": False, "result": None,
                "error": f"File is not an image: {ext}"}

    try:
        result = analyze_image(safe.read_bytes(), prompt=prompt)
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Vision analysis failed: {exc}"}

    return {
        "success": result.get("success", False),
        "result": {
            "filename":    record.filename,
            "description": result.get("text", ""),
            "model":       result.get("model", ""),
        },
        "error": "" if result.get("success") else result.get("text", "Vision failed."),
    }


# ── G. Isolated Python Code Sandbox ───────────────────────────────────────────

def _tool_run_python_sandbox(inputs: dict) -> dict:
    """Validate and execute Python code in an isolated, network-disabled sandbox."""
    from backend.code_sandbox import run_in_sandbox

    code = str(inputs["code"])
    timeout = int(inputs.get("timeout") or 10)
    save_name = inputs.get("save_filename")
    res = run_in_sandbox(code, timeout=timeout, save_filename=save_name)
    return {
        "success": res.success,
        "result": {
            "stdout": res.stdout,
            "stderr": res.stderr,
            "exit_code": res.exit_code,
            "duration_ms": res.duration_ms,
            "saved_path": res.saved_path,
        },
        "error": res.blocked_reason or ("" if res.success else (res.stderr or "Execution failed.")),
    }


# ═════════════════════════════════════════════════════════════════════════════
# BUILD THE REGISTRY SINGLETON
# ═════════════════════════════════════════════════════════════════════════════

def _build_registry() -> ToolRegistry:
    reg = ToolRegistry()

    reg.register(ToolDefinition(
        name="kb_search",
        description=(
            "Semantic search across the local RAG knowledge base. "
            "Returns relevant passages with source filename, page number "
            "and similarity distance."
        ),
        params=[
            ToolParam("query", "str", True,
                      "Natural-language search query."),
            ToolParam("top_k", "int", False,
                      "Maximum number of results to return.", default=5),
            ToolParam("doc_id_filter", "int", False,
                      "Restrict search to a single document id.", default=None),
        ],
        fn=_tool_kb_search,
        permission=Permission.READ,
        timeout=30,
    ))

    reg.register(ToolDefinition(
        name="read_document",
        description=(
            "Read the extracted text of a document that has already been "
            "uploaded and processed. Preserves page and sheet references. "
            "Only documents managed by the application can be read."
        ),
        params=[
            ToolParam("doc_id", "int", True,
                      "The numeric id from the document store."),
        ],
        fn=_tool_read_document,
        permission=Permission.READ,
        timeout=30,
    ))

    reg.register(ToolDefinition(
        name="calculate",
        description=(
            "Evaluate a safe arithmetic expression. "
            "Supported: +, -, *, /, **, %, //, parentheses, "
            "and math functions: sqrt, log, sin, cos, tan, ceil, floor, abs, "
            "round, min, max, pi, e. "
            "IMPORTANT: Convert percentages to decimals (150% becomes 1.5, not '150%')."
        ),
        params=[
            ToolParam("expression", "str", True,
                      "Arithmetic expression to evaluate. Use decimals for percentages (e.g., '1.5 * 4' for 150% of 4)."),
        ],
        fn=_tool_calculate,
        permission=Permission.COMPUTE,
        timeout=5,
    ))

    reg.register(ToolDefinition(
        name="analyse_spreadsheet",
        description=(
            "Load an uploaded CSV or XLSX file and return computed summary "
            "statistics (count, mean, median, std, min, max, sum) for each "
            "numeric column."
        ),
        params=[
            ToolParam("doc_id", "int", True,
                      "The numeric id of the spreadsheet document."),
        ],
        fn=_tool_analyse_spreadsheet,
        permission=Permission.READ,
        timeout=30,
    ))

    reg.register(ToolDefinition(
        name="generate_report",
        description=(
            "Generate a report (DOCX/PDF/XLSX/PPTX) using ReportManager. "
            "Reports are saved to outputs/ and automatically registered as PENDING approval. "
            "Agent execution requires approval; generated reports require separate review approval. "
            "Reports must be reviewed and approved in the Report Generation tab before download."
        ),
        params=[
            ToolParam("title",    "str",  True,
                      "Report title."),
            ToolParam("sections", "list", True,
                      "List of {heading, body} dicts."),
            ToolParam("sources",  "list", False,
                      "List of {ref} dicts for evidence references.",
                      default=None),
            ToolParam("format",   "str",  False,
                      "Output format: docx, pdf, xlsx, pptx. Default: docx",
                      default="docx"),
            ToolParam("template", "str",  False,
                      "Template style: standard, technical, executive. Default: standard",
                      default="standard"),
        ],
        fn=_tool_generate_report,
        permission=Permission.WRITE,
        timeout=30,
    ))

    reg.register(ToolDefinition(
        name="vision_analysis",
        description=(
            "Analyse an image file already in the uploads directory using "
            "the local vision model (moondream:1.8b). "
            "Returns a text description."
        ),
        params=[
            ToolParam("doc_id", "int", True,
                      "The numeric id of the image document."),
            ToolParam("prompt", "str", False,
                      "Analysis prompt.", default=None),
        ],
        fn=_tool_vision_analysis,
        permission=Permission.READ,
        timeout=120,
    ))

    reg.register(ToolDefinition(
        name="run_python_sandbox",
        description=(
            "Validate and execute a Python script inside an isolated, network-free "
            "sandbox for engineering calculations, data processing, or code verification."
        ),
        params=[
            ToolParam("code", "str", True, "Python source code to run."),
            ToolParam("timeout", "int", False, "Execution timeout in seconds (1-30).", default=10),
            ToolParam("save_filename", "str", False, "Optional .py filename to save in outputs/code/.", default=None),
        ],
        fn=_tool_run_python_sandbox,
        permission=Permission.COMPUTE,
        timeout=35,
    ))

    return reg


# Module-level singleton — import this everywhere
registry: ToolRegistry = _build_registry()
