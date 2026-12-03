"""
SOVEREIGN AI - Model Registry
Metadata, capability flags, and selection logic for all local Ollama models.
No cloud APIs. All models run on localhost:11434.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal
import requests

from backend.configuration import config

TaskType = Literal["reasoning", "coding", "general", "embeddings"]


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
    description:    str  = ""

    @property
    def available(self) -> bool:
        """Live check — queries Ollama tags endpoint."""
        return _is_installed(self.name)


# ── Static registry (known models for this deployment) ───────────────────────

_STATIC_REGISTRY: list[ModelRecord] = [
    ModelRecord(
        name="qwen3:4b",
        task="reasoning",
        family="qwen3",
        parameter_size="4B",
        size_mb=2_300,
        supports_tools=True,
        supports_think=True,
        description="Primary reasoning model. Supports thinking mode for complex analysis.",
    ),
    ModelRecord(
        name="qwen2.5-coder:3b",
        task="coding",
        family="qwen2.5-coder",
        parameter_size="3B",
        size_mb=1_800,
        supports_tools=True,
        supports_think=False,
        description="Dedicated code generation and review model.",
    ),
    ModelRecord(
        name="llama3.2:latest",
        task="general",
        family="llama3",
        parameter_size="3B",
        size_mb=1_900,
        supports_tools=True,
        supports_think=False,
        description="General-purpose conversational model.",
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
        description="Local text embedding model for RAG pipeline.",
    ),
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _is_installed(model_name: str, timeout: int = 3) -> bool:
    try:
        resp = requests.get(config.ollama.tags_url, timeout=timeout)
        resp.raise_for_status()
        installed = {m["name"] for m in resp.json().get("models", [])}
        return model_name in installed
    except requests.exceptions.RequestException:
        return False


def _fetch_installed_names(timeout: int = 3) -> set[str]:
    try:
        resp = requests.get(config.ollama.tags_url, timeout=timeout)
        resp.raise_for_status()
        return {m["name"] for m in resp.json().get("models", [])}
    except requests.exceptions.RequestException:
        return set()


# ── Registry class ────────────────────────────────────────────────────────────

class ModelRegistry:
    """
    Central registry for all SOVEREIGN local models.
    Provides lookup, availability checking, and task-based selection.
    """

    def __init__(self, records: list[ModelRecord] | None = None) -> None:
        self._records: dict[str, ModelRecord] = {
            r.name: r for r in (records or _STATIC_REGISTRY)
        }

    # ── Lookup ────────────────────────────────────────────────────────────────

    def get(self, name: str) -> ModelRecord | None:
        return self._records.get(name)

    def for_task(self, task: TaskType) -> ModelRecord | None:
        """Return the registered model for a given task type."""
        task_map: dict[TaskType, str] = {
            "reasoning":  config.models.reasoning,
            "coding":     config.models.coding,
            "general":    config.models.general,
            "embeddings": config.models.embeddings,
        }
        name = task_map.get(task)
        return self._records.get(name) if name else None

    def all_inference(self) -> list[ModelRecord]:
        """All non-embedding models."""
        return [r for r in self._records.values() if not r.is_embedding]

    def all_models(self) -> list[ModelRecord]:
        return list(self._records.values())

    # ── Availability ──────────────────────────────────────────────────────────

    def check_availability(self, timeout: int = 3) -> dict[str, bool]:
        """
        Return {model_name: bool} for all registered models.
        Single Ollama API call — efficient.
        """
        installed = _fetch_installed_names(timeout=timeout)
        return {name: (name in installed) for name in self._records}

    def available_models(self, timeout: int = 3) -> list[ModelRecord]:
        """Return only models currently installed in Ollama."""
        avail = self.check_availability(timeout=timeout)
        return [r for r in self._records.values() if avail.get(r.name, False)]

    # ── Selection ─────────────────────────────────────────────────────────────

    def select_model(self, task: TaskType, fallback: bool = True) -> str:
        """
        Return the model name for a task.
        If the preferred model is unavailable and fallback=True,
        returns the general model name instead.
        """
        record = self.for_task(task)
        if record is None:
            return config.models.general

        if fallback and not _is_installed(record.name):
            general = self.for_task("general")
            return general.name if general else config.models.general

        return record.name

    # ── Summary ───────────────────────────────────────────────────────────────

    def summary(self) -> list[dict]:
        """Serialisable summary for UI display."""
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
                "description":    r.description,
            }
            for r in self._records.values()
        ]


# ── Singleton ─────────────────────────────────────────────────────────────────
registry = ModelRegistry()
