"""
SOVEREIGN AI - Embedding Manager
Generates text embeddings via nomic-embed-text:latest through local Ollama.
No cloud APIs. No external embedding services.
Confidential document text is never logged.
"""

from __future__ import annotations

import requests

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

# Expected embedding dimension for nomic-embed-text:latest
_EXPECTED_DIM = 768


def check_embed_model() -> dict:
    """
    Verify that the embedding model is installed and responsive.

    Returns:
        {"available": bool, "model": str, "message": str, "dim": int | None}
    Never raises.
    """
    model = config.models.embeddings
    try:
        resp = requests.get(config.ollama.tags_url, timeout=config.ollama.health_timeout)
        resp.raise_for_status()
        installed = {m["name"] for m in resp.json().get("models", [])}
    except Exception as exc:
        return {"available": False, "model": model,
                "message": f"Ollama unreachable: {exc}", "dim": None}

    if model not in installed:
        return {
            "available": False, "model": model,
            "message": f"{model} not installed. Pull with: ollama pull {model}",
            "dim": None,
        }

    # Quick probe: embed a single token to confirm the model responds
    try:
        probe = _call_embed(["test"], timeout=config.rag.embed_timeout)
        dim   = len(probe[0]) if probe else None
        return {"available": True, "model": model,
                "message": f"{model} ready (dim={dim}).", "dim": dim}
    except Exception as exc:
        return {"available": False, "model": model,
                "message": f"Embed probe failed: {exc}", "dim": None}


def embed_texts(texts: list[str], batch_size: int | None = None) -> list[list[float]]:
    """
    Generate embeddings for a list of texts using nomic-embed-text via Ollama.

    - Processes in batches to avoid memory pressure on 16 GB RAM.
    - Returns a list of float vectors, one per input text.
    - Raises RuntimeError on connection failure or model unavailability.
    - Never logs the content of texts.
    """
    if not texts:
        return []

    batch_size = batch_size or config.rag.embed_batch_size
    all_embeddings: list[list[float]] = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        _log.debug("Embedding batch %d-%d of %d texts",
                   i, i + len(batch) - 1, len(texts))
        batch_embeddings = _call_embed(batch, timeout=config.rag.embed_timeout)
        all_embeddings.extend(batch_embeddings)

    _validate_dimensions(all_embeddings)
    return all_embeddings


def embed_query(query: str) -> list[float]:
    """
    Generate an embedding for a single query string.
    Raises RuntimeError on failure.
    """
    results = embed_texts([query])
    if not results:
        raise RuntimeError("embed_query returned empty result")
    return results[0]


# ── Internal ──────────────────────────────────────────────────────────────────

def _call_embed(texts: list[str], timeout: int) -> list[list[float]]:
    """
    Call the Ollama /api/embed endpoint (v0.1.26+ batch API).
    Falls back to /api/embeddings (single-text legacy API) if needed.
    Raises RuntimeError on any failure.
    """
    model = config.models.embeddings

    # Try the modern batch endpoint first (/api/embed)
    try:
        resp = requests.post(
            config.ollama.base_url + "/api/embed",
            json={"model": model, "input": texts},
            timeout=timeout,
        )
        if resp.status_code == 200:
            data = resp.json()
            # Modern API returns {"embeddings": [[...], ...]}
            if "embeddings" in data:
                return data["embeddings"]

    except requests.exceptions.RequestException:
        pass  # fall through to legacy endpoint

    # Fall back to legacy /api/embeddings (one text at a time)
    embeddings = []
    for text in texts:
        try:
            resp = requests.post(
                config.ollama.embed_url,
                json={"model": model, "prompt": text},
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if "embedding" not in data:
                raise RuntimeError(f"No 'embedding' key in response: {list(data.keys())}")
            embeddings.append(data["embedding"])
        except requests.exceptions.ConnectionError as exc:
            raise RuntimeError(f"Ollama not running: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise RuntimeError(
                f"Embedding timed out after {timeout}s. "
                "Try reducing batch size or restarting Ollama."
            ) from exc
        except requests.exceptions.HTTPError as exc:
            raise RuntimeError(f"Ollama HTTP error: {exc}") from exc

    return embeddings


def _validate_dimensions(embeddings: list[list[float]]) -> None:
    """
    Warn if embedding dimensions are inconsistent.
    Does not raise — inconsistent dims are logged as warnings.
    """
    if not embeddings:
        return
    dims = {len(e) for e in embeddings}
    if len(dims) > 1:
        _log.warning("Inconsistent embedding dimensions detected: %s", dims)
    dim = next(iter(dims))
    if dim != _EXPECTED_DIM:
        _log.debug("Embedding dim=%d (expected %d for nomic-embed-text)", dim, _EXPECTED_DIM)
