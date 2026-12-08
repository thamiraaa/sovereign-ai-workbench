"""
SOVEREIGN AI — Design System v5 (Warm Cream & Metallic Gold Executive Theme)
Inspired by the INNOVEX '26 aesthetic:
warm ivory-cream canvas (#FAF6EE), crisp white elevated cards,
metallic amber-gold (#D69E2E -> #B87D14) gradients, and deep espresso ink (#1F1A14).
100% offline — zero external CDNs.
"""

SOVEREIGN_CSS = """
<style>
/* ── Fonts & reset ───────────────────────────────────────────────────────── */
html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Segoe UI', 'Inter', system-ui, -apple-system, sans-serif;
    font-size: 14px;
    color: #1F1A14;
}
footer { visibility: hidden; }

/* ── App Shell & Header (generous top padding so nothing is clipped) ─────── */
.stApp {
    background: #FAF6EE;
    color: #1F1A14;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    border-bottom: none !important;
}
.block-container {
    padding: 3.3rem 2.4rem 3rem 2.4rem !important;
    max-width: 1560px;
    background: transparent;
}
a { color: #B87D14; text-decoration: none; }
hr { border: none; border-top: 1px solid #E9DEC7; margin: 1.4rem 0; }

/* ── Sidebar (clean warm ivory rail) ─────────────────────────────────────── */
section[data-testid="stSidebar"] {
    background: #FFFDF9;
    border-right: 1px solid #EAE0CC;
    min-width: 246px;
}
section[data-testid="stSidebar"] * { color: #2A2218 !important; }
section[data-testid="stSidebar"] .stRadio label {
    padding: 8px 12px;
    border-radius: 10px;
    cursor: pointer;
    transition: all 0.16s ease;
    color: #5C4F3D !important;
    font-weight: 500;
}
section[data-testid="stSidebar"] .stRadio label:hover {
    background: #FBF1DB;
    color: #8C5C08 !important;
}
section[data-testid="stSidebar"] .stRadio label[data-baseweb="radio"] div:first-child {
    border-color: #C98E1E !important;
}

/* ── Brand ───────────────────────────────────────────────────────────────── */
.sv-brand {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: 0.8px;
    color: #1F1A14;
    display: flex;
    align-items: center;
    gap: 8px;
}
.sv-brand-sub {
    font-size: 9.5px;
    color: #8C7D65;
    letter-spacing: 2px;
    margin-top: 4px;
    font-weight: 700;
    text-transform: uppercase;
}
.sv-brand-gold {
    display: inline-block;
    background: linear-gradient(135deg, #D69E2E 0%, #9E680B 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    font-weight: 900;
}
.sv-brand-divider {
    border-top: 1px solid #EAE0CC;
    margin: 14px 0;
}

/* ── Top Announcement Ribbon & Welcome Hero ──────────────────────────────── */
.sv-editorial-ribbon {
    background: linear-gradient(90deg, #F6E6BF 0%, #EED59D 50%, #F6E6BF 100%);
    color: #523606;
    text-align: center;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.4px;
    padding: 8px 16px;
    border-radius: 12px;
    border: 1px solid #E4CA92;
}
.sv-editorial-hero {
    background:
        radial-gradient(circle at 88% 45%, rgba(214, 158, 46, 0.22) 0%, transparent 45%),
        linear-gradient(120deg, #FFFFFF 0%, #FDF8EB 60%, #F8EBD0 100%);
    color: #1F1A14;
    border: 1px solid #E9DEC7;
    border-radius: 18px;
    padding: 26px 34px 30px 34px;
    margin-bottom: 18px;
    box-shadow: 0 8px 28px rgba(120, 88, 28, 0.07);
}
.sv-editorial-nav {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 16px;
    border-bottom: 1px solid #EFE4CC;
    margin-bottom: 22px;
    flex-wrap: wrap;
    gap: 12px;
}
.sv-editorial-mono {
    font-weight: 800;
    font-size: 18px;
    letter-spacing: 1px;
    color: #9E680B;
}
.sv-editorial-links {
    display: flex;
    gap: 20px;
    flex-wrap: wrap;
    font-size: 10px;
    letter-spacing: 1.8px;
    text-transform: uppercase;
    color: #7D705C;
    font-weight: 700;
}
.sv-editorial-title {
    font-size: 36px;
    font-weight: 800;
    line-height: 1.18;
    letter-spacing: -0.6px;
    color: #1F1A14;
    margin: 0 0 10px 0;
}
.sv-editorial-sub {
    font-size: 14px;
    color: #6B5E4B;
    max-width: 720px;
    margin: 0 0 6px 0;
    line-height: 1.6;
}

/* ── Page Header & Secondary Heroes ──────────────────────────────────────── */
.sv-page-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 0 14px 0;
    border-bottom: 1px solid #E9DEC7;
    margin-bottom: 18px;
    flex-wrap: wrap;
    gap: 12px;
}
.sv-page-title {
    font-size: 26px;
    font-weight: 800;
    color: #1F1A14;
    letter-spacing: -0.4px;
    margin: 0;
}
.sv-breadcrumb {
    font-size: 10.5px;
    color: #B87D14;
    letter-spacing: 1.8px;
    font-weight: 700;
    margin-bottom: 4px;
    text-transform: uppercase;
}
.sv-hero {
    background: linear-gradient(125deg, #FFFFFF 0%, #FDF8EB 65%, #F8ECD2 100%);
    border: 1px solid #E9DEC7;
    border-radius: 18px;
    padding: 24px 28px;
    margin-bottom: 20px;
    position: relative;
    overflow: hidden;
    box-shadow: 0 8px 26px rgba(120, 88, 28, 0.06);
}
.sv-hero::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, #D69E2E 0%, #E8BA54 55%, #D69E2E 100%);
}
.sv-hero-label {
    font-size: 10px;
    color: #B87D14;
    letter-spacing: 2px;
    font-weight: 800;
    margin-bottom: 8px;
    text-transform: uppercase;
}
.sv-hero-title {
    font-size: 28px;
    font-weight: 800;
    color: #1F1A14;
    letter-spacing: -0.4px;
    margin: 0 0 8px 0;
    line-height: 1.2;
}
.sv-hero-title span { color: #B87D14; }
.sv-hero-sub {
    font-size: 13.5px;
    color: #6B5E4B;
    margin: 0;
    max-width: 760px;
    line-height: 1.55;
}

/* ── Warm White Cards & Subcards ─────────────────────────────────────────── */
.sv-bento, .sv-panel {
    background: #FFFFFF;
    border: 1px solid #E9DEC7;
    border-radius: 16px;
    padding: 20px 22px;
    margin-bottom: 16px;
    box-shadow: 0 6px 22px rgba(95, 70, 25, 0.05);
}
.sv-panel-title {
    font-size: 17px;
    font-weight: 700;
    color: #1F1A14;
    margin-bottom: 4px;
}
.sv-panel-sub {
    font-size: 12px;
    color: #7D705C;
    margin-bottom: 14px;
}

.sv-subcard {
    background: #FBF7EE;
    border: 1px solid #EDE2CB;
    border-radius: 12px;
    padding: 13px 15px;
    margin-bottom: 10px;
    transition: border-color 0.18s ease, background 0.18s ease;
}
.sv-subcard:hover {
    background: #F9F1DF;
    border-color: #DEC389;
}
.sv-subcard-title {
    font-size: 13.5px;
    font-weight: 700;
    color: #1F1A14;
    margin-bottom: 3px;
}
.sv-subcard-desc {
    font-size: 12px;
    color: #6E614E;
    line-height: 1.45;
}

/* ── Metric cards ────────────────────────────────────────────────────────── */
.sv-metric {
    background: #FFFFFF;
    border: 1px solid #E9DEC7;
    border-radius: 16px;
    padding: 18px 20px;
    position: relative;
    overflow: hidden;
    box-shadow: 0 6px 20px rgba(95, 70, 25, 0.05);
}
.sv-metric::after {
    content: '';
    position: absolute;
    bottom: 0; left: 0; right: 0;
    height: 3px;
    background: #E9DEC7;
}
.sv-metric-online::after  { background: #2E8B57; }
.sv-metric-offline::after { background: #C0392B; }
.sv-metric-warn::after    { background: #D69E2E; }
.sv-metric-info::after    { background: linear-gradient(90deg, #D69E2E, #B87D14); }
.sv-metric-label {
    font-size: 10px;
    color: #8C7D65;
    letter-spacing: 1.6px;
    font-weight: 700;
    margin-bottom: 8px;
    text-transform: uppercase;
}
.sv-metric-value {
    font-size: 24px;
    font-weight: 800;
    color: #1F1A14;
    margin-bottom: 4px;
}
.sv-metric-value.online  { color: #1F7A4D; }
.sv-metric-value.offline { color: #B91C1C; }
.sv-metric-value.warn    { color: #B87D14; }
.sv-metric-value.info    { color: #9E680B; }
.sv-metric-note { font-size: 11px; color: #8C7D65; }

/* ── Progress Bars & Track Sliders ───────────────────────────────────────── */
.sv-prog-track {
    width: 100%;
    height: 12px;
    background: #F2E9D5;
    border: 1px solid #E7D9BA;
    border-radius: 999px;
    overflow: hidden;
    margin-top: 8px;
}
.sv-prog-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #E2AE3F 0%, #B87D14 100%);
}
.sv-score-row {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 14px;
    background: #FBF7EE;
    border: 1px solid #EDE2CB;
    border-radius: 12px;
    margin-bottom: 9px;
}
.sv-score-avatar {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: linear-gradient(135deg, #DFA837, #B87D14);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}
.sv-track-bar {
    position: relative;
    width: 100%;
    height: 6px;
    background: #EDE2CB;
    border-radius: 999px;
    margin-top: 7px;
}
.sv-track-fill {
    height: 100%;
    background: linear-gradient(90deg, #DFA837, #B87D14);
    border-radius: 999px;
}
.sv-track-dot {
    position: absolute;
    top: -4px;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: #B87D14;
    border: 2.5px solid #FFFFFF;
    box-shadow: 0 2px 6px rgba(158, 104, 11, 0.35);
    transform: translateX(-50%);
}

/* ── Model cards ─────────────────────────────────────────────────────────── */
.sv-model-card {
    background: #FBF7EE;
    border: 1px solid #EDE2CB;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 10px;
}
.sv-model-name { font-size: 14px; font-weight: 700; color: #9E680B; margin-bottom: 4px; }
.sv-model-meta { font-size: 11px; color: #7D705C; }

/* ── Badges ──────────────────────────────────────────────────────────────── */
.sv-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.6px;
    text-transform: uppercase;
}
.sv-badge-green  { background: #E9F7EF; color: #1F7A4D; border: 1px solid #A9DFBF; }
.sv-badge-red    { background: #FDEDEC; color: #B91C1C; border: 1px solid #F5B7B1; }
.sv-badge-amber  { background: #FDF3DC; color: #9E680B; border: 1px solid #EAD092; }
.sv-badge-blue   { background: #FDF4DE; color: #9E680B; border: 1px solid #E5C882; }
.sv-badge-gold   { background: #FBF0D4; color: #8C5C08; border: 1px solid #E2C37B; }
.sv-badge-purple { background: #F4ECF7; color: #6C3483; border: 1px solid #D7BDE2; }
.sv-badge-dark   { background: #2D2419; color: #F7E8C8; border: 1px solid #2D2419; }

/* ── Capability & Activity rows ──────────────────────────────────────────── */
.sv-cap-item {
    display: flex; align-items: center; gap: 10px;
    padding: 9px 0; border-bottom: 1px solid #F0E7D4;
    font-size: 13px; color: #2D2419;
}
.sv-cap-item:last-child { border-bottom: none; }
.sv-cap-dot-on  { width: 8px; height: 8px; border-radius: 50%; background: #1F7A4D; flex-shrink: 0; }
.sv-cap-dot-off { width: 8px; height: 8px; border-radius: 50%; background: #D1C7B5; flex-shrink: 0; }

.sv-activity-row {
    display: flex; align-items: center; gap: 12px;
    padding: 9px 0; border-bottom: 1px solid #F0E7D4; font-size: 12px;
}
.sv-activity-row:last-child { border-bottom: none; }
.sv-activity-time { color: #8C7D65; font-size: 11px; min-width: 136px; font-family: monospace; }
.sv-activity-cat  { color: #9E680B; min-width: 118px; font-weight: 700; }
.sv-activity-act  { color: #2D2419; flex: 1; }
.sv-activity-ok   { color: #1F7A4D; font-size: 10px; font-weight: 700; }
.sv-activity-err  { color: #B91C1C; font-size: 10px; font-weight: 700; }

/* ── Chat messages ───────────────────────────────────────────────────────── */
div[data-testid="stChatMessage"] {
    background: #FFFFFF;
    border: 1px solid #E9DEC7;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
    color: #1F1A14;
    box-shadow: 0 4px 14px rgba(95, 70, 25, 0.04);
}
div[data-testid="stChatInput"] textarea {
    background: #FFFFFF !important;
    color: #1F1A14 !important;
    border: 1px solid #DEC99E !important;
}

/* ── Inputs ──────────────────────────────────────────────────────────────── */
.stTextInput input, .stTextArea textarea, .stNumberInput input {
    background: #FFFFFF !important;
    color: #1F1A14 !important;
    border: 1px solid #DFD2B8 !important;
    border-radius: 10px !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #C98E1E !important;
    box-shadow: 0 0 0 2px rgba(201, 142, 30, 0.16) !important;
}
div[data-testid="stFileUploader"] {
    background: #FFFDF7;
    border: 1.5px dashed #D69E2E;
    border-radius: 14px;
    padding: 18px;
}
div[data-testid="stSelectbox"] > div > div {
    background: #FFFFFF !important;
    border: 1px solid #DFD2B8 !important;
    border-radius: 10px !important;
    color: #1F1A14 !important;
}

/* ── Buttons (Metallic Gold Primary / Warm Ivory Secondary) ──────────────── */
.stButton > button, .stFormSubmitButton > button {
    border-radius: 10px !important;
    font-weight: 700 !important;
    padding: 9px 18px !important;
    font-size: 12.5px !important;
    letter-spacing: 0.2px !important;
    transition: all 0.16s ease !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: linear-gradient(90deg, #E2AC3B 0%, #B87D14 100%) !important;
    color: #1F1609 !important;
    border: 1px solid #C98E1E !important;
    box-shadow: 0 4px 14px rgba(184, 125, 20, 0.24) !important;
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
    background: linear-gradient(90deg, #E8B84E 0%, #C5881A 100%) !important;
    color: #140E05 !important;
    box-shadow: 0 6px 18px rgba(184, 125, 20, 0.32) !important;
}
.stButton > button[kind="secondary"], .stFormSubmitButton > button[kind="secondary"] {
    background: #FFFFFF !important;
    color: #3D3224 !important;
    border: 1px solid #E5D7BA !important;
}
.stButton > button[kind="secondary"]:hover, .stFormSubmitButton > button[kind="secondary"]:hover {
    background: #FBF2DD !important;
    border-color: #C98E1E !important;
    color: #1F1A14 !important;
}

/* ── Streamlit component overrides ──────────────────────────────────────── */
.stAlert { border-radius: 12px; }
div[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #E9DEC7;
    border-radius: 14px;
    padding: 15px;
    box-shadow: 0 4px 14px rgba(95, 70, 25, 0.04);
}
div[data-testid="stMetricValue"] {
    color: #9E680B !important;
    font-weight: 800 !important;
}
div[data-testid="stMetricLabel"] {
    color: #7D705C !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    text-transform: uppercase;
    letter-spacing: 0.8px;
}
.stDataFrame {
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid #E9DEC7;
}
.stExpander {
    background: #FFFFFF !important;
    border: 1px solid #E9DEC7 !important;
    border-radius: 12px !important;
}
div[data-testid="stSelectbox"] label,
div[data-testid="stTextInput"] label,
div[data-testid="stTextArea"] label,
div[data-testid="stCheckbox"] label,
.stMarkdown, p, li {
    color: #2D2419;
}
div[data-testid="stTabs"] [role="tab"] {
    color: #7D705C !important;
    font-weight: 600 !important;
}
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: #9E680B !important;
    border-bottom-color: #C98E1E !important;
}

/* ── Sidebar nav label & system health ───────────────────────────────────── */
.sv-nav-label {
    font-size: 10px;
    color: #8C7D65;
    letter-spacing: 1.6px;
    font-weight: 700;
    margin: 10px 0 6px 0;
    text-transform: uppercase;
}
.sv-sys-health {
    background: #FBF7EE;
    border: 1px solid #EDE2CB;
    border-radius: 12px;
    padding: 12px 14px;
    margin-top: 8px;
}
.sv-sys-row {
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 0; font-size: 11.5px;
}
.sv-sys-key  { color: #7D705C; }
.sv-sys-val-on   { color: #1F7A4D; font-weight: 700; }
.sv-sys-val-off  { color: #B91C1C; font-weight: 700; }
.sv-sys-val-warn { color: #B87D14; font-weight: 700; }

/* ── Pipeline steps ──────────────────────────────────────────────────────── */
.sv-pipeline { display: flex; flex-direction: column; gap: 0; }
.sv-step {
    display: flex; align-items: flex-start; gap: 14px;
    padding: 10px 0; border-bottom: 1px solid #F0E7D4;
}
.sv-step:last-child { border-bottom: none; }
.sv-step-num {
    width: 28px; height: 28px; border-radius: 50%;
    background: #FDF3DC;
    border: 1px solid #D69E2E;
    display: flex; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 800; color: #9E680B; flex-shrink: 0;
}
.sv-step-done { background: #E9F7EF; border-color: #2E8B57; color: #1F7A4D; }
.sv-step-content { flex: 1; }
.sv-step-title { font-size: 13px; font-weight: 700; color: #1F1A14; }
.sv-step-desc  { font-size: 11.5px; color: #7D705C; margin-top: 2px; }

/* ── Section label ───────────────────────────────────────────────────────── */
.sv-section-label {
    font-size: 10.5px; color: #8C5C08; letter-spacing: 1.8px;
    font-weight: 700; margin-bottom: 12px; margin-top: 6px;
    text-transform: uppercase;
}

/* ── Info / warning boxes ────────────────────────────────────────────────── */
.sv-info-box {
    background: #FFFDF7; border: 1px solid #EDE2CB;
    border-left: 3px solid #D69E2E; border-radius: 10px;
    padding: 12px 16px; font-size: 12.5px; color: #3D3224;
}
.sv-warn-box {
    background: #FDF3DC; border: 1px solid #EAD092;
    border-left: 3px solid #C98E1E; border-radius: 10px;
    padding: 12px 16px; font-size: 12.5px; color: #6B4706;
}

/* ── Progress & spinner ──────────────────────────────────────────────────── */
.stProgress > div > div { background: linear-gradient(90deg, #E2AE3F, #B87D14) !important; }
.stSpinner > div { border-top-color: #C98E1E !important; }
.stSlider [data-baseweb="slider"] div[role="slider"] {
    background: #C98E1E !important; border-color: #C98E1E !important;
}
.stSlider [data-baseweb="slider"] div[data-testid="stSliderTrackFill"] {
    background: #C98E1E !important;
}

/* ── Scrollbars ──────────────────────────────────────────────────────────── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: #F2E9D5; border-radius: 3px; }
::-webkit-scrollbar-thumb { background: #C9A65E; border-radius: 3px; }
</style>
"""


def inject_css():
    import streamlit as st
    st.markdown(SOVEREIGN_CSS, unsafe_allow_html=True)
