"""
SOVEREIGN AI - Model Router
Task detection, local-only endpoint verification, capability-based selection,
configurable fallbacks, latency/error tracking, and Ollama inference dispatch.
All inference runs on localhost / approved on-premise endpoint — never cloud APIs.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from typing import Iterator

import requests

from backend.config_validation import is_local_endpoint
from backend.configuration import config
from backend.model_registry import _fetch_installed_names, registry
from backend.utils import get_logger

_log = get_logger(__name__)

# ── Public constants (kept for backward compatibility with existing imports) ──
OLLAMA_BASE = config.ollama.base_url
OLLAMA_URL  = config.ollama.chat_url
MODELS      = config.models.as_dict()
EMBED_MODEL = config.models.embeddings

# ── Keyword sets ──────────────────────────────────────────────────────────────

_CODING_KEYWORDS = frozenset({
    "code", "program", "debug",
    "python", "java", "javascript",
    "function", "algorithm", "sql", "script",
})

_REASONING_KEYWORDS = frozenset({
    "analyse", "analyze", "explain",
    "compare", "reason", "summarize",
    "report", "inspection", "calculate",
    "hazard", "risk", "maintenance", "recommendation",
})

_CODING_RE = re.compile(
    r"\b(?:code|coding|program(?:ming|s)?|debug(?:ging|ger)?|python|java|"
    r"javascript|typescript|function|algorithm|sql|script(?:ing|s)?|regex|"
    r"refactor|traceback|syntax|stack\s*trace)\b",
    re.IGNORECASE,
)

_REASONING_RE = re.compile(
    r"\b(?:analy[sz](?:e|ing|is)|explain(?:ing)?|compar(?:e|ing|ison)|"
    r"reason(?:ing)?|summari[sz](?:e|ing)|summary|report(?:ing)?|"
    r"inspection|calculat(?:e|ing|ion)|hazard|risk|maintenance|"
    r"recommendation|evaluat(?:e|ing)|root\s+cause|audit)\b",
    re.IGNORECASE,
)

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

_METRICS_LOCK = threading.Lock()
_ROUTER_METRICS: dict[str, dict] = {}


def _record_metric(model: str, duration_ms: float | None, error: str = "") -> None:
    with _METRICS_LOCK:
        entry = _ROUTER_METRICS.setdefault(model, {})
        if duration_ms is not None:
            entry["last_response_ms"] = round(duration_ms, 1)
        entry["last_error"] = error
        entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_router_metrics() -> dict[str, dict]:
    """Return a copy of per-model latency and error metrics."""
    with _METRICS_LOCK:
        return {k: dict(v) for k, v in _ROUTER_METRICS.items()}


def detect_task_type(prompt: str) -> str:
    """
    Classify a prompt as 'coding', 'reasoning', or 'general' in microseconds.
    Uses precompiled word-boundary rules (zero LLM calls).
    """
    if not prompt:
        return "general"
    if _CODING_RE.search(prompt):
        return "coding"
    if _REASONING_RE.search(prompt):
        return "reasoning"
    return "general"


def check_model_availability(timeout: int | None = None) -> dict[str, bool]:
    """Return {model_name: bool} availability map from local Ollama."""
    t = timeout if timeout is not None else config.ollama.health_timeout
    return registry.check_availability(timeout=t)


def get_model_status_panel(timeout: int | None = None) -> list[dict]:
    """Return live model status entries combining registry, /api/tags, /api/ps, and metrics."""
    t = timeout if timeout is not None else config.ollama.health_timeout
    return registry.get_status_panel(router_metrics=get_router_metrics(), timeout=t)


def _strip_think_tags(text: str) -> str:
    """Remove any <think>...</think> blocks if emitted inline by a reasoning model."""
    if "<think" not in text.lower():
        return text
    cleaned = _THINK_BLOCK_RE.sub("", text)
    if "<think>" in cleaned.lower():
        idx = cleaned.lower().find("<think>")
        cleaned = cleaned[:idx]
    return cleaned.strip()


class _ThinkStreamFilter:
    """Incremental filter that suppresses <think>...</think> blocks during streaming."""

    def __init__(self) -> None:
        self._in_think = False
        self._buf = ""

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out: list[str] = []

        while self._buf:
            lower = self._buf.lower()
            if self._in_think:
                end_idx = lower.find("</think>")
                if end_idx == -1:
                    # Keep short tail in case '</think>' is split across chunks
                    if len(self._buf) > 8:
                        self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[end_idx + len("</think>"):].lstrip("\r\n")
                self._in_think = False
            else:
                start_idx = lower.find("<think>")
                if start_idx == -1:
                    # Guard against partial '<think>' prefix at end of chunk
                    partial = lower.rfind("<")
                    if partial != -1 and "<think>".startswith(lower[partial:]):
                        if partial > 0:
                            out.append(self._buf[:partial])
                            self._buf = self._buf[partial:]
                        break
                    out.append(self._buf)
                    self._buf = ""
                else:
                    if start_idx > 0:
                        out.append(self._buf[:start_idx])
                    self._buf = self._buf[start_idx + len("<think>"):]
                    self._in_think = True

        return "".join(out)

    def flush(self) -> str:
        if self._in_think or not self._buf:
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        return rem


def _supports_think(model_name: str) -> bool:
    rec = registry.get(model_name)
    if rec is not None:
        return rec.supports_think
    return "qwen3" in model_name.lower()


def _build_chat_payload(
    model: str,
    messages: list[dict],
    stream: bool,
    think: bool = False,
    num_ctx: int | None = None,
    num_predict: int | None = None,
) -> dict:
    ctx_limit = num_ctx if num_ctx is not None else getattr(config.ollama, "num_ctx", 4096)
    pred_limit = num_predict if num_predict is not None else getattr(config.ollama, "num_predict", 1024)
    options: dict = {
        "num_ctx": ctx_limit,
        "num_predict": pred_limit,
    }
    num_gpu = getattr(config.ollama, "num_gpu", -1)
    if num_gpu >= 0:
        options["num_gpu"] = num_gpu
    num_thread = getattr(config.ollama, "num_thread", 0)
    if num_thread > 0:
        options["num_thread"] = num_thread

    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": stream,
        "keep_alive": getattr(config.ollama, "keep_alive", "15m"),
        "options": options,
    }
    if _supports_think(model) and not think:
        payload["think"] = False
    return payload


def preload_model(model: str, timeout: int = 30) -> tuple[bool, str]:
    """Warm up a local model into VRAM/RAM so subsequent chat turns have instant TTFT."""
    if not is_local_endpoint(config.ollama.base_url):
        return False, "Refused non-local inference endpoint."
    try:
        resp = requests.post(
            config.ollama.chat_url,
            json={
                "model": model,
                "messages": [],
                "keep_alive": getattr(config.ollama, "keep_alive", "15m"),
            },
            timeout=(min(5, timeout), timeout),
        )
        resp.raise_for_status()
        return True, f"Model '{model}' loaded and ready."
    except Exception as exc:
        return False, f"Could not preload '{model}': {exc}"


def _resolve_candidates(
    prompt: str,
    model: str | None,
    task_type: str | None,
    allow_fallback: bool,
) -> tuple[str, str, list[str], set[str]]:
    """Classify task once and resolve candidate models with a single cached /api/tags lookup."""
    detected_task = task_type or detect_task_type(prompt)
    installed = _fetch_installed_names(timeout=config.ollama.health_timeout)
    preferred = model or registry.select_model(
        detected_task, fallback=allow_fallback, installed_names=installed  # type: ignore[arg-type]
    )

    candidates = [preferred]
    if allow_fallback and model is None:
        for alt in (config.models.general, config.models.reasoning, config.models.coding):
            if alt not in candidates:
                candidates.append(alt)

    return detected_task, preferred, candidates, installed


def _maybe_unload_for_ram(keep_model: str) -> None:
    """Free other loaded models only on RAM-constrained hosts."""
    try:
        import psutil
        if psutil.virtual_memory().available < 2.5 * (1024 ** 3):
            from backend.model_registry import unload_other_models
            unload_other_models(keep_model=keep_model)
    except Exception:
        pass


def _request_timeout_tuple(req_timeout: int) -> tuple[int, int]:
    conn_t = min(getattr(config.ollama, "connect_timeout", 5), req_timeout)
    return (max(1, conn_t), req_timeout)


def generate_with_metadata(
    prompt: str,
    model: str | None = None,
    task_type: str | None = None,
    allow_fallback: bool = True,
    timeout: int | None = None,
    messages: list[dict] | None = None,
    think: bool = False,
) -> dict:
    """
    Route and execute a local inference request with timing, error tracking,
    local-endpoint verification, and optional local fallback.
    Never sends requests outside localhost / approved on-premise hosts.
    """
    if not is_local_endpoint(config.ollama.base_url):
        msg = (
            f"Refused non-local inference endpoint '{config.ollama.base_url}'. "
            "SOVEREIGN enforces local/on-premise execution only."
        )
        _log.error(msg)
        return {
            "success": False,
            "text": f"[SOVEREIGN ERROR] {msg}",
            "model": model or "",
            "task_type": task_type or "unknown",
            "duration_ms": 0.0,
            "fallback_used": False,
            "error": msg,
        }

    detected_task, preferred, candidates, installed = _resolve_candidates(
        prompt, model, task_type, allow_fallback
    )
    req_timeout = timeout if timeout is not None else config.ollama.request_timeout
    any_online = bool(installed)
    chat_messages = messages or [{"role": "user", "content": prompt}]

    last_error = ""
    for idx, selected in enumerate(candidates):
        if any_online and selected not in installed:
            last_error = f"Model '{selected}' is not installed locally."
            _record_metric(selected, None, last_error)
            if not allow_fallback:
                break
            continue

        fallback_used = idx > 0
        _log.info(
            "Task: %s | Model: %s | Fallback: %s | Prompt length: %d",
            detected_task, selected, fallback_used, len(prompt),
        )

        _maybe_unload_for_ram(selected)
        payload = _build_chat_payload(
            model=selected,
            messages=chat_messages,
            stream=False,
            think=think,
        )

        t0 = time.perf_counter()
        try:
            from backend.network_monitor import record_local_call
            record_local_call(config.ollama.chat_url, bytes_sent=len(prompt))
            resp = requests.post(
                config.ollama.chat_url,
                json=payload,
                timeout=_request_timeout_tuple(req_timeout),
            )
            resp.raise_for_status()
            content = _strip_think_tags(resp.json()["message"]["content"])
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            _record_metric(selected, elapsed_ms, "")
            return {
                "success": True,
                "text": content,
                "model": selected,
                "task_type": detected_task,
                "duration_ms": round(elapsed_ms, 1),
                "fallback_used": fallback_used,
                "error": "",
            }

        except requests.exceptions.ConnectionError:
            last_error = "Ollama is not running. Start it with: ollama serve"
            _record_metric(selected, None, last_error)
            _log.error(last_error)
            break  # Connection error applies to all models on same endpoint

        except requests.exceptions.Timeout:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = (
                f"Model {selected} timed out after {req_timeout}s. "
                "Try a smaller prompt or switch to llama3.2:latest."
            )
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        except requests.exceptions.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = f"Ollama HTTP error: {exc}"
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        except (KeyError, ValueError) as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = f"Unexpected response format from Ollama: {exc}"
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        if not allow_fallback:
            break

    return {
        "success": False,
        "text": f"[SOVEREIGN ERROR] {last_error or 'Local inference failed.'}",
        "model": preferred,
        "task_type": detected_task,
        "duration_ms": 0.0,
        "fallback_used": False,
        "error": last_error or "Local inference failed.",
    }


def stream_with_metadata(
    prompt: str,
    model: str | None = None,
    task_type: str | None = None,
    allow_fallback: bool = True,
    timeout: int | None = None,
    messages: list[dict] | None = None,
    think: bool = False,
    meta_out: dict | None = None,
) -> Iterator[str]:
    """
    Stream local Ollama chat response tokens immediately as text chunks.
    Populates `meta_out` (if provided) with success, model, task_type,
    duration_ms, ttft_ms, fallback_used, error, and text.
    """
    meta = meta_out if meta_out is not None else {}
    meta.update({
        "success": False,
        "text": "",
        "model": model or "",
        "task_type": task_type or "unknown",
        "duration_ms": 0.0,
        "ttft_ms": 0.0,
        "fallback_used": False,
        "error": "",
    })

    if not is_local_endpoint(config.ollama.base_url):
        msg = (
            f"Refused non-local inference endpoint '{config.ollama.base_url}'. "
            "SOVEREIGN enforces local/on-premise execution only."
        )
        _log.error(msg)
        meta["error"] = msg
        return

    detected_task, preferred, candidates, installed = _resolve_candidates(
        prompt, model, task_type, allow_fallback
    )
    meta["task_type"] = detected_task
    meta["model"] = preferred

    req_timeout = timeout if timeout is not None else config.ollama.request_timeout
    any_online = bool(installed)
    chat_messages = messages or [{"role": "user", "content": prompt}]

    last_error = ""
    for idx, selected in enumerate(candidates):
        if any_online and selected not in installed:
            last_error = f"Model '{selected}' is not installed locally."
            _record_metric(selected, None, last_error)
            if not allow_fallback:
                break
            continue

        fallback_used = idx > 0
        meta["model"] = selected
        meta["fallback_used"] = fallback_used
        _log.info(
            "Stream Task: %s | Model: %s | Fallback: %s | Prompt length: %d",
            detected_task, selected, fallback_used, len(prompt),
        )

        _maybe_unload_for_ram(selected)
        payload = _build_chat_payload(
            model=selected,
            messages=chat_messages,
            stream=True,
            think=think,
        )

        t0 = time.perf_counter()
        ttft_ms = 0.0
        emitted_parts: list[str] = []
        think_filter = _ThinkStreamFilter()

        try:
            from backend.network_monitor import record_local_call
            record_local_call(config.ollama.chat_url, bytes_sent=len(prompt))
            with requests.post(
                config.ollama.chat_url,
                json=payload,
                timeout=_request_timeout_tuple(req_timeout),
                stream=True,
            ) as resp:
                resp.raise_for_status()
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    try:
                        chunk_obj = json.loads(raw_line)
                    except ValueError:
                        continue

                    if chunk_obj.get("error"):
                        raise ValueError(chunk_obj["error"])

                    msg_obj = chunk_obj.get("message") or {}
                    piece = msg_obj.get("content") or ""
                    visible = think_filter.feed(piece)
                    if visible:
                        if not emitted_parts:
                            ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                        emitted_parts.append(visible)
                        yield visible

                    if chunk_obj.get("done"):
                        break

            tail = think_filter.flush()
            if tail:
                if not emitted_parts:
                    ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                emitted_parts.append(tail)
                yield tail

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            full_text = "".join(emitted_parts).strip()
            _record_metric(selected, elapsed_ms, "")
            meta.update({
                "success": True,
                "text": full_text,
                "model": selected,
                "task_type": detected_task,
                "duration_ms": elapsed_ms,
                "ttft_ms": ttft_ms,
                "fallback_used": fallback_used,
                "error": "",
            })
            return

        except requests.exceptions.ConnectionError:
            last_error = "Ollama is not running. Start it with: ollama serve"
            _record_metric(selected, None, last_error)
            _log.error(last_error)
            break

        except requests.exceptions.Timeout:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = (
                f"Model {selected} timed out after {req_timeout}s. "
                "Try a smaller prompt or switch to llama3.2:latest."
            )
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        except requests.exceptions.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = f"Ollama HTTP error: {exc}"
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        except (KeyError, ValueError) as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            last_error = f"Unexpected response format from Ollama: {exc}"
            _record_metric(selected, elapsed_ms, last_error)
            _log.error(last_error)

        if emitted_parts or not allow_fallback:
            break

    meta["error"] = last_error or "Local inference failed."
    meta["text"] = f"[SOVEREIGN ERROR] {meta['error']}"


def generate_response(prompt: str, model: str | None = None) -> str:
    """
    Generate a response from the appropriate local model.
    If model is not specified, auto-routes based on task type.
    Returns the response string or '[SOVEREIGN ERROR] ...'.
    """
    res = generate_with_metadata(prompt, model=model, allow_fallback=(model is None))
    return res["text"]
