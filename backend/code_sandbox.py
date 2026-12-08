"""
SOVEREIGN AI - Isolated Python Code Sandbox (Step 8)
Validates generated/user Python scripts via AST safety policy and executes
them in an isolated temporary directory with strict timeout and zero network.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from backend.audit_logger import log_event
from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

_BLOCKED_MODULES = frozenset({
    "os", "sys", "subprocess", "socket", "ssl", "urllib", "urllib3",
    "requests", "httpx", "http", "ftplib", "poplib", "imaplib", "smtplib",
    "telnetlib", "shutil", "ctypes", "importlib", "multiprocessing",
    "pty", "fcntl", "resource", "webbrowser", "pip", "ensurepip",
    "asyncio", "concurrent", "threading",
})

_BLOCKED_BUILTINS = frozenset({
    "eval", "exec", "compile", "__import__", "open", "input", "breakpoint",
})

_BLOCKED_ATTRS = frozenset({
    "__subclasses__", "__globals__", "__builtins__", "__code__",
    "__class__", "__bases__", "__mro__", "system", "popen",
    "unlink", "rmdir", "remove",
})


@dataclass
class SandboxResult:
    """Structured execution result from the isolated Python sandbox."""
    success: bool
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    duration_ms: float = 0.0
    blocked_reason: str = ""
    saved_path: str = ""


def validate_python_code(code: str) -> str:
    """
    Validate Python code against the sandbox AST security policy.
    Returns empty string if safe, or a descriptive reason if blocked.
    """
    if not code or not code.strip():
        return "Empty code snippet."
    if len(code) > 25_000:
        return "Code exceeds 25,000-character sandbox limit."

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return f"SyntaxError at line {exc.lineno}: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in _BLOCKED_MODULES:
                    return f"Blocked import '{alias.name}' in isolated sandbox."
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod in _BLOCKED_MODULES:
                return f"Blocked import from '{node.module}' in isolated sandbox."
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _BLOCKED_BUILTINS:
                return f"Blocked builtin '{node.func.id}()' in isolated sandbox."
        elif isinstance(node, ast.Attribute):
            if node.attr in _BLOCKED_ATTRS:
                return f"Blocked attribute access '.{node.attr}' in isolated sandbox."

    return ""


def run_in_sandbox(
    code: str,
    timeout: int = 10,
    save_filename: str | None = None,
) -> SandboxResult:
    """
    Validate and execute Python code inside an isolated temp directory with
    restricted environment variables and strict wall-clock timeout.
    Optionally saves verified scripts into outputs/code/.
    """
    blocked = validate_python_code(code)
    if blocked:
        log_event("code_sandbox", "blocked", {"reason": blocked}, status="warn")
        return SandboxResult(success=False, exit_code=-1, blocked_reason=blocked, stderr=blocked)

    safe_timeout = max(1, min(int(timeout), 30))
    t0 = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="sovereign_sbx_") as tmpdir:
        script_path = Path(tmpdir) / "sandbox_run.py"
        script_path.write_text(code, encoding="utf-8")

        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": tmpdir,
            "TMP": tmpdir,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "NO_PROXY": "*",
            "HTTP_PROXY": "",
            "HTTPS_PROXY": "",
        }

        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(script_path)],
                cwd=tmpdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=safe_timeout,
                check=False,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            ok = proc.returncode == 0
            saved_path = ""
            if ok and save_filename:
                safe_name = Path(save_filename).name
                if not safe_name.endswith(".py"):
                    safe_name += ".py"
                code_dir = config.paths.outputs / "code"
                code_dir.mkdir(parents=True, exist_ok=True)
                dest = code_dir / safe_name
                dest.write_text(code, encoding="utf-8")
                saved_path = str(dest)

            log_event(
                "code_sandbox",
                "executed",
                {"exit_code": proc.returncode, "ms": elapsed_ms, "saved": bool(saved_path)},
                status="ok" if ok else "error",
            )
            return SandboxResult(
                success=ok,
                stdout=proc.stdout[:12_000],
                stderr=proc.stderr[:6_000],
                exit_code=proc.returncode,
                duration_ms=elapsed_ms,
                saved_path=saved_path,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            msg = f"Sandbox execution timed out after {safe_timeout}s."
            log_event("code_sandbox", "timeout", {"timeout_s": safe_timeout}, status="error")
            return SandboxResult(
                success=False,
                stderr=msg,
                exit_code=-1,
                duration_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return SandboxResult(
                success=False,
                stderr=f"Sandbox failure: {exc}",
                exit_code=-1,
                duration_ms=elapsed_ms,
            )
