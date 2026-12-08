"""
SOVEREIGN AI - Main Enterprise Workbench Application
Secure, Offline-First, On-Premise Multimodal Agentic AI Workbench.
"""

from __future__ import annotations

import importlib
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.auth import (
    Permission,
    check_frontend_permission,
    get_allowed_pages,
    get_auth_audit_log,
    invalidate_session,
    require_permission_ui,
    verify_session,
)
from backend.utils import get_logger

_log = get_logger(__name__)

# ── Authentication Check (before main page config) ────────────────────────────
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "session_token" not in st.session_state:
    st.session_state.session_token = None
if "user" not in st.session_state:
    st.session_state.user = None

if st.session_state.session_token:
    session = verify_session(st.session_state.session_token)
    if not session:
        st.session_state.authenticated = False
        st.session_state.session_token = None
        st.session_state.user = None

if not st.session_state.authenticated or st.session_state.user is None:
    st.set_page_config(
        page_title="SOVEREIGN | Sign In",
        page_icon="⚙",
        layout="centered",
        initial_sidebar_state="collapsed",
    )
    from frontend.login import show_login_page
    show_login_page()
    st.stop()

# ── Authenticated App Bootstrap ───────────────────────────────────────────────
st.set_page_config(
    page_title="SOVEREIGN | Industrial AI Workbench",
    page_icon="⚙",
    layout="wide",
    initial_sidebar_state="expanded",
)

from backend.attachment_context import (
    CachedAttachment,
    build_bounded_history,
    get_or_extract_attachment,
    retrieve_relevant_chunks,
)
from backend.audit_logger import export_csv, get_recent_events, log_event
from backend.code_sandbox import run_in_sandbox
from backend.config_validation import is_local_endpoint
from backend.configuration import config
from backend.db_encryption import get_application_db_specs, get_encryption_status
from backend.document_processor import extract, validate_upload
from backend.document_store import (
    clear_index_status,
    document_count,
    get_document_by_id,
    list_documents,
)
import backend.model_router as _mr_mod
if not hasattr(_mr_mod, "stream_with_metadata") or not hasattr(_mr_mod, "preload_model"):
    for _mod_name in (
        "backend.configuration",
        "backend.model_registry",
        "backend.model_router",
        "backend.rag.vector_store",
        "backend.rag.rag_manager",
        "backend.rag",
        "frontend.health",
        "frontend.styles",
        "frontend.views.enterprise_views",
    ):
        if _mod_name in sys.modules:
            importlib.reload(sys.modules[_mod_name])

from backend.model_registry import registry as model_registry
from backend.model_router import (
    EMBED_MODEL,
    MODELS,
    check_model_availability,
    detect_task_type,
    generate_with_metadata,
    preload_model,
    stream_with_metadata,
)
from backend.network_monitor import get_network_monitor_snapshot
from backend.ocr_manager import check_ocr_status
from backend.rag import (
    RAGResult,
    ask,
    ask_stream,
    check_embed_model,
    collection_stats,
    delete_from_index,
)
from backend.rag.sync import (
    delete_document_everywhere,
    eligible_documents,
    reindex_document,
)
from backend.report.approval_manager import ApprovalManager
from backend.report.report_manager import ReportManager
from backend.upload_manager import process_upload
from backend.vision_manager import analyze_image, check_vision_status, verify_vision_live
from frontend.health import get_health
from frontend.report_viewer import display_preview, get_file_size_readable
from frontend.styles import inject_css
from frontend.views.enterprise_views import (
    render_approvals_page,
    render_dashboard,
    render_model_center,
    render_spreadsheet_intelligence,
    render_system_settings,
)

inject_css()

# Use centralized config URL (never hardcoded)
_OLLAMA_CHAT_URL = config.ollama.chat_url

if "health" not in st.session_state:
    st.session_state.health = get_health()
if "messages" not in st.session_state:
    st.session_state.messages = []

user = st.session_state.user
health = st.session_state.health
online = health.ollama == "online"
model_names = [m["name"] for m in health.models]
text_model_names = [
    m["name"] for m in health.models
    if m["name"] != EMBED_MODEL and m["name"] != config.vision.model
]

# ── Role-Based Navigation (Synced Top Pills + Sidebar) ────────────────────────
allowed_pages = get_allowed_pages(user.role)
if "nav_page" not in st.session_state or st.session_state.nav_page not in allowed_pages:
    st.session_state.nav_page = allowed_pages[0]

with st.sidebar:
    st.markdown("""
    <div style="padding: 6px 0 4px 0;">
        <div class="sv-brand">
            <span style="background:linear-gradient(135deg,#E2AC3B,#B87D14);color:#1F1609;width:30px;height:30px;border-radius:8px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;">SV</span>
            <span class="sv-brand-gold">SOVEREIGN</span>
        </div>
        <div class="sv-brand-sub">ON-PREMISE AI WORKBENCH</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

    st.markdown('<div class="sv-nav-label">WORKSPACES</div>', unsafe_allow_html=True)
    sidebar_choice = st.radio(
        "nav",
        allowed_pages,
        index=allowed_pages.index(st.session_state.nav_page),
        label_visibility="collapsed",
        key="sidebar_nav_radio",
    )
    if sidebar_choice != st.session_state.nav_page:
        st.session_state.nav_page = sidebar_choice
        st.rerun()

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="sv-nav-label">SYSTEM HEALTH</div>', unsafe_allow_html=True)

    inet_cls = "sv-sys-val-on" if health.internet == "online" else ("sv-sys-val-off" if health.internet == "offline" else "sv-sys-val-warn")
    olm_cls = "sv-sys-val-on" if online else "sv-sys-val-off"
    run_cls = "sv-sys-val-on" if health.runtime == "running" else "sv-sys-val-warn"

    st.markdown(f"""
    <div class="sv-sys-health">
        <div class="sv-sys-row">
            <span class="sv-sys-key">Internet</span>
            <span class="{inet_cls}">{health.internet.upper()}</span>
        </div>
        <div class="sv-sys-row">
            <span class="sv-sys-key">Ollama</span>
            <span class="{olm_cls}">{health.ollama.upper()}</span>
        </div>
        <div class="sv-sys-row">
            <span class="sv-sys-key">Models</span>
            <span class="sv-sys-val-on">{health.model_count}</span>
        </div>
        <div class="sv-sys-row">
            <span class="sv-sys-key">Runtime</span>
            <span class="{run_cls}">{health.runtime.upper()}</span>
        </div>
        <div style="font-size:10px;color:#8A8176;margin-top:8px;">
            Checked {health.checked_at}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("Refresh Status", use_container_width=True, key="sidebar_refresh_btn"):
        st.session_state.health = get_health()
        st.rerun()

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

    role_color = {
        "administrator": "#B91C1C",
        "analyst": "#1F7A4D",
        "reviewer": "#B87D14",
    }.get(user.role.value, "#6E614E")

    st.markdown(f"""
    <div style="background: #FBF7EE; padding: 12px 14px; border-radius: 12px; border: 1px solid #EDE2CB; margin-bottom: 10px;">
        <div style="font-size: 10px; color: #8C7D65; text-transform: uppercase; letter-spacing: 1.4px; font-weight:700; margin-bottom: 4px;">Authenticated User</div>
        <div style="font-weight: 700; font-size: 14px; color: #1F1A14; margin-bottom: 6px;">{user.username}</div>
        <div style="display: inline-block; background: {role_color}; color: #FFFFFF; padding: 3px 10px; border-radius: 999px; font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px;">
            {user.role.value}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("Sign Out", use_container_width=True, key="sidebar_logout_btn"):
        if st.session_state.session_token:
            invalidate_session(st.session_state.session_token)
            _log.info("User logged out: %s", user.username)
        st.session_state.authenticated = False
        st.session_state.session_token = None
        st.session_state.user = None
        st.rerun()

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)
    st.markdown('<p style="font-size:10px;color:#8A8176;text-align:center;letter-spacing:1.2px;font-weight:600;">SOVEREIGN v1.0 · AIR-GAPPED</p>', unsafe_allow_html=True)


page = st.session_state.nav_page

# ── Top Editorial Announcement Ribbon + Working Navigation Bar ────────────────
st.markdown("""
<div class="sv-editorial-ribbon">
    SOVEREIGN Enterprise &nbsp;·&nbsp; Strictly Air-Gapped On-Premise AI Infrastructure &nbsp;·&nbsp; Zero External Data Egress
</div>
""", unsafe_allow_html=True)
st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

_top_quick = [p for p in ("Dashboard", "AI Workbench", "Agentic Workspace", "Knowledge Base", "Reports") if p in allowed_pages]
if _top_quick:
    _nav_cols = st.columns([1.1] + [1.0] * len(_top_quick) + [1.4])
    with _nav_cols[0]:
        st.markdown(
            '<div style="padding-top:7px;font-weight:800;font-size:17px;color:#1F1A14;letter-spacing:0.6px;">'
            'SV <span style="font-size:11px;color:#9E680B;letter-spacing:2px;font-weight:800;">SOVEREIGN</span></div>',
            unsafe_allow_html=True,
        )
    for idx, pname in enumerate(_top_quick, start=1):
        with _nav_cols[idx]:
            is_act = (page == pname)
            if st.button(
                pname,
                key=f"top_nav_{pname}",
                type="primary" if is_act else "secondary",
                use_container_width=True,
            ):
                st.session_state.nav_page = pname
                st.rerun()
    with _nav_cols[-1]:
        _net_top = get_network_monitor_snapshot()
        _pill_col = "#1F7A4D" if _net_top["zero_leakage_confirmed"] else "#B91C1C"
        _pill_bg = "#E9F7EF" if _net_top["zero_leakage_confirmed"] else "#FDEDEC"
        st.markdown(
            f'<div style="display:flex;justify-content:flex-end;align-items:center;gap:8px;padding-top:5px;">'
            f'<span style="background:{_pill_bg};color:{_pill_col};border:1px solid {_pill_col}44;'
            f'border-radius:999px;padding:5px 11px;font-size:10.5px;font-weight:700;letter-spacing:0.6px;">'
            f'{_net_top["external_calls"]} EXT CALLS</span>'
            f'<span style="background:#FFFFFF;color:#9E680B;border:1px solid #E5D7BA;'
            f'border-radius:999px;padding:5px 11px;font-size:10.5px;font-weight:700;">'
            f'{user.username}</span></div>',
            unsafe_allow_html=True,
        )
st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)


def page_header(label: str, title: str):
    badge_color = "#1F7A4D" if online else "#B91C1C"
    badge_bg = "#E9F7EF" if online else "#FDEDEC"
    badge_text = "LOCAL EXECUTION" if online else "OLLAMA OFFLINE"
    st.markdown(f"""
    <div class="sv-page-header">
        <div>
            <div class="sv-breadcrumb">SOVEREIGN / {label}</div>
            <div class="sv-page-title">{title}</div>
        </div>
        <div style="background:{badge_bg};border:1px solid {badge_color}55;
                    border-radius:999px;padding:6px 14px;font-size:10.5px;
                    color:{badge_color};font-weight:700;letter-spacing:1px;">
            {badge_text}
        </div>
    </div>
    """, unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# 1. DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
if page == "Dashboard":
    render_dashboard(user, health, online)


# ══════════════════════════════════════════════════════════════════════════════
# 2. AI WORKBENCH
# ══════════════════════════════════════════════════════════════════════════════
elif page == "AI Workbench":
    page_header("AI WORKBENCH", "AI Workbench")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">INTELLIGENT MODEL INTERFACE · STEPS 1–4 & 8</div>
        <div class="sv-hero-title">Multi-Model <span>Conversation & Code Sandbox</span></div>
        <p class="sv-hero-sub">
            Stream responses from locally hosted Ollama models with instant rule-based task routing,
            cached multimodal file context, Knowledge Base RAG grounding, and an isolated Python Code Sandbox.
        </p>
    </div>
    """, unsafe_allow_html=True)

    if not online:
        st.error("Ollama is offline. Start Ollama (`ollama serve`) before sending prompts.")

    tab_chat, tab_sandbox = st.tabs(["💬 Multimodal Conversation", "🧪 Isolated Code Sandbox (Step 8)"])

    with tab_chat:
        col_cfg, col_rag, col_info = st.columns([1.4, 1.0, 1.3])
        with col_cfg:
            model_choice = st.selectbox(
                "Model Selection",
                ["Automatic Routing"] + (text_model_names or model_names),
                help="Automatic Routing selects the best installed local model based on task type.",
            )
        with col_rag:
            use_kb_context = st.checkbox(
                "Ground with Knowledge Base (RAG)",
                value=False,
                help="Retrieve top relevant passages from ChromaDB and cite source references.",
            )
            if online:
                warm_target = (
                    config.models.general if model_choice == "Automatic Routing" else model_choice
                )
                if st.button(f"⚡ Warm Up ({warm_target.split(':')[0]})", key="wb_warm_btn", use_container_width=True):
                    with st.spinner(f"Preloading {warm_target}..."):
                        ok_w, msg_w = preload_model(warm_target)
                    st.success(msg_w) if ok_w else st.warning(msg_w)
        with col_info:
            st.markdown(f"""
            <div class="sv-panel" style="padding:12px 16px;margin-bottom:0;">
                <div style="font-size:10px;color:#8C7D65;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;">Auto-routing policy</div>
                <div style="font-size:12px;margin-top:6px;color:#2D2419;line-height:1.55;">
                    Reasoning → <span style="color:#9E680B;font-weight:700;">{MODELS['reasoning']}</span><br>
                    Coding → <span style="color:#9E680B;font-weight:700;">{MODELS['coding']}</span><br>
                    General → <span style="color:#9E680B;font-weight:700;">{MODELS['general']}</span>
                </div>
            </div>""", unsafe_allow_html=True)

        if "wb_attachment_cache" not in st.session_state:
            st.session_state.wb_attachment_cache = {}

        cached_att: CachedAttachment | None = None
        att_from_session = False
        attached_file = st.file_uploader(
            "Optional file context for this conversation (PDF, DOCX, TXT, CSV, XLSX, PNG, JPG)",
            type=["pdf", "docx", "txt", "csv", "xlsx", "png", "jpg", "jpeg"],
            key="wb_attach",
        )
        if attached_file is not None:
            att_sig = (
                attached_file.name,
                getattr(attached_file, "size", 0),
                getattr(attached_file, "file_id", ""),
            )
            cached_att = st.session_state.wb_attachment_cache.get(att_sig)
            if cached_att is not None:
                att_from_session = True
            else:
                raw_bytes = attached_file.getvalue()
                cached_att, cache_hit = get_or_extract_attachment(raw_bytes, attached_file.name)
                att_from_session = cache_hit
                if cached_att.success:
                    if len(st.session_state.wb_attachment_cache) >= 5:
                        oldest_key = next(iter(st.session_state.wb_attachment_cache))
                        st.session_state.wb_attachment_cache.pop(oldest_key, None)
                    st.session_state.wb_attachment_cache[att_sig] = cached_att

            if not cached_att.success:
                if cached_att.is_image:
                    st.warning(cached_att.error)
                else:
                    st.error(cached_att.error)
                cached_att = None
            else:
                if cached_att.is_image:
                    st.image(attached_file.getvalue(), caption=cached_att.filename, width=260)
                    st.caption(
                        f"Image context ready: **{cached_att.filename}** via {cached_att.vision_model} "
                        f"({'cached' if att_from_session else f'parsed in {cached_att.parse_ms:.0f} ms'})"
                    )
                else:
                    status_note = "cached" if att_from_session else f"parsed in {cached_att.parse_ms:.0f} ms"
                    st.caption(
                        f"Attached context ready: **{cached_att.filename}** "
                        f"({cached_att.word_count:,} words · {len(cached_att.chunks)} chunks · {status_note})"
                    )

        st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("sources"):
                    with st.expander("Source References"):
                        for s in msg["sources"]:
                            st.write(f"- {s['ref']}")
                if msg.get("meta"):
                    st.caption(msg["meta"])

        prompt = st.chat_input("Ask SOVEREIGN anything..." if online else "Ollama offline — cannot process prompts")

        if prompt and online:
            prior_history = build_bounded_history(st.session_state.messages)
            detected_task = detect_task_type(prompt)
            selected_model = None if model_choice == "Automatic Routing" else model_choice

            st.session_state.messages.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)

            sources_out: list[dict] = []
            with st.chat_message("assistant"):
                if use_kb_context and cached_att is None:
                    rag_model = selected_model or model_registry.select_model(
                        detected_task,  # type: ignore[arg-type]
                        fallback=True,
                    )
                    rag_meta: dict = {}
                    answer_text = st.write_stream(
                        ask_stream(
                            question=prompt,
                            model=rag_model,
                            meta_out=rag_meta,
                        )
                    ) or rag_meta.get("answer", "")
                    if rag_meta.get("error") and not rag_meta.get("has_evidence"):
                        st.error(rag_meta.get("answer") or rag_meta["error"])
                    elif rag_meta.get("error"):
                        st.error(rag_meta.get("answer") or rag_meta["error"])
                        log_event("workbench", "rag_chat", {"error": rag_meta["error"]}, status="error")
                    else:
                        sources_out = rag_meta.get("sources", [])
                        if sources_out:
                            with st.expander("Source References"):
                                for s in sources_out:
                                    st.write(f"- {s['ref']}")
                        cache_tag = " · cached retrieval" if rag_meta.get("cache_hit") else ""
                        ttft_str = f" · TTFT: **{rag_meta.get('ttft_ms', 0)} ms**" if rag_meta.get("ttft_ms") else ""
                        meta = (
                            f"Model: **{rag_meta.get('model', rag_model)}** · "
                            f"Mode: **RAG Grounded ({rag_meta.get('chunks_used', 0)} chunks{cache_tag})** · "
                            f"Time: **{rag_meta.get('duration_ms', 0)} ms**{ttft_str} · **LOCAL**"
                        )
                        st.caption(meta)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer_text,
                            "meta": meta,
                            "sources": sources_out,
                        })
                        log_event(
                            "workbench",
                            "rag_chat",
                            {
                                "model": rag_meta.get("model", rag_model),
                                "chunks": rag_meta.get("chunks_used", 0),
                                "cache_hit": rag_meta.get("cache_hit", False),
                                "user": user.username,
                            },
                        )
                else:
                    user_turn_content = prompt
                    used_chunks = 0
                    if cached_att is not None and cached_att.chunks:
                        top_k_att = getattr(config.documents, "attachment_top_k", 4)
                        max_att_chars = getattr(config.documents, "max_chat_doc_context", 3_600)
                        relevant_chunks = retrieve_relevant_chunks(
                            cached_att.chunks,
                            prompt,
                            top_k=top_k_att,
                            max_chars=max_att_chars,
                        )
                        used_chunks = len(relevant_chunks)
                        context_block = "\n\n---\n\n".join(relevant_chunks)
                        user_turn_content = (
                            f"Use these {used_chunks} retrieved excerpts from '{cached_att.filename}' "
                            f"(out of {len(cached_att.chunks)} chunks) to answer concisely and accurately. "
                            f"Separate [EVIDENCE] from [INTERPRETATION] and [NEXT STEPS].\n\n"
                            f"{context_block}\n\nQuestion: {prompt}"
                        )

                    chat_messages = prior_history + [{"role": "user", "content": user_turn_content}]
                    stream_meta: dict = {}
                    streamed_text = st.write_stream(
                        stream_with_metadata(
                            prompt,
                            model=selected_model,
                            task_type=detected_task,
                            allow_fallback=(selected_model is None),
                            messages=chat_messages,
                            meta_out=stream_meta,
                        )
                    )
                    final_text = streamed_text or stream_meta.get("text", "")

                    if stream_meta.get("success"):
                        fb = " (fallback)" if stream_meta.get("fallback_used") else ""
                        att_note = f" · Context: **{used_chunks} chunks**" if used_chunks else ""
                        ttft_note = f" · TTFT: **{stream_meta.get('ttft_ms', 0)} ms**" if stream_meta.get('ttft_ms') else ""
                        meta = (
                            f"Model: **{stream_meta['model']}{fb}** · Task: **{stream_meta['task_type']}**"
                            f"{att_note}{ttft_note} · Time: **{stream_meta['duration_ms']} ms** · Execution: **LOCAL**"
                        )
                        st.caption(meta)
                        st.session_state.messages.append({"role": "assistant", "content": final_text, "meta": meta})
                        log_event(
                            "workbench",
                            "model_invocation",
                            {
                                "model": stream_meta["model"],
                                "task": stream_meta["task_type"],
                                "ms": stream_meta["duration_ms"],
                                "ttft_ms": stream_meta.get("ttft_ms", 0),
                                "chunks": used_chunks,
                                "user": user.username,
                            },
                        )
                    else:
                        err_msg = stream_meta.get("error") or "Local inference failed."
                        st.error(err_msg)
                        log_event("workbench", "model_invocation", {"error": err_msg}, status="error")

        if st.session_state.messages:
            if st.button("Clear Conversation"):
                st.session_state.messages = []
                st.rerun()

    with tab_sandbox:
        st.markdown("""
        <div class="sv-info-box" style="margin-bottom:14px;">
            <strong>Isolated Code Sandbox (Step 8):</strong> Generate Python scripts with the local coding model
            (<code>qwen2.5-coder:3b</code>) or write code directly, then run and verify inside an AST-guarded,
            network-disabled temporary sandbox.
        </div>""", unsafe_allow_html=True)

        if "sandbox_code" not in st.session_state:
            st.session_state.sandbox_code = (
                "import math\n\n"
                "# Example: Refinery vessel pressure safety margin calculation\n"
                "design_pressure_bar = 18.0\n"
                "operating_pressure_bar = 12.4\n"
                "margin_pct = ((design_pressure_bar - operating_pressure_bar) / design_pressure_bar) * 100\n"
                "print(f'Safety Margin: {margin_pct:.2f}%')\n"
            )

        gen_col1, gen_col2 = st.columns([3, 1])
        code_task = gen_col1.text_input(
            "Describe a Python calculation or engineering script to generate locally",
            placeholder="e.g., Compute pump head loss and Reynolds number for pipe flow",
            key="sbx_gen_prompt",
        )
        with gen_col2:
            st.markdown("<div style='height:26px;'></div>", unsafe_allow_html=True)
            if st.button("✨ Generate Code", disabled=not online, use_container_width=True, key="sbx_gen_btn"):
                if code_task.strip():
                    gen_prompt = (
                        f"Write clean, self-contained Python 3 code (using only standard library like math, statistics, json, datetime) "
                        f"for this task and print the computed results clearly. Output ONLY Python code, no markdown fences:\n{code_task}"
                    )
                    with st.spinner(f"Generating code via {config.models.coding}..."):
                        c_res = generate_with_metadata(gen_prompt, task_type="coding", allow_fallback=True)
                    if c_res["success"]:
                        raw_code = c_res["text"].strip()
                        if raw_code.startswith("```"):
                            raw_code = "\n".join(raw_code.splitlines()[1:-1] if raw_code.endswith("```") else raw_code.splitlines()[1:])
                        st.session_state.sandbox_code = raw_code
                        st.rerun()
                    else:
                        st.error(c_res["error"])

        edited_code = st.text_area("Python Script", value=st.session_state.sandbox_code, height=230, key="sbx_editor")
        st.session_state.sandbox_code = edited_code

        rc1, rc2, rc3 = st.columns([1.2, 1.2, 1])
        save_name = rc1.text_input("Optional .py export name", value="verified_script.py", key="sbx_save_name")
        sbx_timeout = rc2.slider("Timeout (seconds)", min_value=2, max_value=20, value=10, key="sbx_timeout")
        with rc3:
            st.markdown("<div style='height:26px;'></div>", unsafe_allow_html=True)
            run_clicked = st.button("▶ Run in Isolated Sandbox", type="primary", use_container_width=True, key="sbx_run_btn")

        if run_clicked:
            sbx_res = run_in_sandbox(edited_code, timeout=sbx_timeout, save_filename=save_name.strip() or None)
            if sbx_res.blocked_reason:
                st.error(f"Security Policy Blocked Execution: {sbx_res.blocked_reason}")
            elif sbx_res.success:
                st.success(f"Executed cleanly (exit=0) in {sbx_res.duration_ms} ms")
            else:
                st.warning(f"Exited with code {sbx_res.exit_code} in {sbx_res.duration_ms} ms")

            if sbx_res.stdout:
                st.markdown("**Sandbox Output (`stdout`)**")
                st.code(sbx_res.stdout, language="text")
            if sbx_res.stderr:
                st.markdown("**Sandbox Errors (`stderr`)**")
                st.code(sbx_res.stderr, language="text")
            if sbx_res.saved_path:
                st.download_button(
                    "📥 Download Verified .py Script",
                    data=edited_code.encode("utf-8"),
                    file_name=Path(sbx_res.saved_path).name,
                    mime="text/x-python",
                )


# ══════════════════════════════════════════════════════════════════════════════
# 3. AGENTIC WORKSPACE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Agentic Workspace":
    if not require_permission_ui(user, Permission.RUN_WORKFLOWS, "Agentic Workspace"):
        st.stop()

    page_header("AGENTIC WORKSPACE", "Agentic Workspace")

    from backend.agent import (
        RunStatus,
        cancel_run,
        list_runs,
        load_run,
        registry as agent_registry,
        resume_after_approval,
        start_agent,
    )

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">AUTONOMOUS TASK ORCHESTRATION</div>
        <div class="sv-hero-title">Agentic <span>Execution Engine</span></div>
        <p class="sv-hero-sub">
            PLAN → THINK → ACT → OBSERVE → VALIDATE → COMPLETE workflow using verified local tools
            with human-in-the-loop approval gates for write/delete operations.
        </p>
    </div>
    """, unsafe_allow_html=True)

    if "agent_run_id" not in st.session_state:
        st.session_state.agent_run_id = None
    if "agent_state" not in st.session_state:
        st.session_state.agent_state = None

    tab_run, tab_tools, tab_history = st.tabs([
        "Run Agent", "Available Tools", "Workflow History"
    ])

    with tab_run:
        st.markdown('<div class="sv-section-label">OBJECTIVE INPUT</div>', unsafe_allow_html=True)
        if not online:
            st.warning("Ollama is offline. Start Ollama before running the agent.")

        preset_col, _ = st.columns([2, 1])
        with preset_col:
            demo_preset = st.selectbox(
                "Quick Industrial Objective Presets (Optional)",
                [
                    "Custom objective...",
                    "Analyze the inspection report, identify documented findings, compare them with the maintenance history, and prepare a report with evidence-backed recommendations.",
                    "Search the knowledge base for safety incident root causes and calculate total downtime hours.",
                ],
                key="agent_preset_sel",
            )

        default_task = "" if demo_preset == "Custom objective..." else demo_preset
        task_input = st.text_area(
            "Describe your objective",
            value=default_task,
            height=90,
            placeholder="e.g. Search the knowledge base for refinery inspection findings and generate a report.",
            key="agent_task_input",
        )

        col_start, col_cancel = st.columns([2, 1])
        with col_start:
            start_clicked = st.button(
                "Start Agent Workflow",
                disabled=not online or not task_input.strip(),
                use_container_width=True,
                type="primary",
            )
        with col_cancel:
            cancel_clicked = st.button(
                "Cancel Run",
                disabled=st.session_state.agent_run_id is None,
                use_container_width=True,
            )

        if cancel_clicked and st.session_state.agent_run_id:
            cancel_run(st.session_state.agent_run_id)
            if st.session_state.agent_state:
                st.session_state.agent_state.status = RunStatus.CANCELLED
            st.warning("Run cancelled.")
            log_event("agent", "cancelled_by_user", {"run_id": st.session_state.agent_run_id, "user": user.username})

        if start_clicked and task_input.strip():
            st.session_state.agent_state = None
            st.session_state.agent_run_id = None
            log_event("agent", "task_submitted", {"task": task_input[:200], "user": user.username})
            with st.spinner("Agent executing PLAN → THINK → ACT → OBSERVE → VALIDATE locally…"):
                state = start_agent(task_input.strip())
            st.session_state.agent_state = state
            st.session_state.agent_run_id = state.run_id
            st.rerun()

        state = st.session_state.agent_state
        if state is not None:
            if state.needs_approval and state.pending_approval:
                pending = state.pending_approval
                st.markdown('<div class="sv-section-label" style="color:#9B6400;">HUMAN APPROVAL REQUIRED</div>', unsafe_allow_html=True)
                st.warning(
                    f"The agent requests approval to execute **{pending['tool']}** "
                    f"with inputs: `{pending['inputs']}`"
                )
                ap_col, rj_col = st.columns(2)
                with ap_col:
                    if st.button("✅ Approve Execution", key="approve_btn", use_container_width=True):
                        with st.spinner("Executing approved action and continuing…"):
                            state = resume_after_approval(state.run_id, approved=True)
                        st.session_state.agent_state = state
                        log_event("agent", "user_approved", {"run_id": state.run_id, "tool": pending["tool"], "user": user.username})
                        st.rerun()
                with rj_col:
                    if st.button("❌ Reject Execution", key="reject_btn", use_container_width=True):
                        with st.spinner("Skipping rejected action…"):
                            state = resume_after_approval(state.run_id, approved=False)
                        st.session_state.agent_state = state
                        log_event("agent", "user_rejected", {"run_id": state.run_id, "tool": pending["tool"], "user": user.username})
                        st.rerun()

            status_colors = {
                RunStatus.RUNNING: ("#9E680B", "#FDF3DC"),
                RunStatus.COMPLETED: ("#1F7A4D", "#E9F7EF"),
                RunStatus.FAILED: ("#B91C1C", "#FDEDEC"),
                RunStatus.CANCELLED: ("#7D705C", "#FBF7EE"),
                RunStatus.AWAITING_APPROVAL: ("#1565C0", "#E8F4FB"),
            }
            sc, sbg = status_colors.get(state.status, ("#7D705C", "#FBF7EE"))
            dur = f" &nbsp;|&nbsp; Duration: {state.duration_seconds}s" if state.duration_seconds is not None else ""
            st.markdown(
                f'<div style="margin:10px 0;padding:8px 16px;background:{sbg};'
                f'border:1px solid {sc};border-radius:8px;font-size:12px;font-weight:700;color:{sc};">'
                f'Execution ID: {state.run_id[:8]}… &nbsp;|&nbsp; Status: {state.status.upper()}{dur}'
                f'</div>',
                unsafe_allow_html=True,
            )

            if state.plan:
                st.markdown('<div class="sv-section-label">EXECUTION PLAN</div>', unsafe_allow_html=True)
                plan_html = '<div class="sv-panel"><div class="sv-pipeline">'
                done_steps = {s.tool_name for s in state.steps if s.status == "success"}
                for item in state.plan:
                    num = item.get("step", "?")
                    goal = item.get("goal", "")
                    tool = item.get("tool", "")
                    done = tool in done_steps
                    cls = "sv-step-done" if done else ""
                    plan_html += (
                        f'<div class="sv-step">'
                        f'<div class="sv-step-num {cls}">{num}</div>'
                        f'<div class="sv-step-content">'
                        f'<div class="sv-step-title">{goal}</div>'
                        f'<div class="sv-step-desc">Tool: {tool}</div>'
                        f'</div></div>'
                    )
                plan_html += "</div></div>"
                st.markdown(plan_html, unsafe_allow_html=True)

            if state.steps:
                st.markdown('<div class="sv-section-label">EXECUTION TIMELINE</div>', unsafe_allow_html=True)
                for s in state.steps:
                    icon = "✓" if s.status == "success" else ("✗" if s.status == "failed" else "⊘")
                    color = "#1F7A4D" if s.status == "success" else ("#B91C1C" if s.status == "failed" else "#7D705C")
                    step_dur = f" · {s.duration_seconds}s" if s.duration_seconds is not None else ""
                    with st.expander(f"{icon} Step {s.step_number}: {s.tool_name} — {s.observation[:80]}", expanded=False):
                        st.markdown(
                            f'<span style="font-size:11px;color:{color};font-weight:700;">{s.status.upper()}{step_dur}</span>'
                            f'<span style="font-size:11px;color:#7D705C;"> &nbsp;Started: {s.started_at} &nbsp;Finished: {s.finished_at}</span>',
                            unsafe_allow_html=True,
                        )
                        st.markdown("**Observation:** " + s.observation)
                        if s.tool_input:
                            st.json(s.tool_input)
                        if s.tool_output and s.tool_output.get("error"):
                            st.error(s.tool_output["error"])

                    if s.tool_name == "generate_report" and s.status == "success":
                        try:
                            from frontend.report_viewer import display_report_card_in_timeline, get_report_approval_status
                            result = s.tool_output.get("result", {})
                            filename = result.get("filename", "")
                            format_ = result.get("format", "docx")
                            approval_status = get_report_approval_status(filename)
                            display_report_card_in_timeline(filename, format_, approval_status)
                        except Exception as exc:
                            st.warning(f"Could not display report card: {exc}")

            if state.final_response:
                st.markdown('<div class="sv-section-label">FINAL RESULT</div>', unsafe_allow_html=True)
                st.markdown(state.final_response)
                if state.validation:
                    st.caption(f"Validation: {state.validation}")

            if state.sources:
                st.markdown('<div class="sv-section-label">COLLECTED EVIDENCE & SOURCES</div>', unsafe_allow_html=True)
                for i, src in enumerate(state.sources, 1):
                    ref = src.get("ref", "")
                    st.markdown(
                        f'<div style="padding:5px 0;border-bottom:1px solid #EDE2CB;font-size:12px;color:#2D2419;">'
                        f'<span style="color:#9E680B;font-weight:700;">[{i}]</span> {ref}</div>',
                        unsafe_allow_html=True,
                    )

            if state.error:
                st.error(f"Agent error: {state.error}")

    with tab_tools:
        st.markdown('<div class="sv-section-label">REGISTERED TOOLS</div>', unsafe_allow_html=True)
        for tool in agent_registry.list_tools():
            perm_color = {"read": "#1F7A4D", "compute": "#9E680B", "write": "#B87D14", "delete": "#B91C1C"}.get(tool["permission"], "#7D705C")
            with st.expander(f"**{tool['name']}** — {tool['description'][:80]}"):
                st.markdown(
                    f'<span class="sv-badge" style="background:#FBF0D4;color:{perm_color};border:1px solid {perm_color}55;">{tool["permission"].upper()}</span>',
                    unsafe_allow_html=True,
                )
                for p in tool["params"]:
                    req = "required" if p["required"] else "optional"
                    st.markdown(f'- `{p["name"]}` ({p["type"]}, {req}) — {p["description"]}')

    with tab_history:
        st.markdown('<div class="sv-section-label">WORKFLOW HISTORY</div>', unsafe_allow_html=True)
        runs = list_runs(limit=30)
        if not runs:
            st.info("No agent runs recorded yet.")
        else:
            for r in runs:
                hc1, hc2 = st.columns([4, 1])
                with hc1:
                    sc2 = {"completed": "#1F7A4D", "failed": "#B91C1C", "cancelled": "#7D705C"}.get(r["status"], "#9E680B")
                    st.markdown(
                        f'<div style="padding:8px 0;border-bottom:1px solid #EDE2CB;font-size:12px;">'
                        f'<span style="color:#9E680B;font-family:monospace;font-weight:700;">{r["run_id"][:8]}…</span> &nbsp;'
                        f'<span style="color:#1F1A14;">{r["user_request"][:70]}</span> &nbsp;'
                        f'<span style="color:{sc2};font-weight:700;">{r["status"].upper()}</span> &nbsp;'
                        f'<span style="color:#7D705C;">{r["created_at"]}</span></div>',
                        unsafe_allow_html=True,
                    )
                with hc2:
                    if st.button("Inspect", key=f"hist_load_{r['run_id']}"):
                        loaded = load_run(r["run_id"])
                        if loaded:
                            st.session_state.agent_state = loaded
                            st.session_state.agent_run_id = loaded.run_id
                            st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# 4. KNOWLEDGE BASE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Knowledge Base":
    page_header("KNOWLEDGE BASE", "Knowledge Base")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">LOCAL KNOWLEDGE RETRIEVAL</div>
        <div class="sv-hero-title">RAG <span>Pipeline</span></div>
        <p class="sv-hero-sub">Index documents locally, search semantically, and ask grounded questions with source citations.</p>
    </div>
    """, unsafe_allow_html=True)

    embed_status = check_embed_model()
    stats = collection_stats()

    if not embed_status["available"]:
        st.markdown(f'<div class="sv-warn-box">Embedding model unavailable: {embed_status["message"]}</div>', unsafe_allow_html=True)
    else:
        st.markdown(
            f'<div class="sv-info-box" style="border-color:#4CAF7D;color:#2E7D52;">'
            f'<span class="sv-badge sv-badge-green">LIVE</span> '
            f'Embedding model <strong>{embed_status["model"]}</strong> ready '
            f'(dim={embed_status["dim"]}) &nbsp;|&nbsp; '
            f'<strong>{stats["count"]}</strong> chunks indexed in ChromaDB</div>',
            unsafe_allow_html=True,
        )

    kb_docs = list_documents(limit=200)
    indexed_docs = [d for d in kb_docs if d.is_indexed]
    eligible_docs = eligible_documents(limit=200)

    sc1, sc2, sc3, sc4 = st.columns(4)
    sc1.metric("Documents in Store", len(kb_docs))
    sc2.metric("Indexed Documents", len(indexed_docs))
    sc3.metric("Total Chunks", stats["count"])
    sc4.metric("Eligible to Index", len(eligible_docs))

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)
    tab_index, tab_search, tab_ask = st.tabs(["Index Documents", "Search", "Ask a Question"])

    with tab_index:
        if not embed_status["available"]:
            st.warning("Embedding model is not available. Cannot index documents.")
        elif eligible_docs:
            if st.button(f"Index All Eligible Documents ({len(eligible_docs)})", use_container_width=True):
                progress = st.progress(0, text="Starting indexing...")
                for i, doc in enumerate(eligible_docs):
                    progress.progress(i / len(eligible_docs), text=f"Indexing {doc.filename}...")
                    res = reindex_document(doc.id, force=False)
                    if res["success"] and not res["skipped"]:
                        st.success(f"{doc.filename}: {res['chunks_added']} chunks indexed")
                    elif res["skipped"]:
                        st.info(f"{doc.filename}: {res['reason']}")
                    else:
                        st.error(f"{doc.filename}: {res['error']}")
                progress.progress(1.0, text="Done.")
                st.rerun()
        else:
            st.info("All extracted documents are already indexed.")

        if kb_docs:
            eligible_ids = {d.id for d in eligible_docs}
            for doc in kb_docs:
                col_info, col_idx, col_del = st.columns([4, 2, 1])
                with col_info:
                    changed = doc.id in eligible_ids and doc.is_indexed
                    idx_badge = (
                        '<span class="sv-badge sv-badge-amber">FILE CHANGED — RE-INDEX</span>'
                        if changed else
                        (f'<span class="sv-badge sv-badge-green">INDEXED {doc.chunk_count} chunks</span>'
                         if doc.is_indexed else
                         ('<span class="sv-badge sv-badge-amber">NOT INDEXED</span>'
                          if doc.extraction_ok else '<span class="sv-badge sv-badge-red">EXTRACTION FAILED</span>'))
                    )
                    st.markdown(f"""
                    <div style="padding:8px 0;border-bottom:1px solid #EDE2CB;">
                        <span style="color:#9E680B;font-weight:700;">{doc.filename}</span>
                        &nbsp;{idx_badge}&nbsp;
                        <span style="color:#7D705C;font-size:11px;">{doc.size_kb} KB · {doc.extension.upper()} · {doc.word_count:,} words</span>
                    </div>""", unsafe_allow_html=True)
                with col_idx:
                    if embed_status["available"] and doc.extraction_ok:
                        btn_label = "Re-index" if doc.is_indexed else "Index"
                        if st.button(btn_label, key=f"idx_{doc.id}"):
                            with st.spinner(f"Indexing {doc.filename}..."):
                                res = reindex_document(doc.id, force=True)
                            if res["success"]:
                                st.rerun()
                            else:
                                st.error(res["error"])
                with col_del:
                    if doc.is_indexed and check_frontend_permission(user, Permission.UPLOAD_DOCUMENTS):
                        if st.button("Remove", key=f"ridx_{doc.id}"):
                            res = delete_from_index(doc.id, doc.filename)
                            if res["success"]:
                                clear_index_status(doc.id)
                                st.rerun()

    with tab_search:
        if not embed_status["available"]:
            st.warning("Embedding model unavailable — cannot search.")
        elif stats["count"] == 0:
            st.info("No documents indexed yet.")
        else:
            search_col, cfg_col = st.columns([3, 1])
            search_query = search_col.text_input("Search query", placeholder="e.g. inspection findings, corrosion, valve pressure", key="kb_search_query")
            search_topk = cfg_col.number_input("Top K results", min_value=1, max_value=20, value=config.rag.top_k, key="kb_topk")
            doc_filter_options = ["All indexed documents"] + [f"{d.filename} (id={d.id})" for d in indexed_docs]
            doc_filter_sel = st.selectbox("Filter by document", doc_filter_options, key="kb_doc_filter")
            doc_id_filter = int(doc_filter_sel.split("id=")[1].rstrip(")")) if doc_filter_sel != "All indexed documents" else None

            if st.button("Search", key="kb_search_btn", use_container_width=True) and search_query.strip():
                from backend.rag.embedder import embed_query
                from backend.rag.vector_store import search_chunks
                with st.spinner("Searching local vector index..."):
                    q_emb = embed_query(search_query)
                    results = search_chunks(q_emb, top_k=search_topk, doc_id_filter=doc_id_filter)
                if not results:
                    st.info("No relevant passages found.")
                else:
                    for i, r in enumerate(results, 1):
                        ref = r.filename + (f" [Sheet: {r.sheet_name}]" if r.sheet_name else (f" [Page {r.page_number}]" if r.page_number > 0 else ""))
                        with st.expander(f"[{i}] {ref} — distance: {r.distance:.4f}", expanded=(i == 1)):
                            st.text(r.text)

    with tab_ask:
        if not embed_status["available"] or not online or stats["count"] == 0:
            st.info("Ensure Ollama, embedding model, and at least one indexed document are available.")
        else:
            rag_col, rag_cfg = st.columns([3, 1])
            rag_question = rag_col.text_area("Your question", height=80, placeholder="e.g. What inspection findings are documented in this report?", key="kb_rag_question")
            rag_topk = rag_cfg.number_input("Chunks", min_value=1, max_value=20, value=config.rag.top_k, key="kb_rag_topk")
            rag_model = rag_cfg.selectbox("Model", [config.models.reasoning, config.models.general], key="kb_rag_model")
            rag_filter_options = ["All indexed documents"] + [f"{d.filename} (id={d.id})" for d in indexed_docs]
            rag_filter_sel = st.selectbox("Scope to document", rag_filter_options, key="kb_rag_filter")
            rag_doc_filter = int(rag_filter_sel.split("id=")[1].rstrip(")")) if rag_filter_sel != "All indexed documents" else None

            if st.button("Ask Knowledge Base", key="kb_ask_btn", use_container_width=True) and rag_question.strip():
                with st.spinner(f"Retrieving evidence and answering with {rag_model}..."):
                    rag_result: RAGResult = ask(question=rag_question, top_k=rag_topk, doc_id_filter=rag_doc_filter, model=rag_model)
                if rag_result.error and not rag_result.has_evidence:
                    st.error(rag_result.answer)
                else:
                    if rag_result.has_evidence:
                        st.markdown(
                            f'<span class="sv-badge sv-badge-green">LIVE</span> '
                            f'<span style="font-size:11px;color:#7D705C;">Model: {rag_result.model} · {rag_result.chunks_used} chunks · LOCAL</span>',
                            unsafe_allow_html=True,
                        )
                    st.markdown(rag_result.answer)
                    if rag_result.sources:
                        st.markdown('<div class="sv-section-label" style="margin-top:12px;">SOURCE REFERENCES</div>', unsafe_allow_html=True)
                        for i, src in enumerate(rag_result.sources, 1):
                            dist_pct = max(0, round((1 - src["distance"]) * 100, 1))
                            st.write(f"**[{i}]** {src['ref']} · chunk {src['chunk_index']} · similarity {dist_pct}%")


# ══════════════════════════════════════════════════════════════════════════════
# 5. DOCUMENT INTELLIGENCE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Document Intelligence":
    page_header("DOCUMENT INTELLIGENCE", "Document Intelligence")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">INDUSTRIAL DOCUMENT PROCESSING</div>
        <div class="sv-hero-title">Local Document <span>Analysis</span></div>
        <p class="sv-hero-sub">Upload industrial documents for on-device extraction, OCR, and evidence-grounded AI analysis.</p>
    </div>
    """, unsafe_allow_html=True)

    ocr_status = check_ocr_status()
    vision_status = check_vision_status()

    if not ocr_status.available:
        st.markdown(f'<div class="sv-warn-box">Tesseract OCR not installed — scanned PDFs cannot be OCR-extracted.</div>', unsafe_allow_html=True)

    col_up, col_info = st.columns([1.6, 1])
    with col_up:
        if not require_permission_ui(user, Permission.UPLOAD_DOCUMENTS, "Document Upload"):
            st.stop()
        uploaded_files = st.file_uploader(
            "Drop documents here or click to browse",
            type=["pdf", "txt", "docx", "csv", "xlsx", "png", "jpg", "jpeg"],
            accept_multiple_files=True,
            help="Supported: PDF, DOCX, TXT, CSV, XLSX, PNG, JPG · Max 50 MB each",
        )

    with col_info:
        ocr_dot = "sv-cap-dot-on" if ocr_status.available else "sv-cap-dot-off"
        vis_dot = "sv-cap-dot-on" if vision_status.available else "sv-cap-dot-off"
        doc_cnt = document_count()
        st.markdown(f"""
        <div class="sv-panel">
            <div class="sv-panel-title">Supported Formats</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>PDF (text + scanned OCR)</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>DOCX (Word documents)</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>TXT (plain text)</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>CSV & XLSX (spreadsheets)</div>
            <div class="sv-cap-item"><div class="{ocr_dot}"></div>OCR ({'READY' if ocr_status.available else 'UNAVAILABLE'})</div>
            <div class="sv-cap-item"><div class="{vis_dot}"></div>Vision ({'READY' if vision_status.available else 'UNAVAILABLE'})</div>
        </div>
        <div class="sv-panel" style="margin-top:8px;">
            <div class="sv-panel-title">Document Store</div>
            <div style="font-size:13px;color:#9E680B;font-weight:700;">{doc_cnt} document{'s' if doc_cnt != 1 else ''} stored</div>
        </div>""", unsafe_allow_html=True)

    if uploaded_files:
        for uploaded_file in uploaded_files:
            file_bytes = uploaded_file.read()
            outcome = process_upload(file_bytes, uploaded_file.name)
            if not outcome["success"] and outcome.get("error"):
                st.error(f"{uploaded_file.name}: {outcome['error']}")
                continue
            if outcome.get("duplicate"):
                st.info(f"{uploaded_file.name} already in store (doc id={outcome['doc_id']}).")
                continue

            result = outcome.get("result")
            if result is None:
                continue

            log_event("document_intelligence", "upload_extract", {"file": uploaded_file.name, "words": result.word_count, "doc_id": outcome["doc_id"], "user": user.username})
            if result.error:
                st.error(f"Extraction error: {result.error}")
            else:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Pages", result.page_count)
                m2.metric("Words", f"{result.word_count:,}")
                m3.metric("Doc ID", outcome["doc_id"])
                m4.metric("OCR Used", "Yes" if result.ocr_used else "No")
                with st.expander(f"Preview: {uploaded_file.name}", expanded=False):
                    st.text_area("", result.text[:config.documents.max_preview_chars], height=240, label_visibility="collapsed")

                if online:
                    analysis_type = st.selectbox(
                        f"AI Analysis for {uploaded_file.name}",
                        ["Executive Summary", "Key Findings", "Risk Identification", "Recommended Actions", "Custom Question"],
                        key=f"doc_at_{uploaded_file.name}",
                    )
                    custom_q = st.text_input("Your question", key=f"doc_cq_{uploaded_file.name}") if analysis_type == "Custom Question" else ""
                    if st.button(f"Run Analysis — {uploaded_file.name}", key=f"doc_run_{uploaded_file.name}"):
                        doc_ctx = result.text[:config.documents.max_doc_context]
                        prompts = {
                            "Executive Summary": f"Provide a concise executive summary distinguishing [RETRIEVED EVIDENCE] and [AI INTERPRETATION]:\n\n{doc_ctx}",
                            "Key Findings": f"List documented findings with exact citations/page refs:\n\n{doc_ctx}",
                            "Risk Identification": f"Identify hazards/risks strictly supported by this document. Include engineering disclaimer:\n\n{doc_ctx}",
                            "Recommended Actions": f"List evidence-backed recommendations based only on this text:\n\n{doc_ctx}",
                            "Custom Question": f"Answer strictly from this document. Question: {custom_q}\n\n{doc_ctx}",
                        }
                        with st.spinner(f"Analysing with {MODELS['reasoning']}..."):
                            resp = requests.post(
                                _OLLAMA_CHAT_URL,
                                json={"model": MODELS["reasoning"], "messages": [{"role": "user", "content": prompts[analysis_type]}], "stream": False},
                                timeout=config.ollama.request_timeout,
                            )
                            resp.raise_for_status()
                            st.markdown(resp.json()["message"]["content"])
                            st.caption("Note: AI output does not replace certified engineers or safety professionals.")

    st.markdown('<div class="sv-section-label" style="margin-top:24px;">DOCUMENT STORE</div>', unsafe_allow_html=True)
    docs = list_documents(limit=50)
    if docs:
        for doc in docs:
            col_d, col_del = st.columns([5, 1])
            with col_d:
                ok_badge = '<span class="sv-badge sv-badge-green">EXTRACTED</span>' if doc.extraction_ok else '<span class="sv-badge sv-badge-amber">PENDING</span>'
                st.markdown(
                    f'<div style="padding:8px 0;border-bottom:1px solid #EDE2CB;">'
                    f'<span style="color:#9E680B;font-weight:700;">{doc.filename}</span> &nbsp;{ok_badge}&nbsp; '
                    f'<span style="color:#7D705C;font-size:11px;">id={doc.id} · {doc.size_kb} KB · {doc.extension.upper()} · {doc.word_count:,} words · {doc.page_count} pages</span></div>',
                    unsafe_allow_html=True,
                )
            with col_del:
                if st.button("Delete", key=f"del_{doc.id}"):
                    ok, msg, _ = delete_document_everywhere(doc.id, user_role=user.role)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
    else:
        st.info("No documents in store yet.")


# ══════════════════════════════════════════════════════════════════════════════
# 6. IMAGE INTELLIGENCE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Image Intelligence":
    page_header("IMAGE INTELLIGENCE", "Image Intelligence")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">LOCAL MULTIMODAL VISION</div>
        <div class="sv-hero-title">Image <span>Intelligence</span></div>
        <p class="sv-hero-sub">
            Inspect industrial equipment photographs, gauge readings, and engineering diagrams on-device
            using the configured local vision model and Tesseract OCR.
        </p>
    </div>
    """, unsafe_allow_html=True)

    vision_status = check_vision_status()
    ocr_status = check_ocr_status()

    if vision_status.available:
        st.markdown(
            f'<div class="sv-info-box" style="border-color:#4CAF7D;color:#2E7D52;">'
            f'Vision model <strong>{vision_status.model}</strong> is installed and ready for local inference.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f'<div class="sv-warn-box">Vision model unavailable: {vision_status.message}</div>', unsafe_allow_html=True)

    col_up, col_probe = st.columns([2, 1])
    with col_probe:
        if st.button("Verify Vision Model Live", use_container_width=True):
            with st.spinner("Running live vision self-test..."):
                vcheck = verify_vision_live()
            if vcheck["live"]:
                st.success(f"Vision LIVE ({vcheck['model']}): {vcheck['text']}")
            else:
                st.error(f"Vision check failed: {vcheck['text']}")

    with col_up:
        img_upload = st.file_uploader(
            "Upload PNG / JPG / JPEG image",
            type=["png", "jpg", "jpeg"],
            key="img_intel_uploader",
        )

    img_bytes: bytes | None = None
    img_name = ""
    if img_upload is not None:
        img_bytes = img_upload.read()
        img_name = img_upload.name
        process_upload(img_bytes, img_name)
    else:
        img_docs = [d for d in list_documents(limit=100) if d.extension.lower() in {".png", ".jpg", ".jpeg"} and Path(d.upload_path).exists()]
        if img_docs:
            sel = st.selectbox("Or select an existing image from Document Store", [f"{d.filename} (id={d.id})" for d in img_docs], key="img_existing_sel")
            chosen = get_document_by_id(int(sel.split("id=")[1].rstrip(")")))
            if chosen:
                img_bytes = Path(chosen.upload_path).read_bytes()
                img_name = chosen.filename

    if img_bytes:
        c_img, c_ctrl = st.columns([1, 1.3])
        with c_img:
            st.image(img_bytes, caption=img_name, width=420)
        with c_ctrl:
            preset_options = [
                "Describe this image in detail.",
                "Identify all visible objects in this image.",
                "Inspect for visible corrosion, leaks, or equipment anomalies.",
                "Extract any visible text, tags, or gauge markings.",
                "Explain the technical diagram shown in this image.",
                "Custom question...",
            ]
            preset = st.selectbox("Vision Prompt", preset_options, key="img_preset_sel")
            vision_prompt = st.text_input("Custom question", key="img_custom_q") if preset == "Custom question..." else preset

            if st.button(f"Analyse Image — {img_name}", type="primary", disabled=not vision_status.available, use_container_width=True):
                if not vision_prompt.strip():
                    st.warning("Enter a prompt first.")
                else:
                    t0 = time.perf_counter()
                    with st.spinner(f"Running {vision_status.model} locally..."):
                        vision_result = analyze_image(img_bytes, prompt=vision_prompt)
                    elapsed_s = round(time.perf_counter() - t0, 2)
                    if vision_result["verified"]:
                        st.markdown(
                            f'<span class="sv-badge sv-badge-green">LIVE</span> '
                            f'<span style="font-size:11px;color:#7D705C;">Model: {vision_result["model"]} · {elapsed_s}s · LOCAL INFERENCE</span>',
                            unsafe_allow_html=True,
                        )
                        st.markdown(vision_result["text"])
                        st.caption("Limitation: Local vision model output is assistive only and must be verified by a qualified inspector; it cannot read sub-pixel CAD tolerances or hidden internal defects.")
                        log_event("image_intelligence", "vision_analysis", {"file": img_name, "model": vision_result["model"], "s": elapsed_s})
                    else:
                        st.error(f"Vision analysis failed: {vision_result['text']}")

            if ocr_status.available:
                with st.expander("OCR Text Extraction (Tesseract)"):
                    from backend.ocr_manager import ocr_image_bytes
                    ocr_txt = ocr_image_bytes(img_bytes)
                    st.text(ocr_txt if ocr_txt else "No text detected by OCR.")


# ══════════════════════════════════════════════════════════════════════════════
# 7. SPREADSHEET INTELLIGENCE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Spreadsheet Intelligence":
    page_header("SPREADSHEET INTELLIGENCE", "Spreadsheet Intelligence")
    render_spreadsheet_intelligence(user, online)


# ══════════════════════════════════════════════════════════════════════════════
# 8. REPORTS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Reports":
    can_generate = check_frontend_permission(user, Permission.GENERATE_REPORTS)
    can_review = check_frontend_permission(user, Permission.REVIEW_REPORTS)
    if not (can_generate or can_review):
        require_permission_ui(user, Permission.GENERATE_REPORTS, "Reports")
        st.stop()

    page_header("REPORTS", "Reports & Document Builder")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">ENTERPRISE REPORTING · STEP 9 DELIVERABLES</div>
        <div class="sv-hero-title">Industrial <span>Report & Deck Center</span></div>
        <p class="sv-hero-sub">
            Generate DOCX, PDF, PPTX presentations, and XLSX spreadsheets with cover metadata, findings,
            evidence references, and limitations. Only Reviewer/Admin-approved deliverables can be downloaded.
        </p>
    </div>
    """, unsafe_allow_html=True)

    if "report_manager" not in st.session_state:
        st.session_state.report_manager = ReportManager()
    if "approval_manager" not in st.session_state:
        st.session_state.approval_manager = ApprovalManager()

    rm: ReportManager = st.session_state.report_manager
    am: ApprovalManager = st.session_state.approval_manager

    if can_generate:
        with st.expander("➕ Build New Report / Presentation", expanded=False):
            from backend.report.schemas import ReportContent, ReportMetadata, ReportRequest, ReportSection
            c1, c2 = st.columns(2)
            fmt = c1.selectbox("Format", ["pdf", "docx", "pptx", "xlsx"], key="rep_fmt")
            tpl = c2.selectbox("Template", ["standard", "technical", "executive"], key="rep_tpl")
            title = st.text_input("Report Title", key="rep_title")
            exec_sum = st.text_area("Executive Summary", height=90, key="rep_exec")
            findings_raw = st.text_area("Findings (one per line)", height=90, key="rep_find")
            recs_raw = st.text_area("Recommendations (one per line)", height=90, key="rep_recs")
            sec_title = st.text_input("Additional Section Title (optional)", key="rep_sec_t")
            sec_body = st.text_area("Additional Section Content (optional)", height=80, key="rep_sec_b")

            if st.button("Generate Report", type="primary", use_container_width=True):
                if not title.strip():
                    st.error("Report title is required.")
                else:
                    sections = [ReportSection(title=sec_title.strip(), content=sec_body.strip())] if (sec_title.strip() and sec_body.strip()) else []
                    content = ReportContent(
                        metadata=ReportMetadata(title=title.strip(), generated_by=user.username),
                        executive_summary=exec_sum.strip() or "Prepared via SOVEREIGN Industrial AI Workbench.",
                        sections=sections,
                        findings=[f.strip() for f in findings_raw.splitlines() if f.strip()] or None,
                        recommendations=[r.strip() for r in recs_raw.splitlines() if r.strip()] or None,
                    )
                    req = ReportRequest(format=fmt, template=tpl, content=content)
                    ok, msg, fpath = rm.generate(req, user_id=user.username)
                    if ok and fpath:
                        fname = Path(fpath).name
                        am.register_report(fname, generated_by=user.username)
                        st.success(f"{msg}: {fname} (Registered as PENDING approval)")
                        st.rerun()
                    else:
                        st.error(msg)

    st.markdown('<div class="sv-section-label">GENERATED REPORTS</div>', unsafe_allow_html=True)
    status_filter = st.selectbox("Filter by Approval Status", ["All", "pending", "approved", "rejected"], key="rep_filter")
    reports = am.get_all_reports(limit=50)
    if status_filter != "All":
        reports = [r for r in reports if r["status"] == status_filter]

    if not reports:
        st.info("No reports match the current filter.")
    else:
        for rep in reports:
            fname = rep["filename"]
            status = rep["status"]
            with st.expander(f"📄 {fname} · {status.upper()}", expanded=False):
                st.write(f"**Generated By:** {rep['generated_by']} · **Created:** {rep['created_at'][:19]} · **Reviewed By:** {rep.get('reviewed_by') or '—'}")
                fpath = rm.get_report_path(fname)
                if fpath:
                    st.caption(f"Size: {get_file_size_readable(fpath)}")
                    if st.checkbox("Show Preview", key=f"rep_prev_{fname}"):
                        display_preview(fpath, fname.split(".")[-1].lower())

                # Backend-enforced download gate
                ok_dl, dl_msg, dl_bytes = rm.download_report(fname, user_id=user.username)
                if ok_dl and dl_bytes is not None:
                    st.download_button("📥 Download Approved Report", data=dl_bytes, file_name=fname, key=f"rep_dl_{fname}", use_container_width=True)
                else:
                    st.button(f"📥 Download Locked ({dl_msg})", disabled=True, key=f"rep_dl_lock_{fname}", use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# 9. APPROVALS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Approvals":
    page_header("APPROVALS", "Report Approvals")
    render_approvals_page(user)


# ══════════════════════════════════════════════════════════════════════════════
# 10. AUDIT LOGS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Audit Logs":
    if not require_permission_ui(user, Permission.VIEW_AUDIT_LOG, "Audit Log Access"):
        st.stop()

    page_header("AUDIT LOGS", "Audit & Security Monitor")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">SECURITY OPERATIONS CENTER</div>
        <div class="sv-hero-title">Audit <span>& Security Monitor</span></div>
        <p class="sv-hero-sub">Complete local visibility into operational, authentication, and authorization events.</p>
    </div>
    """, unsafe_allow_html=True)

    specs = get_application_db_specs()
    enc_map = get_encryption_status([s["path"] for s in specs])
    enc_count = sum(1 for v in enc_map.values() if v.get("encrypted"))
    local_ok = is_local_endpoint(config.ollama.base_url)
    net_snap = get_network_monitor_snapshot()

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Inference Endpoint", "LOCALHOST" if local_ok else "NON-LOCAL")
    s2.metric("External Calls", net_snap["external_calls"])
    s3.metric("Data Uploaded", f"{net_snap['data_uploaded_mb']:.2f} MB")
    s4.metric("Encrypted DBs", f"{enc_count}/{len(specs)}")
    s5.metric("Internet Probe", health.internet.upper())

    st.markdown(f"""
    <div class="sv-bento" style="padding:16px 20px;margin-top:8px;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <div>
                <div class="sv-panel-title" style="font-size:15px;">Real-Time Air-Gap Network Monitor</div>
                <div style="font-size:12px;color:#6E614E;">
                    Local Ollama Calls: <strong>{net_snap['local_ollama_calls']}</strong> ·
                    Cloud API Calls: <strong>{net_snap['cloud_api_calls']}</strong> ·
                    Blocked Attempts: <strong>{net_snap['blocked_attempts']}</strong> ·
                    Active Loopback Sockets: <strong>{len(net_snap['local_sockets'])}</strong>
                </div>
            </div>
            <span class="sv-badge {'sv-badge-green' if net_snap['zero_leakage_confirmed'] else 'sv-badge-red'}">
                {'✓ ZERO DATA LEAKAGE CONFIRMED' if net_snap['zero_leakage_confirmed'] else '! EXTERNAL SOCKET DETECTED'}
            </span>
        </div>
    </div>""", unsafe_allow_html=True)

    tab_op, tab_auth = st.tabs(["Operational Audit Log", "Authentication Audit Log"])
    with tab_op:
        col_f1, col_f2, col_f3 = st.columns(3)
        events_all = get_recent_events(limit=500)
        cats = ["All"] + sorted({e["category"] for e in events_all})
        filter_cat = col_f1.selectbox("Category", cats, key="aud_cat")
        filter_status = col_f2.selectbox("Status", ["All", "ok", "error", "warn"], key="aud_st")
        limit = col_f3.selectbox("Limit", [50, 100, 200, 500], index=1, key="aud_lim")

        events = events_all[:limit]
        if filter_cat != "All":
            events = [e for e in events if e["category"] == filter_cat]
        if filter_status != "All":
            events = [e for e in events if e["status"] == filter_status]

        if events:
            import pandas as pd
            st.dataframe(pd.DataFrame(events)[["timestamp", "category", "action", "status", "detail"]], use_container_width=True, height=380)
            export_path = config.paths.outputs / "audit_export.csv"
            if st.button("Export Audit Log to CSV"):
                export_csv(export_path)
                st.success(f"Exported to {export_path}")
        else:
            st.info("No audit records match the current filters.")

    with tab_auth:
        auth_ev = get_auth_audit_log(limit=200)
        if auth_ev:
            import pandas as pd
            st.dataframe(pd.DataFrame(auth_ev), use_container_width=True, height=380)
        else:
            st.info("No authentication audit records yet.")


# ══════════════════════════════════════════════════════════════════════════════
# 11. MODEL CENTER
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Model Center":
    page_header("MODEL CENTER", "Model Center")
    render_model_center(online)


# ══════════════════════════════════════════════════════════════════════════════
# 12. SYSTEM SETTINGS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "System Settings":
    page_header("SYSTEM SETTINGS", "System Settings")
    render_system_settings(user, online, PROJECT_ROOT)


st.markdown("---")
st.markdown("""
<div style="text-align:center;color:#94A3B8;font-size:11px;letter-spacing:1px;padding:10px 0;">
    SOVEREIGN AI &nbsp;·&nbsp; SECURE ON-PREMISE WORKBENCH &nbsp;·&nbsp; LOCAL OLLAMA EXECUTION &nbsp;·&nbsp; ZERO EXTERNAL CALLS
</div>
""", unsafe_allow_html=True)
