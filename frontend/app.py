import streamlit as st
import requests
import sys
from pathlib import Path
from datetime import datetime

# ── Bootstrap ─────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="SOVEREIGN | Industrial AI Workbench",
    page_icon="⚙",
    layout="wide",
    initial_sidebar_state="expanded",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from frontend.styles import inject_css
from frontend.health import get_health, status_color, status_badge_class
from backend.configuration import config
from backend.model_router import MODELS, EMBED_MODEL, detect_task_type, check_model_availability
from backend.audit_logger import log_event, get_recent_events, export_csv
from backend.document_processor import extract, validate_upload
from backend.upload_manager import process_upload, delete_upload
from backend.document_store import (
    list_documents, document_count, get_document_by_id,
    update_index_status, clear_index_status,
)
from backend.ocr_manager import check_ocr_status
from backend.vision_manager import check_vision_status, analyze_image, verify_vision_live
from backend.rag import (
    check_embed_model, index_document, delete_from_index,
    collection_stats, ask, RAGResult,
)
from backend.rag.sync import (
    eligible_documents, reindex_document, delete_document_everywhere,
)

inject_css()

OLLAMA_URL = config.ollama.base_url

# ── Session state defaults ────────────────────────────────────────────────────
if "health" not in st.session_state:
    st.session_state.health = get_health()
if "messages" not in st.session_state:
    st.session_state.messages = []
if "sandbox_code" not in st.session_state:
    st.session_state.sandbox_code = ""

health = st.session_state.health
online = health.ollama == "online"
model_names = [m["name"] for m in health.models]

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
    <div style="padding: 8px 0 4px 0;">
        <div class="sv-brand">⚙ <span class="sv-brand-gold">SOVEREIGN</span></div>
        <div class="sv-brand-sub">INDUSTRIAL AI WORKBENCH</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

    st.markdown('<div class="sv-nav-label">NAVIGATION</div>', unsafe_allow_html=True)
    page = st.radio("nav", [
        "Overview",
        "AI Workbench",
        "Model Intelligence",
        "Document Intelligence",
        "Knowledge Base",
        "Agentic Workspace",
        "Code Sandbox",
        "Report Generation",
        "Audit & Security",
        "System Settings",
    ], label_visibility="collapsed")

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="sv-nav-label">SYSTEM HEALTH</div>', unsafe_allow_html=True)

    inet_cls  = "sv-sys-val-on" if health.internet == "online" else ("sv-sys-val-off" if health.internet == "offline" else "sv-sys-val-warn")
    olm_cls   = "sv-sys-val-on" if online else "sv-sys-val-off"
    run_cls   = "sv-sys-val-on" if health.runtime == "running" else "sv-sys-val-warn"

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
        <div style="font-size:10px;color:#9A8B6E;margin-top:8px;">
            Checked {health.checked_at}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("Refresh Status", use_container_width=True):
        st.session_state.health = get_health()
        st.rerun()

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)
    st.markdown('<p style="font-size:10px;color:#9A8B6E;text-align:center;letter-spacing:1px;">SOVEREIGN v1.0 · PROTOTYPE</p>', unsafe_allow_html=True)


# ── Page header helper ────────────────────────────────────────────────────────
def page_header(label: str, title: str):
    badge_color = "#2E7D52" if online else "#C0392B"
    badge_bg    = "#E6F4EC" if online else "#FBE8E8"
    badge_text  = "LOCAL EXECUTION" if online else "OLLAMA OFFLINE"
    st.markdown(f"""
    <div class="sv-page-header">
        <div>
            <div class="sv-breadcrumb">SOVEREIGN / {label}</div>
            <div class="sv-page-title">{title}</div>
        </div>
        <div style="background:{badge_bg};border:1px solid {badge_color};
                    border-radius:20px;padding:5px 14px;font-size:11px;
                    color:{badge_color};font-weight:700;letter-spacing:1px;">
            ● {badge_text}
        </div>
    </div>
    """, unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# OVERVIEW
# ══════════════════════════════════════════════════════════════════════════════
if page == "Overview":
    page_header("OVERVIEW", "Overview")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">ON-PREMISE AGENTIC AI WORKBENCH</div>
        <div class="sv-hero-title">SOVEREIGN<br><span>INTELLIGENCE. UNDER YOUR CONTROL.</span></div>
        <p class="sv-hero-sub">
            A secure, local-first, multi-model agentic AI workbench for sensitive industrial environments.
            All inference, document processing and knowledge retrieval run entirely on-device.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # ── 4 live metric cards ──
    c1, c2, c3, c4 = st.columns(4)
    inet_val_cls = status_color(health.internet)
    olm_val_cls  = status_color(health.ollama)
    run_val_cls  = status_color(health.runtime)

    with c1:
        st.markdown(f"""
        <div class="sv-metric sv-metric-{inet_val_cls}">
            <div class="sv-metric-label">INTERNET CONNECTIVITY</div>
            <div class="sv-metric-value {inet_val_cls}">{health.internet.upper()}</div>
            <div class="sv-metric-note">TCP probe · {health.checked_at}</div>
        </div>""", unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div class="sv-metric sv-metric-{olm_val_cls}">
            <div class="sv-metric-label">LOCAL AI ENGINE</div>
            <div class="sv-metric-value {olm_val_cls}">{health.ollama.upper()}</div>
            <div class="sv-metric-note">localhost:11434</div>
        </div>""", unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
        <div class="sv-metric sv-metric-info">
            <div class="sv-metric-label">INSTALLED LOCAL MODELS</div>
            <div class="sv-metric-value info">{health.model_count}</div>
            <div class="sv-metric-note">Detected via Ollama API</div>
        </div>""", unsafe_allow_html=True)
    with c4:
        st.markdown(f"""
        <div class="sv-metric sv-metric-{run_val_cls}">
            <div class="sv-metric-label">SOVEREIGN RUNTIME</div>
            <div class="sv-metric-value {run_val_cls}">{health.runtime.upper()}</div>
            <div class="sv-metric-note">Core components status</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    col_left, col_right = st.columns([1.5, 1])

    # ── Model availability ──
    with col_left:
        st.markdown('<div class="sv-section-label">LOCAL MODEL AVAILABILITY</div>', unsafe_allow_html=True)
        if health.models:
            for m in health.models:
                size_str = f"{int(m['size_mb'])} MB" if m['size_mb'] else "—"
                family   = m['family'] or "—"
                param    = m['parameter_size'] or "—"
                st.markdown(f"""
                <div class="sv-model-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div class="sv-model-name">{m['name']}</div>
                        <span class="sv-badge sv-badge-green">● AVAILABLE</span>
                    </div>
                    <div class="sv-model-meta" style="margin-top:6px;">
                        Family: {family} &nbsp;|&nbsp; Params: {param} &nbsp;|&nbsp; Size: {size_str}
                    </div>
                </div>""", unsafe_allow_html=True)
        else:
            st.markdown('<div class="sv-warn-box">No models detected. Ensure Ollama is running and models are pulled.</div>', unsafe_allow_html=True)

    # ── Capabilities + Recent Activity ──
    with col_right:
        st.markdown('<div class="sv-section-label">PLATFORM CAPABILITIES</div>', unsafe_allow_html=True)
        caps = [
            ("Multi-model intelligent routing", True),
            ("Local AI inference via Ollama", True),
            ("Industrial document intelligence", True),
            ("Audit logging (SQLite)", True),
            ("Local knowledge base (RAG)", True),
            ("Agentic task orchestration", True),
            ("Restricted code sandbox", False),
            ("Automated report generation", False),
        ]
        cap_html = '<div class="sv-panel"><div class="sv-panel-title">Capabilities</div>'
        for cap, done in caps:
            dot = "sv-cap-dot-on" if done else "sv-cap-dot-off"
            label_color = "#3D3520" if done else "#9A8B6E"
            tag = '<span class="sv-badge sv-badge-green" style="font-size:9px;">LIVE</span>' if done else '<span class="sv-badge sv-badge-amber" style="font-size:9px;">PLANNED</span>'
            cap_html += f'<div class="sv-cap-item"><div class="{dot}"></div><span style="flex:1;color:{label_color};">{cap}</span>{tag}</div>'
        cap_html += "</div>"
        st.markdown(cap_html, unsafe_allow_html=True)

        st.markdown('<div class="sv-section-label" style="margin-top:16px;">RECENT ACTIVITY</div>', unsafe_allow_html=True)
        events = get_recent_events(limit=6)
        if events:
            rows_html = '<div class="sv-panel"><div class="sv-panel-title">Audit Trail</div>'
            for e in events:
                status_cls = "sv-activity-ok" if e["status"] == "ok" else "sv-activity-err"
                rows_html += f"""
                <div class="sv-activity-row">
                    <span class="sv-activity-time">{e['timestamp']}</span>
                    <span class="sv-activity-cat">{e['category']}</span>
                    <span class="sv-activity-act">{e['action']}</span>
                    <span class="{status_cls}">{e['status'].upper()}</span>
                </div>"""
            rows_html += "</div>"
            st.markdown(rows_html, unsafe_allow_html=True)
        else:
            st.markdown('<div class="sv-info-box">No activity recorded yet. Use the platform to generate audit events.</div>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# AI WORKBENCH
# ══════════════════════════════════════════════════════════════════════════════
elif page == "AI Workbench":
    page_header("AI WORKBENCH", "AI Workbench")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">INTELLIGENT MODEL INTERFACE</div>
        <div class="sv-hero-title">Multi-Model <span>Conversation</span></div>
        <p class="sv-hero-sub">Interact with locally hosted AI models. All inference runs on-device via Ollama.</p>
    </div>
    """, unsafe_allow_html=True)

    if not online:
        st.error("Ollama is offline. Start Ollama (`ollama serve`) before sending prompts.")

    col_cfg, col_info = st.columns([2, 1])
    with col_cfg:
        model_choice = st.selectbox(
            "Model Selection",
            ["Automatic Routing"] + model_names,
            help="Automatic Routing selects the best model based on your prompt."
        )
    with col_info:
        routing_info = {k: v for k, v in MODELS.items()}
        st.markdown(f"""
        <div class="sv-panel" style="padding:12px 16px;">
            <div style="font-size:11px;color:#9A8B6E;">Auto-routing map</div>
            <div style="font-size:11px;margin-top:6px;color:#3D3520;">
                Reasoning → <span style="color:#8B6914;">{routing_info['reasoning']}</span><br>
                Coding → <span style="color:#8B6914;">{routing_info['coding']}</span><br>
                General → <span style="color:#8B6914;">{routing_info['general']}</span>
            </div>
        </div>""", unsafe_allow_html=True)

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("meta"):
                st.caption(msg["meta"])

    prompt = st.chat_input("Ask SOVEREIGN anything..." if online else "Ollama offline — cannot process prompts")

    if prompt and online:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        task_type = detect_task_type(prompt)
        selected_model = MODELS[task_type] if model_choice == "Automatic Routing" else model_choice

        with st.chat_message("assistant"):
            with st.spinner(f"Running {selected_model} locally..."):
                try:
                    resp = requests.post(
                        config.ollama.chat_url,
                        json={"model": selected_model,
                              "messages": [{"role": "user", "content": prompt}],
                              "stream": False},
                        timeout=config.ollama.request_timeout,
                    )
                    resp.raise_for_status()
                    answer = resp.json()["message"]["content"]
                    meta = f"Model: **{selected_model}** · Task: **{task_type}** · Execution: **LOCAL**"
                    st.markdown(answer)
                    st.caption(meta)
                    st.session_state.messages.append({"role": "assistant", "content": answer, "meta": meta})
                    log_event("workbench", "model_invocation", {"model": selected_model, "task": task_type})
                except requests.exceptions.RequestException as e:
                    st.error(f"Model request failed: {e}")
                    log_event("workbench", "model_invocation", {"error": str(e)}, status="error")

    if st.session_state.messages:
        if st.button("Clear Conversation"):
            st.session_state.messages = []
            st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# MODEL INTELLIGENCE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Model Intelligence":
    page_header("MODEL INTELLIGENCE", "Model Intelligence")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">MODEL MANAGEMENT</div>
        <div class="sv-hero-title">Local Model <span>Registry</span></div>
        <p class="sv-hero-sub">Monitor installed models, routing configuration and availability. No model is loaded until needed.</p>
    </div>
    """, unsafe_allow_html=True)

    col_a, col_b = st.columns([1.4, 1])

    with col_a:
        st.markdown('<div class="sv-section-label">INSTALLED MODELS</div>', unsafe_allow_html=True)
        if health.models:
            for m in health.models:
                size_str = f"{int(m['size_mb'])} MB" if m['size_mb'] else "—"
                task_map = {
                    MODELS["reasoning"]: ("REASONING", "sv-badge-blue"),
                    MODELS["coding"]:    ("CODING",    "sv-badge-purple"),
                    MODELS["general"]:   ("GENERAL",   "sv-badge-green"),
                    EMBED_MODEL:         ("EMBEDDINGS","sv-badge-amber"),
                }
                task_label, task_cls = task_map.get(m["name"], ("GENERAL", "sv-badge-green"))
                st.markdown(f"""
                <div class="sv-model-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div class="sv-model-name">{m['name']}</div>
                        <div style="display:flex;gap:6px;">
                            <span class="sv-badge {task_cls}">{task_label}</span>
                            <span class="sv-badge sv-badge-green">AVAILABLE</span>
                        </div>
                    </div>
                    <div class="sv-model-meta" style="margin-top:8px;">
                        Family: {m['family'] or '—'} &nbsp;·&nbsp;
                        Parameters: {m['parameter_size'] or '—'} &nbsp;·&nbsp;
                        Size: {size_str}
                    </div>
                </div>""", unsafe_allow_html=True)
        else:
            st.markdown('<div class="sv-warn-box">No models detected. Ensure Ollama is running.</div>', unsafe_allow_html=True)

    with col_b:
        st.markdown('<div class="sv-section-label">ROUTING CONFIGURATION</div>', unsafe_allow_html=True)
        routing_rows = [
            ("REASONING", MODELS["reasoning"], "sv-badge-blue"),
            ("CODING",    MODELS["coding"],    "sv-badge-purple"),
            ("GENERAL",   MODELS["general"],   "sv-badge-green"),
            ("EMBEDDINGS",EMBED_MODEL,          "sv-badge-amber"),
        ]
        route_html = '<div class="sv-panel">'
        for task, model, cls in routing_rows:
            route_html += f"""
            <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid #E0D8C8;">
                <span class="sv-badge {cls}">{task}</span>
                <span style="font-size:12px;color:#3D3520;font-family:monospace;">{model}</span>
            </div>"""
        route_html += "</div>"
        st.markdown(route_html, unsafe_allow_html=True)

        st.markdown('<div class="sv-section-label" style="margin-top:16px;">AVAILABILITY CHECK</div>', unsafe_allow_html=True)
        if st.button("Run Availability Check", use_container_width=True):
            with st.spinner("Querying Ollama..."):
                availability = check_model_availability()
            for model, avail in availability.items():
                if avail:
                    st.success(f"● {model} — AVAILABLE")
                else:
                    st.warning(f"○ {model} — NOT FOUND")
            log_event("model_intelligence", "availability_check", availability)


# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENT INTELLIGENCE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Document Intelligence":
    page_header("DOCUMENT INTELLIGENCE", "Document Intelligence")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">INDUSTRIAL DOCUMENT PROCESSING</div>
        <div class="sv-hero-title">Local Document <span>Analysis</span></div>
        <p class="sv-hero-sub">Upload industrial documents for on-device extraction and AI analysis. No data leaves this machine.</p>
    </div>
    """, unsafe_allow_html=True)

    # ── Status checks ──
    ocr_status    = check_ocr_status()
    vision_status = check_vision_status()

    if not ocr_status.available:
        st.markdown(
            f'<div class="sv-warn-box">Tesseract OCR not installed — scanned PDFs and images will not extract text. '
            f'Install: <code>{ocr_status.install_cmd}</code></div>',
            unsafe_allow_html=True,
        )

    # Vision status banner
    if vision_status.available:
        st.markdown(
            f'<div class="sv-info-box" style="border-color:#4CAF7D;color:#2E7D52;">'
            f'Vision model <strong>{vision_status.model}</strong> is installed. '
            f'Upload a PNG/JPG image to run visual analysis.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="sv-warn-box">Vision model not available: {vision_status.message}</div>',
            unsafe_allow_html=True,
        )

    col_up, col_info = st.columns([1.6, 1])

    with col_up:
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
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>CSV (tabular data)</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>XLSX (Excel workbooks)</div>
            <div class="sv-cap-item"><div class="{ocr_dot}"></div>PNG / JPG (OCR {'READY' if ocr_status.available else 'UNAVAILABLE'})</div>
            <div class="sv-cap-item"><div class="{vis_dot}"></div>Vision analysis ({'READY' if vision_status.available else 'NOT INSTALLED'})</div>
        </div>
        <div class="sv-panel" style="margin-top:8px;">
            <div class="sv-panel-title">Document Store</div>
            <div style="font-size:13px;color:#8B6914;">{doc_cnt} document{'s' if doc_cnt != 1 else ''} stored</div>
        </div>""", unsafe_allow_html=True)

    # ── Process each uploaded file ──
    if uploaded_files:
        for uploaded_file in uploaded_files:
            file_bytes = uploaded_file.read()
            ext = Path(uploaded_file.name).suffix.lower()
            is_image = ext in {".png", ".jpg", ".jpeg"}

            st.markdown(f"""
            <div class="sv-panel" style="margin-top:12px;">
                <div class="sv-panel-title">{'Image' if is_image else 'Document'}: {uploaded_file.name}</div>
                <div style="display:flex;gap:32px;flex-wrap:wrap;">
                    <div><div class="sv-metric-label">SIZE</div>
                         <div style="color:#1A1A2E;font-size:13px;">{len(file_bytes)/1024:.1f} KB</div></div>
                    <div><div class="sv-metric-label">TYPE</div>
                         <div style="color:#1A1A2E;font-size:13px;">{ext.upper()}</div></div>
                </div>
            </div>""", unsafe_allow_html=True)

            # ── IMAGE: Vision analysis path ──
            if is_image and vision_status.available:
                # Show image preview
                st.image(file_bytes, caption=uploaded_file.name, use_container_width=False, width=400)

                st.markdown('<div class="sv-section-label">VISION ANALYSIS</div>', unsafe_allow_html=True)

                vision_prompt_key = f"vision_prompt_{uploaded_file.name}"
                vision_preset_key = f"vision_preset_{uploaded_file.name}"

                preset_options = [
                    "Describe this image in detail.",
                    "Identify all visible objects in this image.",
                    "Extract any visible text from this image.",
                    "Explain the diagram or chart shown in this image.",
                    "Summarise the visual information in this image.",
                    "Custom question...",
                ]
                preset = st.selectbox(
                    "Question preset",
                    preset_options,
                    key=vision_preset_key,
                )
                if preset == "Custom question...":
                    vision_prompt = st.text_input(
                        "Enter your question about this image",
                        key=vision_prompt_key,
                        placeholder="e.g. What safety hazards are visible?",
                    )
                else:
                    vision_prompt = preset

                if st.button(f"Analyse Image — {uploaded_file.name}", key=f"vis_{uploaded_file.name}"):
                    if not vision_prompt.strip():
                        st.warning("Enter a question first.")
                    else:
                        with st.spinner(f"Running {vision_status.model} locally — this may take 30-90 seconds on CPU..."):
                            vision_result = analyze_image(file_bytes, prompt=vision_prompt)

                        if vision_result["verified"]:
                            # Only show LIVE badge after confirmed real inference
                            st.markdown(
                                f'<span class="sv-badge sv-badge-green">LIVE</span> '
                                f'<span style="font-size:11px;color:#9A8B6E;">Model: {vision_result["model"]} · LOCAL INFERENCE</span>',
                                unsafe_allow_html=True,
                            )
                            st.markdown(vision_result["text"])
                            log_event(
                                "document_intelligence", "vision_analysis",
                                {"file": uploaded_file.name, "model": vision_result["model"],
                                 "prompt": vision_prompt[:100], "chars": len(vision_result["text"])},
                            )
                        else:
                            st.error(f"Vision analysis failed: {vision_result['text']}")
                            log_event(
                                "document_intelligence", "vision_analysis",
                                {"file": uploaded_file.name, "error": vision_result["text"]},
                                status="error",
                            )

                # Also offer OCR text extraction for images
                if ocr_status.available:
                    with st.expander("OCR Text Extraction (Tesseract)", expanded=False):
                        with st.spinner("Extracting text via OCR..."):
                            outcome = process_upload(file_bytes, uploaded_file.name)
                        if outcome.get("result") and outcome["result"].text:
                            st.text_area("", outcome["result"].text[:config.documents.max_preview_chars],
                                         height=200, label_visibility="collapsed")
                        elif outcome.get("duplicate"):
                            st.info(f"Already in store (doc id={outcome['doc_id']}).")
                        else:
                            st.info("No text extracted via OCR.")
                continue  # skip document processing path for images with vision

            # ── DOCUMENT (or image without vision) processing path ──
            with st.spinner(f"Processing {uploaded_file.name}..."):
                outcome = process_upload(file_bytes, uploaded_file.name)

            if not outcome["success"] and outcome.get("error"):
                st.error(f"{uploaded_file.name}: {outcome['error']}")
                log_event("document_intelligence", "upload_failed",
                          {"file": uploaded_file.name, "error": outcome["error"]}, status="error")
                continue

            if outcome.get("duplicate"):
                st.info(f"{uploaded_file.name} already in store (doc id={outcome['doc_id']}).")
                # Still show vision UI for duplicate images if vision available
                if is_image and vision_status.available:
                    st.image(file_bytes, caption=uploaded_file.name, use_container_width=False, width=400)
                continue

            result = outcome.get("result")
            if result is None:
                st.warning(f"{uploaded_file.name}: no extraction result.")
                continue

            log_event("document_intelligence", "upload_extract",
                      {"file": uploaded_file.name, "words": result.word_count,
                       "pages": result.page_count, "doc_id": outcome["doc_id"]},
                      status="ok" if result.success else "error")

            if result.error:
                st.error(f"Extraction error: {result.error}")
            else:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Pages", result.page_count)
                m2.metric("Words", f"{result.word_count:,}")
                m3.metric("Doc ID", outcome["doc_id"])
                m4.metric("OCR Used", "Yes" if result.ocr_used else "No")

                if result.warnings:
                    for w in result.warnings:
                        st.warning(w)

                if hasattr(result, "sheet_names") and result.sheet_names:
                    st.caption(f"Sheets: {', '.join(result.sheet_names)}")

                with st.expander(f"Preview: {uploaded_file.name}", expanded=False):
                    preview = result.text[:config.documents.max_preview_chars]
                    if len(result.text) > config.documents.max_preview_chars:
                        preview += "\n\n[Truncated]"
                    st.text_area("", preview, height=250, label_visibility="collapsed")

                # ── AI Analysis (text documents) ──
                if online:
                    st.markdown('<div class="sv-section-label">AI ANALYSIS</div>', unsafe_allow_html=True)
                    analysis_col, _ = st.columns([2, 1])
                    with analysis_col:
                        analysis_key  = f"analysis_type_{uploaded_file.name}"
                        custom_key    = f"custom_q_{uploaded_file.name}"
                        analysis_type = st.selectbox(
                            "Analysis Type",
                            ["Executive Summary", "Key Findings",
                             "Risk Identification", "Recommended Actions", "Custom Question"],
                            key=analysis_key,
                        )
                        custom_q = ""
                        if analysis_type == "Custom Question":
                            custom_q = st.text_input("Your question", key=custom_key)

                    if st.button(f"Run Analysis — {uploaded_file.name}", key=f"run_{uploaded_file.name}"):
                        if analysis_type == "Custom Question" and not custom_q.strip():
                            st.warning("Enter a question first.")
                        else:
                            doc_ctx = result.text[:config.documents.max_doc_context]
                            prompts = {
                                "Executive Summary":   f"Provide a concise executive summary:\n\n{doc_ctx}",
                                "Key Findings":        f"List key findings with evidence from the text:\n\n{doc_ctx}",
                                "Risk Identification": f"Identify safety risks and anomalies. Cite specific sections:\n\n{doc_ctx}",
                                "Recommended Actions": f"Based only on this document, list recommended actions:\n\n{doc_ctx}",
                                "Custom Question":     f"Answer using only information from the document.\n\nQuestion: {custom_q}\n\nDocument:\n{doc_ctx}",
                            }
                            with st.spinner(f"Analysing with {MODELS['reasoning']}..."):
                                try:
                                    resp = requests.post(
                                        config.ollama.chat_url,
                                        json={"model": MODELS["reasoning"],
                                              "messages": [{"role": "user", "content": prompts[analysis_type]}],
                                              "stream": False},
                                        timeout=config.ollama.request_timeout,
                                    )
                                    resp.raise_for_status()
                                    answer = resp.json()["message"]["content"]
                                    st.markdown(answer)
                                    st.caption(f"Model: {MODELS['reasoning']} · Source: {uploaded_file.name} · LOCAL")
                                    log_event("document_intelligence", "ai_analysis",
                                              {"file": uploaded_file.name, "analysis": analysis_type})
                                except requests.exceptions.RequestException as e:
                                    st.error(f"AI analysis failed: {e}")

    # ── Document store browser ──
    st.markdown('<div class="sv-section-label" style="margin-top:24px;">DOCUMENT STORE</div>', unsafe_allow_html=True)
    docs = list_documents(limit=50)
    if docs:
        for doc in docs:
            col_d, col_del = st.columns([5, 1])
            with col_d:
                ok_badge = '<span class="sv-badge sv-badge-green">EXTRACTED</span>' if doc.extraction_ok else '<span class="sv-badge sv-badge-amber">PENDING</span>'
                st.markdown(f"""
                <div style="padding:8px 0;border-bottom:1px solid #E0D8C8;">
                    <span style="color:#8B6914;font-weight:600;">{doc.filename}</span>
                    &nbsp;{ok_badge}&nbsp;
                    <span style="color:#9A8B6E;font-size:11px;">{doc.size_kb} KB · {doc.extension.upper()} · {doc.uploaded_at}</span>
                    <span style="color:#9A8B6E;font-size:11px;"> · {doc.word_count:,} words · {doc.page_count} pages</span>
                </div>""", unsafe_allow_html=True)
            with col_del:
                if st.button("Delete", key=f"del_{doc.id}", help=f"Delete {doc.filename}"):
                    ok, msg, chunks_removed = delete_document_everywhere(doc.id)
                    if ok:
                        st.success(msg)
                        log_event("document_intelligence", "delete_document",
                                  {"doc_id": doc.id, "file": doc.filename,
                                   "vector_chunks_removed": chunks_removed})
                        st.rerun()
                    else:
                        st.error(msg)
    else:
        st.markdown('<div class="sv-info-box">No documents in store yet. Upload files above.</div>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE BASE
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Knowledge Base":
    page_header("KNOWLEDGE BASE", "Knowledge Base")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">LOCAL KNOWLEDGE RETRIEVAL</div>
        <div class="sv-hero-title">RAG <span>Pipeline</span></div>
        <p class="sv-hero-sub">Index documents locally, search semantically and get grounded answers with source references. All embeddings and vectors stored on-device.</p>
    </div>
    """, unsafe_allow_html=True)

    # ── Embedding model status ──
    embed_status = check_embed_model()
    stats        = collection_stats()

    if not embed_status["available"]:
        st.markdown(
            f'<div class="sv-warn-box">Embedding model unavailable: {embed_status["message"]}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="sv-info-box" style="border-color:#4CAF7D;color:#2E7D52;">'
            f'<span class="sv-badge sv-badge-green">LIVE</span> '
            f'Embedding model <strong>{embed_status["model"]}</strong> ready '
            f'(dim={embed_status["dim"]}) &nbsp;|&nbsp; '
            f'<strong>{stats["count"]}</strong> chunks indexed in ChromaDB</div>',
            unsafe_allow_html=True,
        )

    # ── Stats row ──
    kb_docs = list_documents(limit=200)
    indexed_docs  = [d for d in kb_docs if d.is_indexed]
    eligible_docs = eligible_documents(limit=200)

    sc1, sc2, sc3, sc4 = st.columns(4)
    sc1.metric("Documents in Store", len(kb_docs))
    sc2.metric("Indexed Documents",  len(indexed_docs))
    sc3.metric("Total Chunks",       stats["count"])
    sc4.metric("Eligible to Index",  len(eligible_docs))

    st.markdown('<div class="sv-brand-divider"></div>', unsafe_allow_html=True)

    # ── Tabs ──
    tab_index, tab_search, tab_ask = st.tabs(["Index Documents", "Search", "Ask a Question"])

    # ════════════════════════════════════════
    # TAB 1 — INDEX DOCUMENTS
    # ════════════════════════════════════════
    with tab_index:
        st.markdown('<div class="sv-section-label">DOCUMENT INDEX MANAGEMENT</div>', unsafe_allow_html=True)

        if not embed_status["available"]:
            st.warning("Embedding model is not available. Cannot index documents.")
        else:
            # Index all eligible
            if eligible_docs:
                if st.button(f"Index All Eligible Documents ({len(eligible_docs)})",
                             use_container_width=True):
                    progress = st.progress(0, text="Starting indexing...")
                    for i, doc in enumerate(eligible_docs):
                        progress.progress((i) / len(eligible_docs),
                                          text=f"Indexing {doc.filename}...")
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

        st.markdown('<div class="sv-section-label" style="margin-top:16px;">ALL DOCUMENTS</div>',
                    unsafe_allow_html=True)

        if kb_docs:
            eligible_ids = {d.id for d in eligible_docs}
            for doc in kb_docs:
                col_info, col_idx, col_del = st.columns([4, 2, 1])
                with col_info:
                    changed = doc.id in eligible_ids and doc.is_indexed
                    idx_badge = (
                        f'<span class="sv-badge sv-badge-amber">FILE CHANGED — RE-INDEX</span>'
                        if changed else
                        (f'<span class="sv-badge sv-badge-green">INDEXED {doc.chunk_count} chunks</span>'
                         if doc.is_indexed else
                         ('<span class="sv-badge sv-badge-amber">NOT INDEXED</span>'
                          if doc.extraction_ok else
                          '<span class="sv-badge sv-badge-red">EXTRACTION FAILED</span>'))
                    )
                    st.markdown(f"""
                    <div style="padding:8px 0;border-bottom:1px solid #E0D8C8;">
                        <span style="color:#8B6914;font-weight:600;">{doc.filename}</span>
                        &nbsp;{idx_badge}&nbsp;
                        <span style="color:#9A8B6E;font-size:11px;">
                            {doc.size_kb} KB &middot; {doc.extension.upper()} &middot; {doc.word_count:,} words
                        </span>
                    </div>""", unsafe_allow_html=True)
                with col_idx:
                    if embed_status["available"] and doc.extraction_ok:
                        btn_label = "Re-index" if doc.is_indexed else "Index"
                        if st.button(btn_label, key=f"idx_{doc.id}"):
                            with st.spinner(f"Indexing {doc.filename}..."):
                                res = reindex_document(doc.id, force=True)
                            if res["success"] and not res["skipped"]:
                                st.success(f"{res['chunks_added']} chunks indexed")
                                st.rerun()
                            elif res["skipped"]:
                                st.info(res["reason"])
                            else:
                                st.error(res["error"])
                with col_del:
                    if doc.is_indexed:
                        if st.button("Remove", key=f"ridx_{doc.id}",
                                     help="Remove from knowledge base"):
                            res = delete_from_index(doc.id, doc.filename)
                            if res["success"]:
                                clear_index_status(doc.id)
                                st.success(f"Removed {res['chunks_deleted']} chunks")
                                log_event("knowledge_base", "delete_from_index",
                                          {"doc_id": doc.id, "file": doc.filename})
                                st.rerun()
                            else:
                                st.error(res["error"])
        else:
            st.markdown('<div class="sv-info-box">No documents in store. Upload documents via Document Intelligence first.</div>',
                        unsafe_allow_html=True)

    # ════════════════════════════════════════
    # TAB 2 — SEARCH
    # ════════════════════════════════════════
    with tab_search:
        st.markdown('<div class="sv-section-label">SEMANTIC SEARCH</div>', unsafe_allow_html=True)

        if not embed_status["available"]:
            st.warning("Embedding model unavailable — cannot search.")
        elif stats["count"] == 0:
            st.info("No documents indexed yet. Index documents in the Index tab first.")
        else:
            search_col, cfg_col = st.columns([3, 1])
            with search_col:
                search_query = st.text_input(
                    "Search query",
                    placeholder="e.g. pump pressure anomaly, valve inspection findings",
                    key="kb_search_query",
                )
            with cfg_col:
                search_topk = st.number_input("Top K results", min_value=1, max_value=20,
                                              value=config.rag.top_k, key="kb_topk")

            # Optional document filter
            doc_filter_options = ["All indexed documents"] + [
                f"{d.filename} (id={d.id})" for d in indexed_docs
            ]
            doc_filter_sel = st.selectbox("Filter by document", doc_filter_options,
                                          key="kb_doc_filter")
            doc_id_filter = None
            if doc_filter_sel != "All indexed documents":
                doc_id_filter = int(doc_filter_sel.split("id=")[1].rstrip(")"))

            if st.button("Search", key="kb_search_btn", use_container_width=True):
                if not search_query.strip():
                    st.warning("Enter a search query.")
                else:
                    with st.spinner("Generating query embedding and searching..."):
                        from backend.rag.embedder import embed_query
                        from backend.rag.vector_store import search_chunks
                        try:
                            q_emb    = embed_query(search_query)
                            results  = search_chunks(q_emb, top_k=search_topk,
                                                     doc_id_filter=doc_id_filter)
                        except RuntimeError as e:
                            st.error(f"Search failed: {e}")
                            results = []

                    log_event("knowledge_base", "semantic_search",
                              {"query_len": len(search_query), "results": len(results)})

                    if not results:
                        st.info("No relevant passages found. Try a different query or index more documents.")
                    else:
                        st.markdown(f'<div class="sv-section-label">{len(results)} PASSAGES RETRIEVED</div>',
                                    unsafe_allow_html=True)
                        for i, r in enumerate(results, 1):
                            ref = r.filename
                            if r.sheet_name:
                                ref += f" [Sheet: {r.sheet_name}]"
                            elif r.page_number > 0:
                                ref += f" [Page {r.page_number}]"
                            with st.expander(
                                f"[{i}] {ref}  —  distance: {r.distance:.4f}",
                                expanded=(i == 1),
                            ):
                                st.markdown(f"""
                                <div style="font-size:11px;color:#9A8B6E;margin-bottom:6px;">
                                    doc_id={r.doc_id} &middot; chunk={r.chunk_index}
                                </div>""", unsafe_allow_html=True)
                                st.text(r.text)

    # ════════════════════════════════════════
    # TAB 3 — ASK A QUESTION
    # ════════════════════════════════════════
    with tab_ask:
        st.markdown('<div class="sv-section-label">GROUNDED QUESTION ANSWERING</div>',
                    unsafe_allow_html=True)

        if not embed_status["available"]:
            st.warning("Embedding model unavailable — cannot answer questions.")
        elif not online:
            st.warning("Ollama is offline — cannot generate answers.")
        elif stats["count"] == 0:
            st.info("No documents indexed yet. Index documents in the Index tab first.")
        else:
            rag_col, rag_cfg = st.columns([3, 1])
            with rag_col:
                rag_question = st.text_area(
                    "Your question",
                    height=80,
                    placeholder="e.g. What were the findings from the pump inspection?",
                    key="kb_rag_question",
                )
            with rag_cfg:
                rag_topk  = st.number_input("Chunks to retrieve", min_value=1, max_value=20,
                                            value=config.rag.top_k, key="kb_rag_topk")
                rag_model = st.selectbox("Reasoning model",
                                         [config.models.reasoning, config.models.general],
                                         key="kb_rag_model")

            # Optional document scope
            rag_filter_options = ["All indexed documents"] + [
                f"{d.filename} (id={d.id})" for d in indexed_docs
            ]
            rag_filter_sel = st.selectbox("Scope to document", rag_filter_options,
                                          key="kb_rag_filter")
            rag_doc_filter = None
            if rag_filter_sel != "All indexed documents":
                rag_doc_filter = int(rag_filter_sel.split("id=")[1].rstrip(")"))

            if st.button("Ask", key="kb_ask_btn", use_container_width=True):
                if not rag_question.strip():
                    st.warning("Enter a question first.")
                else:
                    with st.spinner(
                        f"Retrieving evidence and generating answer with {rag_model}..."
                    ):
                        rag_result: RAGResult = ask(
                            question=rag_question,
                            top_k=rag_topk,
                            doc_id_filter=rag_doc_filter,
                            model=rag_model,
                        )

                    if rag_result.error and not rag_result.has_evidence:
                        st.error(rag_result.answer)
                    else:
                        # Answer
                        st.markdown('<div class="sv-section-label">ANSWER</div>',
                                    unsafe_allow_html=True)
                        if rag_result.has_evidence:
                            st.markdown(
                                f'<span class="sv-badge sv-badge-green">LIVE</span> '
                                f'<span style="font-size:11px;color:#9A8B6E;">'
                                f'Model: {rag_result.model} &middot; '
                                f'{rag_result.chunks_used} chunks retrieved &middot; LOCAL</span>',
                                unsafe_allow_html=True,
                            )
                        st.markdown(rag_result.answer)

                        # Sources
                        if rag_result.sources:
                            st.markdown('<div class="sv-section-label" style="margin-top:12px;">SOURCE REFERENCES</div>',
                                        unsafe_allow_html=True)
                            for i, src in enumerate(rag_result.sources, 1):
                                dist_pct = max(0, round((1 - src["distance"]) * 100, 1))
                                st.markdown(f"""
                                <div style="padding:6px 0;border-bottom:1px solid #E0D8C8;font-size:12px;">
                                    <span style="color:#8B6914;">[{i}]</span>
                                    <span style="color:#3D3520;"> {src['ref']}</span>
                                    <span style="color:#9A8B6E;"> &middot; chunk {src['chunk_index']} &middot; similarity {dist_pct}%</span>
                                </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# AGENTIC WORKSPACE  — Phase 5
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Agentic Workspace":
    page_header("AGENTIC WORKSPACE", "Agentic Workspace")

    from backend.agent import (
        registry as agent_registry, start_agent, resume_after_approval,
        list_runs, cancel_run, RunStatus, load_run,
    )

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">AUTONOMOUS TASK ORCHESTRATION</div>
        <div class="sv-hero-title">Agentic <span>Execution Engine</span></div>
        <p class="sv-hero-sub">Plan, decompose and execute multi-step AI workflows using local tools.
        All inference, retrieval and storage runs entirely on-device.</p>
    </div>
    """, unsafe_allow_html=True)

    # ── Session state ──
    if "agent_run_id" not in st.session_state:
        st.session_state.agent_run_id = None
    if "agent_state"  not in st.session_state:
        st.session_state.agent_state  = None

    tab_run, tab_tools, tab_history = st.tabs([
        "Run Agent", "Available Tools", "Workflow History"
    ])

    # ════════════════════════════════════
    # TAB 1 — RUN AGENT
    # ════════════════════════════════════
    with tab_run:
        st.markdown('<div class="sv-section-label">TASK INPUT</div>', unsafe_allow_html=True)

        if not online:
            st.warning("Ollama is offline. Start Ollama before running the agent.")

        task_input = st.text_area(
            "Describe your task",
            height=90,
            placeholder=(
                "e.g. Search the knowledge base for information about pump maintenance "
                "and generate a DRAFT summary report."
            ),
            key="agent_task_input",
        )

        col_start, col_cancel = st.columns([2, 1])
        with col_start:
            start_clicked = st.button(
                "Start Agent",
                disabled=not online or not task_input.strip(),
                use_container_width=True,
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
            log_event("agent", "cancelled_by_user",
                      {"run_id": st.session_state.agent_run_id})

        if start_clicked and task_input.strip():
            st.session_state.agent_state  = None
            st.session_state.agent_run_id = None
            log_event("agent", "task_submitted", {"task": task_input[:200]})

            with st.spinner("Agent running — this may take a minute on CPU…"):
                state = start_agent(task_input.strip())
            st.session_state.agent_state  = state
            st.session_state.agent_run_id = state.run_id
            st.rerun()

        # ── Show current run state ──
        state = st.session_state.agent_state
        if state is not None:

            # ── Approval gate ──
            if state.needs_approval and state.pending_approval:
                pending = state.pending_approval
                st.markdown('<div class="sv-section-label" style="color:#9B6400;">APPROVAL REQUIRED</div>',
                            unsafe_allow_html=True)
                st.warning(
                    f"The agent wants to execute **{pending['tool']}** "
                    f"with inputs: `{pending['inputs']}`\n\n"
                    "This action requires your approval."
                )
                ap_col, rj_col = st.columns(2)
                with ap_col:
                    if st.button("Approve", key="approve_btn", use_container_width=True):
                        with st.spinner("Continuing agent run…"):
                            state = resume_after_approval(state.run_id, approved=True)
                        st.session_state.agent_state = state
                        log_event("agent", "user_approved",
                                  {"run_id": state.run_id, "tool": pending["tool"]})
                        st.rerun()
                with rj_col:
                    if st.button("Reject", key="reject_btn", use_container_width=True):
                        with st.spinner("Continuing without that action…"):
                            state = resume_after_approval(state.run_id, approved=False)
                        st.session_state.agent_state = state
                        log_event("agent", "user_rejected",
                                  {"run_id": state.run_id, "tool": pending["tool"]})
                        st.rerun()

            # ── Status badge ──
            status_colors = {
                RunStatus.RUNNING:           ("#9B6400",  "#FBF3E0"),
                RunStatus.COMPLETED:         ("#2E7D52",  "#E6F4EC"),
                RunStatus.FAILED:            ("#C0392B",  "#FBE8E8"),
                RunStatus.CANCELLED:         ("#9A8B6E",  "#F5F0E8"),
                RunStatus.AWAITING_APPROVAL: ("#1565C0",  "#E8F4FB"),
            }
            sc, sbg = status_colors.get(state.status, ("#9A8B6E", "#F5F0E8"))
            st.markdown(
                f'<div style="margin:10px 0;padding:8px 16px;background:{sbg};'
                f'border:1px solid {sc};border-radius:8px;font-size:12px;'
                f'font-weight:700;color:{sc};">'
                f'Run: {state.run_id[:8]}… &nbsp;|&nbsp; Status: {state.status.upper()}'
                f'</div>',
                unsafe_allow_html=True,
            )

            # ── Execution plan ──
            if state.plan:
                st.markdown('<div class="sv-section-label">EXECUTION PLAN</div>',
                            unsafe_allow_html=True)
                plan_html = '<div class="sv-panel"><div class="sv-pipeline">'
                done_steps = {s.tool_name for s in state.steps if s.status == "success"}
                for item in state.plan:
                    num   = item.get("step", "?")
                    goal  = item.get("goal", "")
                    tool  = item.get("tool", "")
                    done  = tool in done_steps
                    cls   = "sv-step-done" if done else ""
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

            # ── Step timeline ──
            if state.steps:
                st.markdown('<div class="sv-section-label">EXECUTION TIMELINE</div>',
                            unsafe_allow_html=True)
                for s in state.steps:
                    icon  = "✓" if s.status == "success" else ("✗" if s.status == "failed" else "⊘")
                    color = "#2E7D52" if s.status == "success" else ("#C0392B" if s.status == "failed" else "#9A8B6E")
                    with st.expander(
                        f"{icon} Step {s.step_number}: {s.tool_name} — {s.observation[:80]}",
                        expanded=False,
                    ):
                        st.markdown(
                            f'<span style="font-size:11px;color:{color};font-weight:700;">'
                            f'{s.status.upper()}</span>'
                            f'<span style="font-size:11px;color:#9A8B6E;"> &nbsp;'
                            f'Started: {s.started_at} &nbsp;Finished: {s.finished_at}</span>',
                            unsafe_allow_html=True,
                        )
                        st.markdown("**Observation:** " + s.observation)
                        if s.tool_input:
                            st.json(s.tool_input)
                        if s.tool_output and s.tool_output.get("error"):
                            st.error(s.tool_output["error"])

            # ── Final answer ──
            if state.final_response:
                st.markdown('<div class="sv-section-label">FINAL ANSWER</div>',
                            unsafe_allow_html=True)
                st.markdown(state.final_response)

                if state.validation:
                    st.caption(f"Validation: {state.validation}")

            # ── Sources ──
            if state.sources:
                st.markdown('<div class="sv-section-label">SOURCE REFERENCES</div>',
                            unsafe_allow_html=True)
                for i, src in enumerate(state.sources, 1):
                    ref = src.get("ref", "")
                    st.markdown(
                        f'<div style="padding:5px 0;border-bottom:1px solid #E0D8C8;'
                        f'font-size:12px;color:#3D3520;">'
                        f'<span style="color:#8B6914;">[{i}]</span> {ref}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

            # ── Error ──
            if state.error:
                st.error(f"Agent error: {state.error}")

            # ── Outputs ──
            outputs_dir = Path(config.paths.outputs)
            if outputs_dir.exists():
                drafts = sorted(outputs_dir.glob("DRAFT_*.docx"), reverse=True)[:5]
                if drafts:
                    st.markdown('<div class="sv-section-label">GENERATED OUTPUT FILES</div>',
                                unsafe_allow_html=True)
                    for f in drafts:
                        st.markdown(
                            f'<div class="sv-info-box">'
                            f'📄 {f.name} &nbsp;({f.stat().st_size//1024} KB)'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

    # ════════════════════════════════════
    # TAB 2 — AVAILABLE TOOLS
    # ════════════════════════════════════
    with tab_tools:
        st.markdown('<div class="sv-section-label">REGISTERED TOOLS</div>',
                    unsafe_allow_html=True)
        for tool in agent_registry.list_tools():
            perm_color = {
                "read": "#2E7D52", "compute": "#1565C0",
                "write": "#9B6400", "delete": "#C0392B",
            }.get(tool["permission"], "#9A8B6E")
            with st.expander(f"**{tool['name']}** — {tool['description'][:80]}"):
                st.markdown(
                    f'<span class="sv-badge" style="background:#FBF3D8;'
                    f'color:{perm_color};border:1px solid {perm_color};">'
                    f'{tool["permission"].upper()}</span>',
                    unsafe_allow_html=True,
                )
                st.markdown("**Parameters:**")
                for p in tool["params"]:
                    req = "required" if p["required"] else "optional"
                    st.markdown(
                        f'- `{p["name"]}` ({p["type"]}, {req})'
                        + (f" — {p['description']}" if p["description"] else "")
                    )

    # ════════════════════════════════════
    # TAB 3 — WORKFLOW HISTORY
    # ════════════════════════════════════
    with tab_history:
        st.markdown('<div class="sv-section-label">RECENT AGENT RUNS</div>',
                    unsafe_allow_html=True)
        runs = list_runs(limit=20)
        if not runs:
            st.markdown(
                '<div class="sv-info-box">No agent runs recorded yet.</div>',
                unsafe_allow_html=True,
            )
        else:
            for r in runs:
                sc2 = {"completed": "#2E7D52", "failed": "#C0392B",
                       "cancelled": "#9A8B6E"}.get(r["status"], "#9B6400")
                st.markdown(
                    f'<div style="padding:8px 0;border-bottom:1px solid #E0D8C8;'
                    f'font-size:12px;">'
                    f'<span style="color:#8B6914;font-family:monospace;">'
                    f'{r["run_id"][:8]}…</span> &nbsp;'
                    f'<span style="color:#3D3520;">{r["user_request"][:60]}</span>'
                    f' &nbsp;<span style="color:{sc2};font-weight:700;">'
                    f'{r["status"].upper()}</span>'
                    f' &nbsp;<span style="color:#9A8B6E;">{r["created_at"]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            if st.button("Reload history"):
                st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# CODE SANDBOX
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Code Sandbox":
    page_header("CODE SANDBOX", "Code Sandbox")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">RESTRICTED CODE EXECUTION</div>
        <div class="sv-hero-title">Coding <span>Assistant</span></div>
        <p class="sv-hero-sub">Generate and review Python code using qwen2.5-coder:3b. Restricted execution environment in Phase 5.</p>
    </div>
    """, unsafe_allow_html=True)

    if not online:
        st.markdown('<div class="sv-warn-box">Ollama is offline. Start Ollama to generate code.</div>', unsafe_allow_html=True)

    code_request = st.text_area(
        "Describe the Python program",
        height=100,
        placeholder="e.g. Write a function that reads a CSV file and returns summary statistics for each numeric column",
    )

    col_btn, col_status = st.columns([1, 2])
    with col_btn:
        generate = st.button("Generate Code", disabled=not online, use_container_width=True)
    with col_status:
        st.markdown("""
        <div class="sv-warn-box">
            Execution isolation is implemented in Phase 5.
            Review all generated code before manual execution.
        </div>""", unsafe_allow_html=True)

    if generate and code_request.strip():
        gen_prompt = (
            "Write clean, well-commented Python code for the following task. "
            "Return only the code block with no explanation outside it:\n\n"
            + code_request
        )
        with st.spinner(f"Generating with {MODELS['coding']}..."):
            try:
                resp = requests.post(
                    config.ollama.chat_url,
                    json={"model": MODELS["coding"],
                          "messages": [{"role": "user", "content": gen_prompt}],
                          "stream": False},
                    timeout=config.ollama.request_timeout,
                )
                resp.raise_for_status()
                st.session_state.sandbox_code = resp.json()["message"]["content"]
                log_event("code_sandbox", "code_generation", {"request": code_request[:200]})
            except requests.exceptions.RequestException as e:
                st.error(f"Code generation failed: {e}")

    if st.session_state.sandbox_code:
        st.markdown('<div class="sv-section-label" style="margin-top:16px;">GENERATED CODE</div>', unsafe_allow_html=True)
        st.code(st.session_state.sandbox_code, language="python")
        if st.button("Clear"):
            st.session_state.sandbox_code = ""
            st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# REPORT GENERATION
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Report Generation":
    page_header("REPORT GENERATION", "Report Generation")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">AUTOMATED REPORT GENERATION</div>
        <div class="sv-hero-title">Industrial <span>Report Builder</span></div>
        <p class="sv-hero-sub">Generate professional DOCX, PDF, XLSX and CSV reports from AI analysis. All output stored locally.</p>
    </div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("""
        <div class="sv-panel">
            <div class="sv-panel-title">Supported Report Types</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Refinery Inspection Report</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Maintenance Summary Report</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Safety Risk Assessment</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Equipment Status Report</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Custom AI-Generated Report</div>
        </div>""", unsafe_allow_html=True)

    with col2:
        st.markdown("""
        <div class="sv-panel">
            <div class="sv-panel-title">Output Formats</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>DOCX — python-docx</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>PDF — reportlab</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>XLSX — openpyxl</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>CSV — pandas</div>
            <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>TXT — plain text</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("""
    <div class="sv-info-box">
        Phase 6 will implement full report generation using python-docx, reportlab and openpyxl.
        All required libraries are already installed. Reports will be populated from AI analysis
        of uploaded documents — no measurements or findings will be fabricated.
    </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# AUDIT & SECURITY
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Audit & Security":
    page_header("AUDIT & SECURITY", "Audit & Security")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">SECURITY OPERATIONS CENTER</div>
        <div class="sv-hero-title">Audit <span>& Security Monitor</span></div>
        <p class="sv-hero-sub">Complete visibility into platform activity. All records stored in local SQLite database.</p>
    </div>
    """, unsafe_allow_html=True)

    # Security status cards
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.markdown(f"""
        <div class="sv-metric sv-metric-info">
            <div class="sv-metric-label">INFERENCE ENDPOINT</div>
            <div class="sv-metric-value info" style="font-size:16px;">localhost:11434</div>
            <div class="sv-metric-note">Local only</div>
        </div>""", unsafe_allow_html=True)
    with s2:
        st.markdown(f"""
        <div class="sv-metric sv-metric-{'online' if online else 'offline'}">
            <div class="sv-metric-label">OLLAMA STATUS</div>
            <div class="sv-metric-value {'online' if online else 'offline'}">{'ONLINE' if online else 'OFFLINE'}</div>
            <div class="sv-metric-note">Local AI engine</div>
        </div>""", unsafe_allow_html=True)
    with s3:
        st.markdown(f"""
        <div class="sv-metric sv-metric-info">
            <div class="sv-metric-label">AUDIT DATABASE</div>
            <div class="sv-metric-value info" style="font-size:16px;">SQLite</div>
            <div class="sv-metric-note">logs/audit.db · local</div>
        </div>""", unsafe_allow_html=True)
    with s4:
        st.markdown("""
        <div class="sv-metric sv-metric-warn">
            <div class="sv-metric-label">NETWORK ISOLATION</div>
            <div class="sv-metric-value warn" style="font-size:16px;">UNVERIFIED</div>
            <div class="sv-metric-note">Phase 7 — not yet tested</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Filters
    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        filter_cat = st.selectbox("Filter by Category", ["All", "workbench", "document_intelligence",
                                                          "model_intelligence", "code_sandbox", "audit", "settings", "test"])
    with col_f2:
        filter_status = st.selectbox("Filter by Status", ["All", "ok", "error"])
    with col_f3:
        limit = st.selectbox("Records", [50, 100, 200, 500], index=1)

    events = get_recent_events(limit=limit)

    if filter_cat != "All":
        events = [e for e in events if e["category"] == filter_cat]
    if filter_status != "All":
        events = [e for e in events if e["status"] == filter_status]

    st.markdown(f'<div class="sv-section-label">{len(events)} AUDIT RECORDS</div>', unsafe_allow_html=True)

    if events:
        import pandas as pd
        df = pd.DataFrame(events)[["timestamp", "category", "action", "status", "detail"]]
        st.dataframe(df, use_container_width=True, height=400)

        outputs_dir = PROJECT_ROOT / "outputs"
        outputs_dir.mkdir(exist_ok=True)
        export_path = outputs_dir / "audit_export.csv"

        if st.button("Export to CSV"):
            export_csv(export_path)
            st.success(f"Exported to {export_path}")
            log_event("audit", "export_csv", {"path": str(export_path)})
    else:
        st.markdown('<div class="sv-info-box">No audit records match the current filters.</div>', unsafe_allow_html=True)

    st.markdown('<div class="sv-section-label" style="margin-top:20px;">SECURITY NOTES</div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="sv-panel">
        <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>All AI inference runs on localhost:11434 — no data sent to cloud</div>
        <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>Documents processed in-memory — not persisted unless explicitly saved</div>
        <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>Audit records stored in local SQLite — logs/audit.db</div>
        <div class="sv-cap-item"><div class="sv-cap-dot-on"></div>No cloud AI APIs imported anywhere in the codebase</div>
        <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Network isolation — not yet verified (Phase 7)</div>
        <div class="sv-cap-item"><div class="sv-cap-dot-off"></div>Code execution sandboxing — not yet implemented (Phase 5)</div>
    </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# SYSTEM SETTINGS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "System Settings":
    page_header("SYSTEM SETTINGS", "System Settings")

    st.markdown("""
    <div class="sv-hero">
        <div class="sv-hero-label">CONFIGURATION</div>
        <div class="sv-hero-title">System <span>Settings</span></div>
        <p class="sv-hero-sub">Configure SOVEREIGN runtime parameters, model routing and storage locations.</p>
    </div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown('<div class="sv-section-label">OLLAMA CONFIGURATION</div>', unsafe_allow_html=True)
        st.markdown(f"""
        <div class="sv-panel">
            <div class="sv-panel-title">Inference Endpoint</div>
            <div style="font-family:monospace;color:#8B6914;font-size:13px;margin-bottom:8px;">{config.ollama.base_url}</div>
            <div style="font-size:11px;color:#9A8B6E;">Edit sovereign.toml to change the Ollama endpoint.</div>
            <div style="margin-top:12px;">
                <span class="sv-badge {'sv-badge-green' if online else 'sv-badge-red'}">
                    {'● CONNECTED' if online else '○ DISCONNECTED'}
                </span>
            </div>
        </div>""", unsafe_allow_html=True)

        st.markdown('<div class="sv-section-label" style="margin-top:16px;">MODEL ROUTING</div>', unsafe_allow_html=True)
        route_html = '<div class="sv-panel">'
        for task, model in MODELS.items():
            route_html += f"""
            <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #E0D8C8;font-size:12px;">
                <span style="color:#9A8B6E;text-transform:uppercase;letter-spacing:1px;">{task}</span>
                <span style="color:#8B6914;font-family:monospace;">{model}</span>
            </div>"""
        route_html += f"""
            <div style="display:flex;justify-content:space-between;padding:8px 0;font-size:12px;">
                <span style="color:#9A8B6E;text-transform:uppercase;letter-spacing:1px;">embeddings</span>
                <span style="color:#8B6914;font-family:monospace;">{EMBED_MODEL}</span>
            </div>
        </div>"""
        st.markdown(route_html, unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="sv-section-label">STORAGE LOCATIONS</div>', unsafe_allow_html=True)
        paths = {
            "Uploads":       PROJECT_ROOT / "uploads",
            "Outputs":       PROJECT_ROOT / "outputs",
            "Knowledge Base":PROJECT_ROOT / "knowledge_base",
            "Logs":          PROJECT_ROOT / "logs",
            "Models":        PROJECT_ROOT / "models",
        }
        path_html = '<div class="sv-panel">'
        for label, path in paths.items():
            exists = path.exists()
            badge = '<span class="sv-badge sv-badge-green">EXISTS</span>' if exists else '<span class="sv-badge sv-badge-amber">MISSING</span>'
            path_html += f"""
            <div style="padding:8px 0;border-bottom:1px solid #E0D8C8;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="font-size:12px;color:#3D3520;">{label}</span>{badge}
                </div>
                <div style="font-size:10px;color:#9A8B6E;font-family:monospace;margin-top:3px;">{path}</div>
            </div>"""
        path_html += "</div>"
        st.markdown(path_html, unsafe_allow_html=True)

        st.markdown('<div class="sv-section-label" style="margin-top:16px;">EXECUTION LIMITS</div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="sv-panel">
            <div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #E0D8C8;font-size:12px;">
                <span style="color:#9A8B6E;">Max upload size</span>
                <span style="color:#1A1A2E;">50 MB</span>
            </div>
            <div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #E0D8C8;font-size:12px;">
                <span style="color:#9A8B6E;">Model request timeout</span>
                <span style="color:#1A1A2E;">300 seconds</span>
            </div>
            <div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #E0D8C8;font-size:12px;">
                <span style="color:#9A8B6E;">Ollama health timeout</span>
                <span style="color:#1A1A2E;">3 seconds</span>
            </div>
            <div style="display:flex;justify-content:space-between;padding:7px 0;font-size:12px;">
                <span style="color:#9A8B6E;">Internet probe timeout</span>
                <span style="color:#1A1A2E;">2 seconds per target</span>
            </div>
        </div>""", unsafe_allow_html=True)

    log_event("settings", "page_viewed")


# ══════════════════════════════════════════════════════════════════════════════
# FOOTER
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("---")
st.markdown("""
<div style="text-align:center;color:#E0D8C8;font-size:11px;letter-spacing:1px;padding:8px 0;">
    SOVEREIGN AI &nbsp;·&nbsp; LOCAL-FIRST INDUSTRIAL INTELLIGENCE &nbsp;·&nbsp; ON-PREMISE WORKBENCH &nbsp;·&nbsp; v1.0
</div>
""", unsafe_allow_html=True)


