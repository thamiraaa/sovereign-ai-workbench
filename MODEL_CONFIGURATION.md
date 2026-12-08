# SOVEREIGN AI Workbench — Model Configuration Guide

## 1. Local Model Routing Matrix

Configured in `backend/configuration.py` and `sovereign.toml`:

| Task Capability | Default Model | Family / Params | Disk Size | Purpose |
|---|---|---|---|---|
| `reasoning` | `qwen3:4b` | Qwen3 / 4.0B | ~2.5 GB | Complex analysis, risk review, document Q&A |
| `general` | `llama3.2:latest` | Llama 3 / 3.2B | ~2.0 GB | Fast conversation & default agent planner |
| `coding` | `qwen2.5-coder:3b` | Qwen2.5-Coder / 3.1B | ~1.9 GB | Python/script generation & technical code help |
| `vision` | `moondream:1.8b` | Phi2 + CLIP / 1B | ~1.7 GB | Local image & diagram analysis |
| `embeddings` | `nomic-embed-text:latest` | Nomic-BERT / 137M | ~274 MB | 768-dim local text embeddings for ChromaDB |

## 2. Runtime Configuration (`sovereign.toml`)

```toml
[ollama]
base_url = "http://localhost:11434"

[vision]
model = "moondream:1.8b"

[rag]
embed_model = "nomic-embed-text:latest"
collection_name = "sovereign_docs"
chunk_size = 400
chunk_overlap = 40
top_k = 5

[agent]
max_steps = 12
max_retries = 2
step_timeout = 120
plan_timeout = 45
model = "llama3.2:latest"
```

## 3. Hardware-Conscious Execution

On 16 GB RAM CPU-only workstations, Ollama loads models on demand. Avoid forcing multiple 2–2.5 GB models into memory concurrently; `llama3.2:latest` is configured as the default agent planner for fast cold-start and reliable JSON formatting, while `qwen3:4b` `<think>...</think>` blocks are automatically stripped by `backend/agent/orchestrator.py` when `qwen3:4b` is selected.

## 4. Fallback & Endpoint Security

- `is_local_endpoint()` blocks non-local endpoints.
- `generate_with_metadata()` checks `/api/tags` before dispatching, automatically falls back across installed local text models when `allow_fallback=True`, and records per-model latency (`last_response_ms`) and `last_error` for **Model Center**.
