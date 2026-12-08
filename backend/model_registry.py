"""
SOVEREIGN AI - Model Registry
Metadata, capability flags, runtime load detection (/api/ps), and task-based
selection for all local Ollama models.
No cloud APIs. All models run on localhost:11434 or explicitly approved on-prem endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Literal
import requests

from backend.configuration import config

TaskType = Literal["reasoning", "coding", "general", "embeddings", "vision"]


@dataclass
class ModelRecord:
    name:           str
    task:           TaskType
    family:         str
    parameter_size: str
    size_mb:        float
    supports_tools: bool = False
    supports_think: bool = False
    is_embedding:   bool = False
    is_vision:      bool = False
    description:    str  = ""

    @property
    def available(self) -> bool:
        """Live check — queries Ollama tags endpoint."""
        return _is_installed(self.name)


_VISION_RECORD = ModelRecord(
    name="moondream:1.8b",
    task="vision",
    family="phi2",
    parameter_size="1.8B",
    size_mb=1_658,
    supports_tools=False,
    supports_think=False,
    is_vision=True,
    description="Local multimodal vision model for industrial image and diagram inspection.",
)

_STATIC_REGISTRY: list[ModelRecord] = [
    ModelRecord(
        name="qwen3:4b",
        task="reasoning",
        family="qwen3",
        parameter_size="4B",
        size_mb=2_380,
        supports_tools=True,
        supports_think=True,
        description="Primary reasoning model for analysis, comparison, and risk evaluation.",
    ),
    ModelRecord(
        name="qwen2.5-coder:3b",
        task="coding",
        family="qwen2.5-coder",
        parameter_size="3B",
        size_mb=1_840,
        supports_tools=True,
        supports_think=False,
        description="Dedicated code generation, scripting, and technical review model.",
    ),
    ModelRecord(
        name="llama3.2:latest",
        task="general",
        family="llama3",
        parameter_size="3.2B",
        size_mb=1_926,
        supports_tools=True,
        supports_think=False,
        description="Fast general-purpose conversational and agent-planning model.",
    ),
    ModelRecord(
        name="nomic-embed-text:latest",
        task="embeddings",
        family="nomic-bert",
        parameter_size="137M",
        size_mb=274,
        supports_tools=False,
        supports_think=False,
        is_embedding=True,
        description="Local text embedding model (768-dim) for semantic RAG retrieval.",
    ),
]


_TAGS_CACHE_LOCK = threading.Lock()
_TAGS_CACHE: tuple[float, str, list[dict]] | None = None


def clear_model_cache() -> None:
    """Clear the short-TTL /api/tags cache."""
    global _TAGS_CACHE
    with _TAGS_CACHE_LOCK:
        _TAGS_CACHE = None


def _is_installed(model_name: str, timeout: int = 3) -> bool:
    return model_name in _fetch_installed_names(timeout=timeout)


def _fetch_installed_models(timeout: int = 3, force_refresh: bool = False) -> list[dict]:
    global _TAGS_CACHE
    ttl = getattr(config.ollama, "availability_cache_ttl", 30)
    tags_url = config.ollama.tags_url
    now = time.monotonic()

    if not force_refresh and ttl > 0:
        with _TAGS_CACHE_LOCK:
            if _TAGS_CACHE is not None:
                ts, cached_url, cached_models = _TAGS_CACHE
                if cached_url == tags_url and (now - ts) < ttl:
                    return list(cached_models)

    try:
        resp = requests.get(tags_url, timeout=timeout)
        resp.raise_for_status()
        models = resp.json().get("models", [])
        if models and ttl > 0:
            with _TAGS_CACHE_LOCK:
                _TAGS_CACHE = (now, tags_url, list(models))
        return models
    except requests.exceptions.RequestException:
        return []


def _fetch_installed_names(timeout: int = 3, force_refresh: bool = False) -> set[str]:
    return {
        m.get("name", "")
        for m in _fetch_installed_models(timeout=timeout, force_refresh=force_refresh)
    }


def get_running_models(timeout: int = 3) -> dict[str, dict]:
    """
    Query Ollama /api/ps to detect currently loaded models in memory.
    Returns {model_name: {size_vram_mb, expires_at, ...}}. Never raises.
    """
    try:
        ps_url = f"{config.ollama.base_url}/api/ps"
        resp = requests.get(ps_url, timeout=timeout)
        resp.raise_for_status()
        running = {}
        for m in resp.json().get("models", []):
            name = m.get("name") or m.get("model", "")
            if name:
                running[name] = {
                    "size_mb": round(m.get("size", 0) / (1024 * 1024), 1),
                    "size_vram_mb": round(m.get("size_vram", 0) / (1024 * 1024), 1),
                    "expires_at": m.get("expires_at", ""),
                }
        return running
    except requests.exceptions.RequestException:
        return {}


def unload_other_models(keep_model: str = "", timeout: int = 3) -> list[str]:
    """
    Ask Ollama to immediately unload any loaded models other than `keep_model`
    (by sending keep_alive=0). Prevents OOM on 16 GB CPU hosts when switching
    between reasoning, coding, embedding, and vision models.
    Returns list of unloaded model names. Never raises.
    """
    unloaded: list[str] = []
    running = get_running_models(timeout=timeout)
    for name in list(running.keys()):
        if name and name != keep_model:
            try:
                requests.post(
                    config.ollama.chat_url,
                    json={"model": name, "messages": [], "keep_alive": 0},
                    timeout=timeout,
                )
                unloaded.append(name)
            except requests.exceptions.RequestException:
                pass
    return unloaded


class ModelRegistry:
    """
    Central registry for all SOVEREIGN local models.
    Provides lookup, availability checking, runtime load inspection, and task-based selection.
    """

    def __init__(self, records: list[ModelRecord] | None = None) -> None:
        self._records: dict[str, ModelRecord] = {
            r.name: r for r in (records or _STATIC_REGISTRY)
        }

    def get(self, name: str) -> ModelRecord | None:
        return self._records.get(name)

    def for_task(self, task: TaskType) -> ModelRecord | None:
        if task == "vision":
            return _VISION_RECORD
        task_map: dict[TaskType, str] = {
            "reasoning":  config.models.reasoning,
            "coding":     config.models.coding,
            "general":    config.models.general,
            "embeddings": config.models.embeddings,
            "vision":     config.models.vision,
        }
        name = task_map.get(task)
        return self._records.get(name) if name else None

    def all_inference(self) -> list[ModelRecord]:
        return [r for r in self._records.values() if not r.is_embedding and not r.is_vision]

    def all_models(self) -> list[ModelRecord]:
        return list(self._records.values())

    def check_availability(self, timeout: int = 3, force_refresh: bool = False) -> dict[str, bool]:
        installed = _fetch_installed_names(timeout=timeout, force_refresh=force_refresh)
        return {name: (name in installed) for name in self._records}

    def available_models(self, timeout: int = 3) -> list[ModelRecord]:
        avail = self.check_availability(timeout=timeout)
        return [r for r in self._records.values() if avail.get(r.name, False)]

    def select_model(
        self,
        task: TaskType,
        fallback: bool = True,
        installed_names: set[str] | None = None,
    ) -> str:
        """
        Return the best installed local model name for a task.
        Falls back across local inference models if preferred is missing.
        """
        record = self.for_task(task)
        installed = (
            installed_names
            if installed_names is not None
            else _fetch_installed_names(timeout=config.ollama.health_timeout)
        )

        if record is None:
            return config.models.general

        if not installed:
            # Ollama offline or unreachable — return configured preferred name
            return record.name

        if record.name in installed:
            return record.name

        if fallback and not record.is_embedding and not record.is_vision:
            for candidate in (config.models.general, config.models.reasoning, config.models.coding):
                if candidate in installed:
                    return candidate
            # Any installed non-embedding/non-vision model
            for name in sorted(installed):
                rec = self._records.get(name)
                if rec is None or (not rec.is_embedding and not rec.is_vision):
                    return name

        return record.name

    def get_status_panel(self, router_metrics: dict | None = None, timeout: int = 3) -> list[dict]:
        """
        Build live status entries for every configured & installed local model.
        Combines static capabilities, /api/tags installed status, /api/ps loaded
        status, and router execution metrics (last error, response time).
        """
        installed_raw = {m.get("name", ""): m for m in _fetch_installed_models(timeout=timeout, force_refresh=True)}
        running = get_running_models(timeout=timeout)
        metrics = router_metrics or {}
        ollama_up = len(installed_raw) > 0 or bool(running)

        seen: set[str] = set()
        rows: list[dict] = []

        for r in list(self._records.values()) + [_VISION_RECORD]:
            seen.add(r.name)
            inst_info = installed_raw.get(r.name)
            is_installed = inst_info is not None
            is_loaded = r.name in running
            m_stat = metrics.get(r.name, {})
            size_mb = (
                round(inst_info.get("size", 0) / (1024 * 1024), 1)
                if inst_info and inst_info.get("size")
                else r.size_mb
            )
            rows.append({
                "name": r.name,
                "purpose": r.task.upper(),
                "description": r.description,
                "family": (inst_info or {}).get("details", {}).get("family", r.family) if inst_info else r.family,
                "parameter_size": (inst_info or {}).get("details", {}).get("parameter_size", r.parameter_size) if inst_info else r.parameter_size,
                "size_mb": size_mb,
                "installed": is_installed,
                "loaded": is_loaded,
                "available": is_installed,
                "supports_tools": r.supports_tools,
                "supports_think": r.supports_think,
                "last_error": m_stat.get("last_error", ""),
                "last_response_ms": m_stat.get("last_response_ms"),
                "ollama_reachable": ollama_up,
            })

        # Include any extra locally installed Ollama models not in _STATIC_REGISTRY
        for name, inst_info in sorted(installed_raw.items()):
            if name in seen or not name:
                continue
            m_stat = metrics.get(name, {})
            rows.append({
                "name": name,
                "purpose": "CUSTOM",
                "description": "Additional locally installed Ollama model.",
                "family": inst_info.get("details", {}).get("family", "—"),
                "parameter_size": inst_info.get("details", {}).get("parameter_size", "—"),
                "size_mb": round(inst_info.get("size", 0) / (1024 * 1024), 1),
                "installed": True,
                "loaded": name in running,
                "available": True,
                "supports_tools": False,
                "supports_think": False,
                "last_error": m_stat.get("last_error", ""),
                "last_response_ms": m_stat.get("last_response_ms"),
                "ollama_reachable": True,
            })

        return rows

    def summary(self) -> list[dict]:
        return [
            {
                "name":           r.name,
                "task":           r.task,
                "family":         r.family,
                "parameter_size": r.parameter_size,
                "size_mb":        r.size_mb,
                "supports_tools": r.supports_tools,
                "supports_think": r.supports_think,
                "is_embedding":   r.is_embedding,
                "is_vision":      r.is_vision,
                "description":    r.description,
            }
            for r in self._records.values()
        ]


registry = ModelRegistry()
