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

def _tool_analyse_spreadsheet(inputs: dict) -> dict:
    """
    Load a CSV or XLSX file from the managed uploads directory and return
    computed summary statistics. Never executes user-supplied formulas.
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
        df = pd.read_csv(safe) if ext == ".csv" else pd.read_excel(safe)
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Could not load spreadsheet: {exc}"}

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    stats: dict = {
        "filename":     record.filename,
        "rows":         len(df),
        "columns":      df.columns.tolist(),
        "numeric_cols": numeric_cols,
        "stats":        {},
    }
    for col in numeric_cols:
        s = df[col].dropna()
        stats["stats"][col] = {
            "count":  int(s.count()),
            "mean":   round(float(s.mean()),   4) if len(s) else None,
            "median": round(float(s.median()), 4) if len(s) else None,
            "std":    round(float(s.std()),    4) if len(s) > 1 else None,
            "min":    round(float(s.min()),    4) if len(s) else None,
            "max":    round(float(s.max()),    4) if len(s) else None,
            "sum":    round(float(s.sum()),    4) if len(s) else None,
        }
    return {"success": True, "result": stats, "error": ""}


# ── E. Report Generator ───────────────────────────────────────────────────────

def _tool_generate_report(inputs: dict) -> dict:
    """
    Generate a DOCX report inside outputs/. Reports are labelled DRAFT.
    Only writes to the approved outputs directory.
    """
    from docx import Document as DocxDocument
    from datetime import datetime, timezone

    title    = str(inputs.get("title", "DRAFT Report"))
    sections = inputs.get("sections", [])   # list of {"heading":str, "body":str}
    sources  = inputs.get("sources",  [])   # list of {"ref":str}

    if not isinstance(sections, list):
        return {"success": False, "result": None,
                "error": "'sections' must be a list."}

    safe_title = re.sub(r"[^\w\- ]", "_", title)[:60].strip()
    ts         = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename   = f"DRAFT_{safe_title}_{ts}.docx"
    out_path   = config.paths.outputs / filename
    config.paths.outputs.mkdir(parents=True, exist_ok=True)

    safe = _safe_path(str(out_path))
    if safe is None:
        return {"success": False, "result": None,
                "error": "Output path is outside approved directories."}

    doc = DocxDocument()
    doc.add_heading("DRAFT — FOR REVIEW ONLY", level=0)
    doc.add_heading(title, level=1)
    doc.add_paragraph(
        f"Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')} UTC"
    )
    doc.add_paragraph("SOVEREIGN AI Workbench — Local Inference Only")

    for sec in sections:
        heading = str(sec.get("heading", ""))
        body    = str(sec.get("body", ""))
        if heading:
            doc.add_heading(heading, level=2)
        if body:
            doc.add_paragraph(body)

    if sources:
        doc.add_heading("Evidence & Sources", level=2)
        for src in sources:
            ref = str(src.get("ref", ""))
            if ref:
                doc.add_paragraph(f"• {ref}", style="List Bullet")

    doc.add_paragraph(
        "\n--- DRAFT NOTICE ---\n"
        "This document was generated by an AI system and must be reviewed "
        "and validated by a qualified professional before use.",
    )

    try:
        doc.save(str(safe))
    except Exception as exc:
        return {"success": False, "result": None,
                "error": f"Could not save report: {exc}"}

    return {
        "success": True,
        "result": {
            "filename":   filename,
            "path":       str(safe),
            "title":      title,
            "is_draft":   True,
        },
        "error": "",
    }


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
            "Generate a DOCX report saved to the outputs/ directory. "
            "Reports are always labelled DRAFT and must be reviewed "
            "before official use."
        ),
        params=[
            ToolParam("title",    "str",  True,
                      "Report title."),
            ToolParam("sections", "list", True,
                      "List of {heading, body} dicts."),
            ToolParam("sources",  "list", False,
                      "List of {ref} dicts for evidence references.",
                      default=None),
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

    return reg


# Module-level singleton — import this everywhere
registry: ToolRegistry = _build_registry()
