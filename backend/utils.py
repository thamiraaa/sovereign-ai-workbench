"""
SOVEREIGN AI - Backend Utilities
Shared helpers used across all backend modules.
No external API calls. No cloud dependencies.
"""

from __future__ import annotations
import json
import logging
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from backend.configuration import config

# ── Logging setup ─────────────────────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    """
    Return a logger that writes to both console and logs/sovereign.log.
    Uses the module name as the logger name for easy filtering.
    """
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger  # already configured

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # File handler — writes to logs/sovereign.log
    config.paths.logs.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(config.paths.logs / "sovereign.log", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


# ── Retry decorator ───────────────────────────────────────────────────────────

F = TypeVar("F", bound=Callable[..., Any])


def with_retry(max_attempts: int = 3, delay: float = 1.0, exceptions: tuple = (Exception,)):
    """
    Decorator: retry a function up to max_attempts times on specified exceptions.
    Logs each retry attempt.
    """
    def decorator(fn: F) -> F:
        logger = get_logger(fn.__module__ or "sovereign.retry")

        def wrapper(*args, **kwargs):
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt < max_attempts:
                        logger.warning(
                            "%s attempt %d/%d failed: %s — retrying in %.1fs",
                            fn.__name__, attempt, max_attempts, exc, delay,
                        )
                        time.sleep(delay)
                    else:
                        logger.error(
                            "%s failed after %d attempts: %s",
                            fn.__name__, max_attempts, exc,
                        )
            raise last_exc  # type: ignore[misc]

        wrapper.__name__ = fn.__name__
        wrapper.__doc__  = fn.__doc__
        return wrapper  # type: ignore[return-value]

    return decorator


# ── Safe JSON ─────────────────────────────────────────────────────────────────

def safe_json_loads(text: str, default: Any = None) -> Any:
    """Parse JSON without raising. Returns default on failure."""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return default


def safe_json_dumps(obj: Any, default: Any = "") -> str:
    """Serialise to JSON string without raising. Returns default on failure."""
    try:
        return json.dumps(obj, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(default)


# ── Text chunking ─────────────────────────────────────────────────────────────

def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """
    Split text into overlapping word-based chunks for RAG ingestion.
    Uses config defaults if chunk_size / overlap not provided.
    """
    chunk_size = chunk_size or config.limits.chunk_size
    overlap    = overlap    or config.limits.chunk_overlap

    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunks.append(" ".join(words[start:end]))
        start += chunk_size - overlap
        if start >= len(words):
            break

    return chunks


# ── Path helpers ──────────────────────────────────────────────────────────────

def ensure_dirs() -> None:
    """Create all required project directories."""
    config.paths.ensure_all()


def safe_write(path: Path, content: str, encoding: str = "utf-8") -> bool:
    """Write text to a file, creating parent dirs. Returns True on success."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding=encoding)
        return True
    except OSError:
        return False


def safe_read(path: Path, encoding: str = "utf-8") -> str | None:
    """Read text from a file. Returns None if file missing or unreadable."""
    try:
        return path.read_text(encoding=encoding)
    except OSError:
        return None


# ── SQLite helpers ────────────────────────────────────────────────────────────

def get_app_db_conn():
    """
    Return a sqlite3 connection to the application metadata database.
    Creates the file and parent directory if needed.
    """
    import sqlite3
    config.paths.logs.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(config.paths.app_db))
    conn.row_factory = sqlite3.Row
    return conn


def init_app_db() -> None:
    """
    Initialise the application metadata SQLite database.
    Creates tables for sessions and key-value settings.
    """
    with get_app_db_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT    NOT NULL,
                ended_at   TEXT,
                page_count INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS settings (
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.commit()
