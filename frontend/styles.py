"""
SOVEREIGN AI — Design System  v2  (INNOVEX-inspired theme)
Warm cream background · Muted gold accents · Clean sans-serif typography.
Single source of truth. Call inject_css() once from app.py.
No CDN, no Google Fonts — system fonts only.
"""

SOVEREIGN_CSS = """
<style>
/* ── Fonts & reset ───────────────────────────────────────────────────────── */
html, body, [class*="css"] {
    font-family: 'Segoe UI', 'Inter', system-ui, -apple-system, sans-serif;
    font-size: 14px;
}
footer { visibility: hidden; }

/* ── Page / app shell ────────────────────────────────────────────────────── */
.stApp {
    background: #F5F0E8;
    color: #1A1A2E;
}
header[data-testid="stHeader"] {
    background: #F5F0E8;
    border-bottom: 1px solid #E0D8C8;
}
.block-container {
    padding: 1.5rem 2.5rem 3rem 2.5rem;
    max-width: 1600px;
    background: #F5F0E8;
}
a { color: #B8860B; text-decoration: none; }
hr { border: none; border-top: 1px solid #E0D8C8; margin: 1.5rem 0; }

/* ── Sidebar ─────────────────────────────────────────────────────────────── */
section[data-testid="stSidebar"] {
    background: #FDFAF4;
    border-right: 1px solid #E0D8C8;
    min-width: 240px;
}
section[data-testid="stSidebar"] * { color: #3D3520 !important; }
section[data-testid="stSidebar"] .stRadio label {
    padding: 7px 12px;
    border-radius: 8px;
    cursor: pointer;
    transition: background 0.15s;
    color: #3D3520 !important;
}
section[data-testid="stSidebar"] .stRadio label:hover {
    background: #EFE8D8;
}
/* Active nav item */
section[data-testid="stSidebar"] .stRadio label[data-baseweb="radio"] div:first-child {
    border-color: #C9A227 !important;
}

/* ── Brand ───────────────────────────────────────────────────────────────── */
.sv-brand {
    font-size: 20px; font-weight: 800; letter-spacing: 2.5px;
    color: #1A1A2E;
}
.sv-brand-sub {
    font-size: 9px; color: #9A8B6E; letter-spacing: 2.5px;
    margin-top: 3px; font-weight: 600;
}
.sv-brand-gold {
    display: inline-block;
    background: linear-gradient(135deg, #C9A227, #E8C84A, #C9A227);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    font-weight: 900;
}
.sv-brand-divider {
    border-top: 1px solid #E0D8C8; margin: 14px 0;
}

/* ── Page header ─────────────────────────────────────────────────────────── */
.sv-page-header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 14px 0 18px 0;
    border-bottom: 1px solid #E0D8C8;
    margin-bottom: 24px;
}
.sv-page-title {
    font-size: 26px; font-weight: 800; color: #1A1A2E; margin: 0;
}
.sv-breadcrumb {
    font-size: 11px; color: #9A8B6E; letter-spacing: 1.5px;
    font-weight: 600; margin-bottom: 4px;
}
.sv-exec-badge {
    background: #FDFAF4; border: 1px solid #C9A227; border-radius: 20px;
    padding: 5px 14px; font-size: 11px; color: #8B6914;
    font-weight: 700; letter-spacing: 1px;
}

/* ── Hero banner ─────────────────────────────────────────────────────────── */
.sv-hero {
    background: linear-gradient(135deg, #FFFBF0 0%, #FFF8E8 60%, #FFFBF0 100%);
    border: 1px solid #E0D8C8;
    border-radius: 16px;
    padding: 36px 40px;
    margin-bottom: 24px;
    position: relative; overflow: hidden;
}
.sv-hero::before {
    content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, #C9A227, #E8C84A, #C9A227);
}
.sv-hero-label {
    font-size: 10px; color: #9A8B6E; letter-spacing: 3px;
    font-weight: 700; margin-bottom: 10px;
}
.sv-hero-title {
    font-size: 34px; font-weight: 800; color: #1A1A2E;
    margin: 0 0 8px 0; line-height: 1.2;
}
.sv-hero-title span { color: #B8860B; }
.sv-hero-sub { font-size: 14px; color: #6B5E45; margin: 0; max-width: 620px; }

/* ── Metric cards ────────────────────────────────────────────────────────── */
.sv-metric {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 14px; padding: 20px 22px;
    position: relative; overflow: hidden;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04);
}
.sv-metric::after {
    content: ''; position: absolute; bottom: 0; left: 0; right: 0; height: 3px;
    background: #E0D8C8;
}
.sv-metric-online::after  { background: #4CAF7D; }
.sv-metric-offline::after { background: #E05C6A; }
.sv-metric-warn::after    { background: #E8A020; }
.sv-metric-info::after    { background: #C9A227; }
.sv-metric-label {
    font-size: 10px; color: #9A8B6E; letter-spacing: 2px;
    font-weight: 600; margin-bottom: 10px;
}
.sv-metric-value {
    font-size: 26px; font-weight: 800; color: #1A1A2E; margin-bottom: 4px;
}
.sv-metric-value.online  { color: #2E7D52; }
.sv-metric-value.offline { color: #C0392B; }
.sv-metric-value.warn    { color: #9B6400; }
.sv-metric-value.info    { color: #8B6914; }
.sv-metric-note { font-size: 11px; color: #9A8B6E; }

/* ── Panels ──────────────────────────────────────────────────────────────── */
.sv-panel {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 14px; padding: 22px 24px; margin-bottom: 16px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04);
}
.sv-panel-title { font-size: 15px; font-weight: 700; color: #1A1A2E; margin-bottom: 14px; }
.sv-panel-sub   { font-size: 12px; color: #9A8B6E; margin-bottom: 14px; }

/* ── Model cards ─────────────────────────────────────────────────────────── */
.sv-model-card {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 10px; padding: 16px 18px; margin-bottom: 10px;
}
.sv-model-name { font-size: 14px; font-weight: 700; color: #8B6914; margin-bottom: 4px; }
.sv-model-meta { font-size: 11px; color: #9A8B6E; }

/* ── Badges ──────────────────────────────────────────────────────────────── */
.sv-badge {
    display: inline-block; padding: 3px 10px; border-radius: 20px;
    font-size: 10px; font-weight: 700; letter-spacing: 0.8px;
}
.sv-badge-green  { background: #E6F4EC; color: #2E7D52; border: 1px solid #A8D5B8; }
.sv-badge-red    { background: #FBE8E8; color: #C0392B; border: 1px solid #EAA0A0; }
.sv-badge-amber  { background: #FBF3E0; color: #9B6400; border: 1px solid #E0C070; }
.sv-badge-blue   { background: #E8F4FB; color: #1565C0; border: 1px solid #90C0E0; }
.sv-badge-gold   { background: #FBF3D8; color: #7A5900; border: 1px solid #C9A227; }
.sv-badge-purple { background: #EDE8F8; color: #4A3080; border: 1px solid #9B80D0; }

/* ── Capability list ─────────────────────────────────────────────────────── */
.sv-cap-item {
    display: flex; align-items: center; gap: 10px;
    padding: 8px 0; border-bottom: 1px solid #EEE8D8;
    font-size: 13px; color: #3D3520;
}
.sv-cap-item:last-child { border-bottom: none; }
.sv-cap-dot-on  { width: 7px; height: 7px; border-radius: 50%; background: #4CAF7D; flex-shrink: 0; }
.sv-cap-dot-off { width: 7px; height: 7px; border-radius: 50%; background: #CCC5B5; flex-shrink: 0; }

/* ── Activity row ────────────────────────────────────────────────────────── */
.sv-activity-row {
    display: flex; align-items: center; gap: 12px;
    padding: 9px 0; border-bottom: 1px solid #EEE8D8; font-size: 12px;
}
.sv-activity-row:last-child { border-bottom: none; }
.sv-activity-time { color: #9A8B6E; font-size: 11px; min-width: 140px; font-family: monospace; }
.sv-activity-cat  { color: #8B6914; min-width: 120px; font-weight: 600; }
.sv-activity-act  { color: #3D3520; flex: 1; }
.sv-activity-ok   { color: #2E7D52; font-size: 10px; font-weight: 700; }
.sv-activity-err  { color: #C0392B; font-size: 10px; font-weight: 700; }

/* ── Chat messages ───────────────────────────────────────────────────────── */
div[data-testid="stChatMessage"] {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 12px; padding: 14px; margin-bottom: 10px;
}

/* ── Inputs ──────────────────────────────────────────────────────────────── */
.stTextInput input, .stTextArea textarea {
    background: #FFFFFF !important; color: #1A1A2E !important;
    border: 1px solid #D0C8B0 !important; border-radius: 8px !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #C9A227 !important;
    box-shadow: 0 0 0 2px rgba(201,162,39,0.15) !important;
}
div[data-testid="stFileUploader"] {
    background: #FFFBF0; border: 2px dashed #C9A227;
    border-radius: 12px; padding: 20px;
}
div[data-testid="stSelectbox"] > div > div {
    background: #FFFFFF !important; border: 1px solid #D0C8B0 !important;
    border-radius: 8px !important; color: #1A1A2E !important;
}

/* ── Buttons ─────────────────────────────────────────────────────────────── */
.stButton > button {
    background: #C9A227;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    font-weight: 700;
    padding: 9px 22px;
    font-size: 13px;
    letter-spacing: 0.3px;
    transition: all 0.15s;
    box-shadow: 0 2px 6px rgba(201,162,39,0.30);
}
.stButton > button:hover {
    background: #A8820F;
    box-shadow: 0 4px 12px rgba(201,162,39,0.40);
    color: #FFFFFF;
}

/* ── Streamlit component overrides ──────────────────────────────────────── */
.stAlert { border-radius: 10px; }
div[data-testid="stMetric"] {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 12px; padding: 14px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.04);
}
div[data-testid="stMetricValue"] { color: #8B6914 !important; font-weight: 800 !important; }
div[data-testid="stMetricLabel"] { color: #9A8B6E !important; font-size: 11px !important; }
.stDataFrame { border-radius: 10px; overflow: hidden; }
.stExpander {
    background: #FFFFFF; border: 1px solid #E0D8C8;
    border-radius: 12px; overflow: hidden;
}
div[data-testid="stSelectbox"] label,
div[data-testid="stTextInput"] label,
div[data-testid="stTextArea"] label { color: #6B5E45 !important; font-size: 12px !important; }
div[data-testid="stTabs"] [role="tab"] {
    color: #9A8B6E !important; font-weight: 600 !important;
}
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: #8B6914 !important;
    border-bottom-color: #C9A227 !important;
}

/* ── Sidebar nav label ───────────────────────────────────────────────────── */
.sv-nav-label {
    font-size: 9px; color: #9A8B6E; letter-spacing: 2px;
    font-weight: 700; margin: 12px 0 6px 0;
}
.sv-sys-health {
    background: #F5F0E8; border: 1px solid #E0D8C8;
    border-radius: 10px; padding: 12px; margin-top: 8px;
}
.sv-sys-row {
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 0; font-size: 11px;
}
.sv-sys-key  { color: #9A8B6E; }
.sv-sys-val-on   { color: #2E7D52; font-weight: 700; }
.sv-sys-val-off  { color: #C0392B; font-weight: 700; }
.sv-sys-val-warn { color: #9B6400; font-weight: 700; }

/* ── Pipeline steps ──────────────────────────────────────────────────────── */
.sv-pipeline { display: flex; flex-direction: column; gap: 0; }
.sv-step {
    display: flex; align-items: flex-start; gap: 14px;
    padding: 10px 0; border-bottom: 1px solid #EEE8D8;
}
.sv-step:last-child { border-bottom: none; }
.sv-step-num {
    width: 26px; height: 26px; border-radius: 50%;
    background: #FBF3D8; border: 1px solid #C9A227;
    display: flex; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 700; color: #8B6914; flex-shrink: 0;
}
.sv-step-done { background: #E6F4EC; border-color: #4CAF7D; color: #2E7D52; }
.sv-step-content { flex: 1; }
.sv-step-title { font-size: 13px; font-weight: 600; color: #1A1A2E; }
.sv-step-desc  { font-size: 11px; color: #9A8B6E; margin-top: 2px; }

/* ── Section label ───────────────────────────────────────────────────────── */
.sv-section-label {
    font-size: 10px; color: #9A8B6E; letter-spacing: 2.5px;
    font-weight: 700; margin-bottom: 14px; margin-top: 6px;
}

/* ── Info / warning boxes ────────────────────────────────────────────────── */
.sv-info-box {
    background: #FFFBF0; border: 1px solid #E0D8C8;
    border-left: 4px solid #C9A227; border-radius: 8px;
    padding: 12px 16px; font-size: 12px; color: #6B5E45;
}
.sv-warn-box {
    background: #FBF3E0; border: 1px solid #E0C070;
    border-left: 4px solid #E8A020; border-radius: 8px;
    padding: 12px 16px; font-size: 12px; color: #7A5000;
}

/* ── Progress bar ────────────────────────────────────────────────────────── */
.stProgress > div > div { background: #C9A227 !important; }

/* ── Spinner ─────────────────────────────────────────────────────────────── */
.stSpinner > div { border-top-color: #C9A227 !important; }

/* ── Number / slider inputs ──────────────────────────────────────────────── */
.stNumberInput input {
    background: #FFFFFF !important; border: 1px solid #D0C8B0 !important;
    color: #1A1A2E !important; border-radius: 8px !important;
}
.stSlider [data-baseweb="slider"] div[role="slider"] {
    background: #C9A227 !important; border-color: #C9A227 !important;
}
.stSlider [data-baseweb="slider"] div[data-testid="stSliderTrackFill"] {
    background: #C9A227 !important;
}

/* ── Scrollbars ──────────────────────────────────────────────────────────── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: #EEE8D8; border-radius: 3px; }
::-webkit-scrollbar-thumb { background: #C9A227; border-radius: 3px; }
</style>
"""


def inject_css():
    import streamlit as st
    st.markdown(SOVEREIGN_CSS, unsafe_allow_html=True)
