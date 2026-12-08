"""
SOVEREIGN AI - Centralized Configuration
Single source of truth for all runtime settings.
Supports optional TOML override at <project_root>/sovereign.toml.
No cloud endpoints. No external APIs.
"""

from __future__ import annotations
import os
from pathlib import Path
from dataclasses import dataclass, field
import tomllib  # stdlib in Python 3.11+

# ── Air-gapped / Localhost Safeguards (must run before chromadb / requests) ──
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
_existing_no_proxy = os.environ.get("NO_PROXY", os.environ.get("no_proxy", ""))
_local_hosts = [h.strip() for h in _existing_no_proxy.split(",") if h.strip()]
for _host in ("localhost", "127.0.0.1", "::1"):
    if _host not in _local_hosts:
        _local_hosts.append(_host)
os.environ["NO_PROXY"] = ",".join(_local_hosts)
os.environ["no_proxy"] = os.environ["NO_PROXY"]


# ── Project root (two levels up from this file) ───────────────────────────────
_ROOT = Path(__file__).resolve().parent.parent
_TOML = _ROOT / "sovereign.toml"


def _load_toml() -> dict:
    """Load sovereign.toml if it exists, otherwise return empty dict."""
    if _TOML.exists():
        try:
            with open(_TOML, "rb") as f:
                return tomllib.load(f)
        except Exception:
            pass
    return {}


_TOML_DATA = _load_toml()


def _t(*keys: str, default=None):
    """Read a nested key from TOML data, e.g. _t('ollama', 'base_url')."""
    node = _TOML_DATA
    for k in keys:
        if not isinstance(node, dict):
            return default
        node = node.get(k, default)
    return node if node is not None else default


# ── Paths ─────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Paths:
    root:           Path = _ROOT
    backend:        Path = _ROOT / "backend"
    frontend:       Path = _ROOT / "frontend"
    logs:           Path = _ROOT / "logs"
    uploads:        Path = _ROOT / "uploads"
    outputs:        Path = _ROOT / "outputs"
    knowledge_base: Path = _ROOT / "knowledge_base"
    models:         Path = _ROOT / "models"
    tools:          Path = _ROOT / "tools"
    tests:          Path = _ROOT / "tests"

    # SQLite databases
    audit_db: Path = _ROOT / "logs" / "audit.db"
    app_db:   Path = _ROOT / "logs" / "sovereign.db"
    docs_db:  Path = _ROOT / "logs" / "documents.db"

    def ensure_all(self) -> None:
        """Create all required directories if they do not exist."""
        for p in (self.logs, self.uploads, self.outputs,
                  self.knowledge_base, self.models, self.tools):
            p.mkdir(parents=True, exist_ok=True)


# ── Ollama ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Ollama:
    base_url:               str = "http://localhost:11434"
    chat_endpoint:          str = "/api/chat"
    tags_endpoint:          str = "/api/tags"
    embed_endpoint:         str = "/api/embeddings"
    request_timeout:        int = 300
    health_timeout:         int = 3
    embed_timeout:          int = 30
    connect_timeout:        int = 5
    num_ctx:                int = 4096
    num_predict:            int = 1024
    num_gpu:                int = -1     # -1 = auto-offload all layers to GPU if present
    num_thread:             int = 0      # 0 = let Ollama pick optimal CPU threads
    keep_alive:             str = "15m"  # keep model hot in VRAM/RAM between prompts
    availability_cache_ttl: int = 30

    @property
    def chat_url(self) -> str:
        return self.base_url + self.chat_endpoint

    @property
    def tags_url(self) -> str:
        return self.base_url + self.tags_endpoint

    @property
    def embed_url(self) -> str:
        return self.base_url + self.embed_endpoint


def _make_ollama() -> _Ollama:
    return _Ollama(
        base_url=_t("ollama", "base_url", default="http://localhost:11434"),
        request_timeout=int(_t("ollama", "request_timeout", default=300)),
        num_ctx=int(_t("ollama", "num_ctx", default=4096)),
        num_predict=int(_t("ollama", "num_predict", default=1024)),
        num_gpu=int(_t("ollama", "num_gpu", default=-1)),
        num_thread=int(_t("ollama", "num_thread", default=0)),
        keep_alive=str(_t("ollama", "keep_alive", default="15m")),
    )


# ── Models ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Models:
    reasoning:  str = "qwen3:4b"
    coding:     str = "qwen2.5-coder:3b"
    general:    str = "llama3.2:latest"
    embeddings: str = "nomic-embed-text:latest"
    vision:     str = "moondream:1.8b"

    def as_dict(self) -> dict[str, str]:
        return {
            "reasoning":  self.reasoning,
            "coding":     self.coding,
            "general":    self.general,
            "embeddings": self.embeddings,
            "vision":     self.vision,
        }

    def all_inference_models(self) -> list[str]:
        return [self.reasoning, self.coding, self.general]

    def all_models(self) -> list[str]:
        return [self.reasoning, self.coding, self.general,
                self.embeddings, self.vision]


# ── OCR ───────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _OCR:
    # Tesseract executable path — override in sovereign.toml if not on PATH
    tesseract_cmd: str = "tesseract"
    # Common Windows install location (UB-Mannheim installer)
    windows_default: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    dpi: int = 200          # render DPI for scanned PDF pages
    enabled: bool = True    # set False to skip OCR entirely


def _make_ocr() -> _OCR:
    cmd = _t("ocr", "tesseract_cmd", default=None)
    if cmd:
        return _OCR(tesseract_cmd=cmd)
    # Auto-detect Windows default path
    win_path = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if win_path.exists():
        return _OCR(tesseract_cmd=str(win_path))
    return _OCR()


# ── Vision ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Vision:
    model:           str  = "moondream:1.8b"
    size_mb:         int  = 1_500
    enabled:         bool = False   # only True after successful image-analysis test
    prompt_default:  str  = "Describe this image in detail."
    vision_timeout:  int  = 120     # dedicated timeout for vision inference (seconds)


# ── Documents ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Documents:
    allowed_extensions: frozenset = frozenset({
        ".pdf", ".docx", ".txt", ".csv", ".xlsx", ".png", ".jpg", ".jpeg"
    })
    max_upload_bytes:     int = 50 * 1024 * 1024   # 50 MB
    max_preview_chars:    int = 10_000
    max_doc_context:      int = 6_000              # chars sent to LLM
    max_chat_doc_context: int = 3_600              # bounded top-K attachment budget for chat
    attachment_top_k:     int = 4                  # max retrieved chunks per attached doc


# ── RAG ──────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _RAG:
    embed_model:      str  = "nomic-embed-text:latest"
    chroma_path:      Path = _ROOT / "knowledge_base" / "chroma"
    collection_name:  str  = "sovereign_docs"
    chunk_size:       int  = 400
    chunk_overlap:    int  = 40
    top_k:            int  = 5
    embed_timeout:    int  = 60
    embed_batch_size: int  = 8
    max_context_chars: int = 3_600
    query_cache_ttl:  int  = 120


def _make_rag() -> _RAG:
    return _RAG(
        embed_model     = _t("rag", "embed_model",     default="nomic-embed-text:latest"),
        chroma_path     = Path(_t("rag", "chroma_path", default=str(_ROOT / "knowledge_base" / "chroma"))),
        collection_name = _t("rag", "collection_name", default="sovereign_docs"),
        chunk_size      = int(_t("rag", "chunk_size",   default=400)),
        chunk_overlap   = int(_t("rag", "chunk_overlap", default=40)),
        top_k           = int(_t("rag", "top_k",        default=5)),
        embed_timeout   = int(_t("rag", "embed_timeout", default=60)),
        embed_batch_size= int(_t("rag", "embed_batch_size", default=8)),
    )


# ── Agent ─────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Agent:
    max_steps:          int = 12          # hard ceiling on agent loop iterations
    max_retries:        int = 2           # per-tool retry limit
    step_timeout:       int = 120         # seconds per tool call
    plan_timeout:       int = 45          # seconds for the planning LLM call
    model:              str = "llama3.2:latest"  # default reasoning model
    agent_db:           Path = _ROOT / "logs" / "agents.db"
    outputs_dir:        Path = _ROOT / "outputs"
    # Directories the agent is allowed to read from (path traversal guard)
    allowed_read_dirs:  tuple = (_ROOT / "uploads", _ROOT / "knowledge_base",
                                 _ROOT / "outputs")
    # Approval-required actions
    destructive_tools:  tuple = ("delete_document",)


def _make_agent() -> _Agent:
    return _Agent(
        max_steps   = int(_t("agent", "max_steps",   default=12)),
        max_retries = int(_t("agent", "max_retries", default=2)),
        step_timeout= int(_t("agent", "step_timeout",default=120)),
        plan_timeout= int(_t("agent", "plan_timeout",default=45)),
        model       = _t("agent", "model",           default="llama3.2:latest"),
    )


# ── Limits ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Limits:
    max_upload_bytes:  int   = 50 * 1024 * 1024
    max_doc_context:   int   = 6_000
    max_audit_records: int   = 200
    internet_timeout:  float = 2.0
    chunk_size:        int   = 500
    chunk_overlap:     int   = 50
    max_rag_results:   int   = 5


# ── App ───────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _App:
    name:    str = "SOVEREIGN"
    version: str = "1.0.0"
    tagline: str = "Industrial AI Workbench"
    port:    int = 8501


# ── Root config ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class SovereignConfig:
    paths:     _Paths     = field(default_factory=_Paths)
    ollama:    _Ollama    = field(default_factory=_make_ollama)
    models:    _Models    = field(default_factory=_Models)
    ocr:       _OCR       = field(default_factory=_make_ocr)
    vision:    _Vision    = field(default_factory=_Vision)
    documents: _Documents = field(default_factory=_Documents)
    limits:    _Limits    = field(default_factory=_Limits)
    rag:       _RAG       = field(default_factory=_make_rag)
    agent:     _Agent     = field(default_factory=_make_agent)
    app:       _App       = field(default_factory=_App)


# ── Singleton ─────────────────────────────────────────────────────────────────
config = SovereignConfig()
