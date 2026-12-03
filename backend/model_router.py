"""
SOVEREIGN AI - Model Router
Task detection and local Ollama inference dispatch.
All inference runs on localhost — no cloud APIs.
"""

import requests
from backend.configuration import config
from backend.model_registry import registry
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
    "function", "algorithm",
})

_REASONING_KEYWORDS = frozenset({
    "analyse", "analyze", "explain",
    "compare", "reason", "summarize",
    "report", "inspection", "calculate",
})


# ── Public API ────────────────────────────────────────────────────────────────

def detect_task_type(prompt: str) -> str:
    """
    Classify a prompt as 'coding', 'reasoning', or 'general'.
    Keyword-based; case-insensitive.
    """
    lower = prompt.lower()
    if any(kw in lower for kw in _CODING_KEYWORDS):
        return "coding"
    if any(kw in lower for kw in _REASONING_KEYWORDS):
        return "reasoning"
    return "general"


def check_model_availability(timeout: int | None = None) -> dict[str, bool]:
    """
    Return {model_name: bool} availability map from local Ollama.
    Uses registry for the model list; single HTTP call.
    """
    t = timeout if timeout is not None else config.ollama.health_timeout
    return registry.check_availability(timeout=t)


def generate_response(prompt: str, model: str | None = None) -> str:
    """
    Generate a response from the appropriate local model.
    If model is not specified, auto-routes based on task type.
    Returns the response string or an error message.
    """
    task_type     = detect_task_type(prompt)
    selected      = model or registry.select_model(task_type)  # type: ignore[arg-type]

    _log.info("Task: %s | Model: %s | Prompt length: %d", task_type, selected, len(prompt))

    payload = {
        "model":    selected,
        "messages": [{"role": "user", "content": prompt}],
        "stream":   False,
    }

    try:
        resp = requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=config.ollama.request_timeout,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        _log.debug("Response received (%d chars)", len(content))
        return content

    except requests.exceptions.ConnectionError:
        msg = "Ollama is not running. Start it with: ollama serve"
        _log.error(msg)
        return f"[SOVEREIGN ERROR] {msg}"

    except requests.exceptions.Timeout:
        msg = f"Model {selected} timed out after {config.ollama.request_timeout}s."
        _log.error(msg)
        return f"[SOVEREIGN ERROR] {msg}"

    except requests.exceptions.HTTPError as exc:
        msg = f"Ollama HTTP error: {exc}"
        _log.error(msg)
        return f"[SOVEREIGN ERROR] {msg}"

    except (KeyError, ValueError) as exc:
        msg = f"Unexpected response format from Ollama: {exc}"
        _log.error(msg)
        return f"[SOVEREIGN ERROR] {msg}"


# ── CLI entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Welcome to SOVEREIGN AI!")
    while True:
        prompt = input("\nEnter your task (type exit to quit): ")
        if prompt.lower() == "exit":
            print("SOVEREIGN AI shutting down.")
            break
        if not prompt.strip():
            print("Please enter a task.")
            continue
        print("\nSOVEREIGN RESPONSE:\n")
        print(generate_response(prompt))
