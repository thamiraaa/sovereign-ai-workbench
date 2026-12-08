"""
SOVEREIGN AI - Health Monitor
Four independent status checks: Internet, Ollama, Models, Runtime.
Each check is independent — Ollama can be online while internet is offline.
"""

import concurrent.futures
import requests
import socket
from datetime import datetime, timezone
from dataclasses import dataclass

from backend.configuration import config

OLLAMA_BASE = config.ollama.base_url

# Lightweight connectivity targets — try multiple, succeed if any responds
_CONNECTIVITY_TARGETS = [
    ("1.1.1.1", 53),   # Cloudflare DNS
    ("8.8.8.8", 53),   # Google DNS
    ("9.9.9.9", 53),   # Quad9 DNS
]


@dataclass
class HealthStatus:
    internet: str        # "online" | "offline" | "unknown"
    ollama: str          # "online" | "offline"
    model_count: int
    models: list[dict]   # [{name, size_mb}]
    runtime: str         # "running" | "degraded"
    checked_at: str


def _probe_target(host: str, port: int, timeout: float) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect((host, port))
        return True
    except (socket.timeout, socket.error, OSError):
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def _check_internet(timeout: float = 1.0) -> str:
    """
    Try TCP connections to multiple DNS servers concurrently.
    Returns 'online' if ANY succeeds, 'offline' if ALL fail.
    Does not send any data — pure TCP handshake only.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(_CONNECTIVITY_TARGETS)) as pool:
        futures = [
            pool.submit(_probe_target, host, port, timeout)
            for host, port in _CONNECTIVITY_TARGETS
        ]
        for fut in concurrent.futures.as_completed(futures):
            try:
                if fut.result():
                    return "online"
            except Exception:
                continue
    return "offline"


def _check_ollama() -> tuple[str, list[dict]]:
    """Check local Ollama and return (status, models_list)."""
    try:
        resp = requests.get(config.ollama.tags_url, timeout=config.ollama.health_timeout)
        resp.raise_for_status()
        raw_models = resp.json().get("models", [])
        models = []
        for m in raw_models:
            size_bytes = m.get("size", 0)
            models.append({
                "name": m.get("name", "unknown"),
                "size_mb": round(size_bytes / (1024 * 1024), 0) if size_bytes else 0,
                "family": m.get("details", {}).get("family", ""),
                "parameter_size": m.get("details", {}).get("parameter_size", ""),
            })
        return "online", models
    except requests.exceptions.RequestException:
        return "offline", []


def get_health() -> HealthStatus:
    """Run all four health checks concurrently and return a HealthStatus."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        inet_fut = pool.submit(_check_internet, 1.0)
        olm_fut = pool.submit(_check_ollama)
        internet = inet_fut.result()
        ollama_status, models = olm_fut.result()

    # Runtime is "running" only if Ollama is reachable
    # It's "degraded" if Ollama is offline (core inference unavailable)
    runtime = "running" if ollama_status == "online" else "degraded"

    return HealthStatus(
        internet=internet,
        ollama=ollama_status,
        model_count=len(models),
        models=models,
        runtime=runtime,
        checked_at=datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
    )


def status_color(status: str) -> str:
    """Map a status string to a CSS class suffix."""
    return {
        "online": "online",
        "running": "online",
        "offline": "offline",
        "degraded": "warn",
        "unknown": "warn",
    }.get(status, "warn")


def status_badge_class(status: str) -> str:
    return {
        "online": "sv-badge-green",
        "running": "sv-badge-green",
        "offline": "sv-badge-red",
        "degraded": "sv-badge-amber",
        "unknown": "sv-badge-amber",
    }.get(status, "sv-badge-amber")
