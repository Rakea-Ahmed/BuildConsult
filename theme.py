"""BuildConsult design system - shared visual language for all portals.

One place defines brand colors, typography, spacing, radii, shadows and
reusable HTML components (badges, hero, empty states, metric cards).
Portals call inject_theme() once via app.py and use the helpers below.

Design direction: "construction clarity" - deep navy structure, safety-amber
accents, warm neutral surfaces. Trustworthy, modern, professional.
"""

import streamlit as st

# ---------------------------------------------------------------------------
# Brand palette
# ---------------------------------------------------------------------------
NAVY_900 = "#19110D"
NAVY_800 = "#522D14"
NAVY_700 = "#595350"
NAVY_100 = "#D0C0B4"
AMBER_500 = "#AE5A3A"
AMBER_400 = "#BD975C"
AMBER_100 = "#D0C0B4"
TEAL = "#595350"
TEAL_SOFT = "#ACA098"
TEAL_BG = "#D0C0B4"
INK_900 = "#19110D"
INK_600 = "#595350"
INK_400 = "#ACA098"
SURFACE = "#F5EFE6"
BG = "#D0C0B4"
LINE = "#ACA098"
GREEN = "#78816A"
GREEN_BG = "#DDE1D7"
RED = "#AE5A3A"
RED_BG = "#F2D8CC"
BLUE = "#522D14"
BLUE_BG = "#D0C0B4"

# Status -> (label color, background) for pills
STATUS_TONES = {
    "draft": (INK_600, "#D0C0B4"),
    "submitted": (BLUE, BLUE_BG),
    "pending_review": (BLUE, BLUE_BG),
    "under_review": (BLUE, BLUE_BG),
    "approved": (GREEN, GREEN_BG),
    "company_assigned": (NAVY_700, NAVY_100),
    "proposals_received": (NAVY_700, NAVY_100),
    "proposals_shared": (NAVY_700, NAVY_100),
    "customer_selected": (AMBER_500, AMBER_100),
    "introduced": (GREEN, GREEN_BG),
    "closed": (INK_600, "#D0C0B4"),
    "rejected": (RED, RED_BG),
}

# ---------------------------------------------------------------------------
# Global CSS
# ---------------------------------------------------------------------------

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bc-navy: #19110D;
    --bc-navy-2: #522D14;
    --bc-amber: #AE5A3A;
    --bc-amber-soft: #BD975C;
    --bc-ink: #19110D;
    --bc-ink-2: #595350;
    --bc-ink-3: #595350;
    --bc-bg: #D0C0B4;
    --bc-surface: #F5EFE6;
    --bc-tint: #D0C0B4;
    --bc-blue-tint: #D0C0B4;
    --bc-sand: #D0C0B4;
    --bc-sage: #DDE1D7;
    --bc-powder: #D0C0B4;
    --bc-terra: #F2D8CC;
    --bc-lavender: #D0C0B4;
    --bc-olive: #DDE1D7;
    --bc-teal: #595350;
    --bc-teal-soft: #ACA098;
    --bc-teal-bg: #D0C0B4;
    --bc-line: #ACA098;
    --bc-radius: 14px;
    --bc-radius-sm: 9px;
    --bc-shadow: 0 1px 2px rgba(25,17,13,.06), 0 4px 16px rgba(25,17,13,.08);
    --bc-shadow-lg: 0 8px 30px rgba(25,17,13,.18);
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif;
}
.stApp {
    background: linear-gradient(180deg, #D0C0B4 0%, #ACA098 100%) !important;
}

/* ---------- Base ---------- */
.main .block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1180px; }
h1 { font-weight: 800; letter-spacing: -0.02em; color: var(--bc-navy); }
h2, h3 { font-weight: 700; letter-spacing: -0.01em; color: var(--bc-navy); }
p, li, .stMarkdown { color: var(--bc-ink-2); font-size: 0.95rem; line-height: 1.55; }

/* ---------- Hero (navy title banner) ---------- */
.bc-hero {
    background: linear-gradient(120deg, #19110D 0%, #522D14 100%);
    border-radius: 20px;
    padding: 30px 34px;
    color: #fff;
    margin-bottom: 1.4rem;
    box-shadow: var(--bc-shadow-lg);
    position: relative;
    overflow: hidden;
}
.bc-hero::after {
    content: "";
    position: absolute; right: -60px; top: -60px;
    width: 260px; height: 260px; border-radius: 50%;
    background: radial-gradient(circle, rgba(174,90,58,.45), transparent 70%);
}
.bc-hero .bc-eyebrow {
    display: inline-block; font-size: .72rem; font-weight: 700;
    letter-spacing: .14em; text-transform: uppercase;
    color: #BD975C; margin-bottom: .7rem;
}
.bc-hero h1 { color: #fff; font-size: 1.7rem; margin: 0 0 .45rem; }
.bc-hero p { color: rgba(255,255,255,.85); font-size: .95rem; max-width: 560px; margin: 0; }
.bc-hero .bc-hero-meta { margin-top: .9rem; font-size: .8rem; color: rgba(255,255,255,.7); }

.bc-hero.bc-landing-hero {
    min-height: 500px;
    padding: 56px 54px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    background-image:
        linear-gradient(90deg, rgba(25,17,13,.96) 0%, rgba(25,17,13,.84) 48%, rgba(25,17,13,.22) 100%),
        url("https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=1800&q=88");
    background-size: cover;
    background-position: center;
}
.bc-landing-hero .bc-eyebrow { color: #BD975C; }
.bc-landing-hero h1 {
    font-size: clamp(2.35rem, 5vw, 4.35rem);
    line-height: 1.04;
    max-width: 850px;
    margin-bottom: .7rem;
}
.bc-landing-hero p {
    font-size: 1.05rem;
    line-height: 1.6;
    max-width: 690px;
}
.bc-landing-hero .bc-hero-meta { color: #F5EFE6; font-size: .84rem; }
@media (max-width: 800px) {
    .bc-hero.bc-landing-hero {
        min-height: 420px;
        padding: 36px 28px;
        background-position: 68% center;
    }
    .bc-landing-hero h1 { font-size: 2.35rem; }
}

/* ---------- Portal picker cards ---------- */
.bc-portal-grid { display: flex; gap: 14px; flex-wrap: wrap; }
.bc-portal-card {
    flex: 1 1 220px; cursor: pointer; text-align: left;
    background: #F5EFE6; border: 1.5px solid var(--bc-line);
    border-radius: var(--bc-radius); padding: 20px;
    transition: all .18s ease; font-family: inherit;
}
.bc-portal-card:nth-child(3n+1) { background: #F5EFE6; }
.bc-portal-card:nth-child(3n+2) { background: #D0C0B4; }
.bc-portal-card:nth-child(3n)   { background: #ACA098; }
.bc-portal-card:hover { border-color: var(--bc-amber); transform: translateY(-2px); box-shadow: var(--bc-shadow); }
.bc-portal-card .bc-pc-icon {
    width: 42px; height: 42px; border-radius: 11px;
    background: var(--bc-navy); color: #fff;
    display: flex; align-items: center; justify-content: center;
    font-size: 1.25rem; margin-bottom: 12px;
}
.bc-portal-card .bc-pc-title { font-weight: 700; color: var(--bc-navy); font-size: 1rem; }
.bc-portal-card .bc-pc-desc { font-size: .82rem; color: var(--bc-ink-2); margin-top: 4px; line-height: 1.45; }

/* ---------- Pills / badges ---------- */
.bc-pill {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 4px 12px; border-radius: 999px;
    font-size: .76rem; font-weight: 600; letter-spacing: .01em;
    white-space: nowrap;
}
.bc-pill::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }

/* ---------- Cards ---------- */
.bc-card {
    background: var(--bc-surface, #FFFDF8); border: 1px solid var(--bc-line);
    border-radius: var(--bc-radius); padding: 20px 22px;
    box-shadow: var(--bc-shadow); margin-bottom: 14px;
}
.bc-card h4 { margin: 0 0 4px; color: var(--bc-navy); font-size: 1.02rem; }
.bc-card .bc-card-sub { font-size: .82rem; color: var(--bc-ink-3); margin-bottom: 10px; }

/* ---------- Metric cards ---------- */
.bc-metric-grid { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 1.2rem; }
.bc-metric {
    flex: 1 1 160px; background: var(--bc-surface); border: 1px solid var(--bc-line);
    border-radius: var(--bc-radius); padding: 18px 20px; box-shadow: var(--bc-shadow);
}
.bc-metric .bc-m-value { font-size: 1.9rem; font-weight: 800; color: var(--bc-navy); line-height: 1.1; }
.bc-metric .bc-m-label { font-size: .78rem; font-weight: 600; color: var(--bc-ink-3);
    text-transform: uppercase; letter-spacing: .07em; margin-top: 6px; }

/* ---------- Buttons ---------- */
.stButton > button, .stFormSubmitButton > button {
    border-radius: var(--bc-radius-sm) !important;
    font-weight: 600 !important; font-size: .88rem !important;
    padding: .45rem 1.1rem !important;
    border: 1px solid var(--bc-line) !important;
    background: var(--bc-tint) !important; color: var(--bc-navy) !important;
    transition: all .15s ease !important;
}
.stButton > button span, .stFormSubmitButton > button span,
.stButton > button p, .stFormSubmitButton > button p {
    color: inherit !important;
}
.stButton > button:hover, .stFormSubmitButton > button:hover {
    background: #B7AAA2 !important; border-color: var(--bc-teal) !important; transform: translateY(-1px);
}
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"],
.stFormSubmitButton > button[kind="primary"], .stFormSubmitButton > button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #C76A44, var(--bc-amber)) !important;
    color: #fff !important; border-color: transparent !important;
    box-shadow: 0 2px 10px rgba(174,90,58,.35) !important;
}
.stButton > button[kind="primary"]:hover, .stButton > button[data-testid="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover, .stFormSubmitButton > button[data-testid="stBaseButton-primary"]:hover {
    background: linear-gradient(135deg, #8F452D, #6F351F) !important;
    transform: translateY(-1px);
}
.stButton > button:disabled, .stFormSubmitButton > button:disabled {
    opacity: .55 !important; transform: none !important;
}

/* ---------- Inputs (global, consolidated) ---------- */
.stTextInput > div > div, .stSelectbox > div > div, .stNumberInput > div > div,
.stTextArea > div > div, .stDateInput > div > div {
    border-radius: var(--bc-radius-sm) !important;
    border: 1px solid #595350 !important;
    background: #F5EFE6 !important;
}
.stTextInput input:focus, .stSelectbox input:focus, .stTextArea textarea:focus,
.stNumberInput input:focus, .stDateInput input:focus {
    border-color: var(--bc-amber) !important; box-shadow: 0 0 0 2px rgba(174,90,58,.18) !important;
}
label { font-weight: 600 !important; font-size: .85rem !important; color: var(--bc-ink) !important; }
/* Typed text: dark charcoal on white, every input type */
.stTextInput input, .stTextArea textarea, .stNumberInput input, .stDateInput input,
input[type="text"], input[type="password"], input[type="email"], input[type="number"] {
    background: #F5EFE6 !important;
    color: var(--bc-ink) !important;
    caret-color: var(--bc-amber) !important;
}
.stTextInput input::placeholder, .stTextArea textarea::placeholder,
.stNumberInput input::placeholder {
    color: var(--bc-ink-3) !important;
}
input:disabled, textarea:disabled {
    background: var(--bc-tint) !important;
    color: var(--bc-ink-3) !important;
    -webkit-text-fill-color: var(--bc-ink-3) !important;
}
/* Selectbox: white control, readable value + options */
.stSelectbox [data-baseweb="select"] {
    background: #F5EFE6 !important;
}
.stSelectbox [data-baseweb="select"] > div,
.stSelectbox input {
    color: var(--bc-ink) !important;
}
.stSelectbox [data-baseweb="select"] span {
    color: inherit !important;
}
[data-baseweb="menu"] [role="option"],
[data-baseweb="menu"] li {
    color: var(--bc-ink) !important;
}
[data-baseweb="menu"] [role="option"] *,
[data-baseweb="menu"] li * {
    color: inherit !important;
}
[data-baseweb="menu"] [role="option"][aria-selected="true"] {
    background: #D0C0B4 !important;
    color: #19110D !important;
}
[data-baseweb="menu"] [role="option"]:hover {
    background: #E8DCCB !important;
    color: #19110D !important;
}
[data-baseweb="popover"] {
    background: #F5EFE6 !important;
}
/* Bordered panels (project cards, forms) get warm off-white, not plain white */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--bc-surface) !important;
    border-color: var(--bc-line) !important;
}
/* Page titles & section headers: solid navy banner, white text */
[data-testid="stHeading"] {
    margin: 14px 0 20px;
    padding: 14px 20px;
    border-radius: 14px;
    background: #19110D;
    box-shadow: var(--bc-shadow);
}
[data-testid="stHeading"] h1 { font-size: 1.7rem !important; margin: 0 !important; color: #fff !important; }
[data-testid="stHeading"] h2 { font-size: 1.35rem !important; margin: 0 !important; color: #fff !important; }
/* Dataframe text */
[data-testid="stDataFrame"] { color: var(--bc-ink); }

/* ---------- Tabs ---------- */
.stTabs [data-baseweb="tab-list"] {
    gap: 4px; border-bottom: 1px solid var(--bc-line);
    background: var(--bc-tint); border-radius: 12px 12px 0 0; padding: 6px 8px 0;
}
.stTabs [data-baseweb="tab"] {
    padding: 10px 18px !important; font-weight: 600 !important; font-size: .88rem !important;
    color: var(--bc-ink-2) !important; border-radius: 10px 10px 0 0 !important;
}
.stTabs [data-baseweb="tab"] * {
    color: inherit !important;
}
.stTabs [aria-selected="true"] {
    color: var(--bc-navy) !important;
    border-bottom: 2.5px solid var(--bc-amber) !important;
}
.stTabs [aria-selected="true"] * {
    color: var(--bc-navy) !important;
}

/* ---------- Expanders ---------- */
details { border: 1px solid var(--bc-line) !important; border-radius: var(--bc-radius-sm) !important;
    background: var(--bc-surface); margin-bottom: 8px; }
details summary { font-weight: 600; font-size: .88rem; color: var(--bc-navy); padding: 10px 14px; }
details[open] summary { border-bottom: 1px solid var(--bc-line); }

/* ---------- Metrics (native) ---------- */
[data-testid="stMetric"] {
    background: var(--bc-surface); border: 1px solid var(--bc-line); border-radius: var(--bc-radius);
    padding: 14px 18px; box-shadow: var(--bc-shadow);
}
[data-testid="stMetricValue"] { font-weight: 800; color: var(--bc-navy); }
[data-testid="stMetricLabel"] { font-size: .75rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: .06em; color: var(--bc-ink-3); }

/* ---------- Alerts ---------- */
[data-testid="stAlert"] { border-radius: var(--bc-radius-sm) !important; border: none !important; }
.stInfo, .stSuccess, .stWarning, .stError { border-radius: var(--bc-radius-sm) !important; }

/* ---------- Chat ---------- */
/* Streamlit's chat_message component ALWAYS renders an avatar element -
   there is no API to omit it. Hide every avatar variant at render time.
   (Real testids: stChatMessageAvatarUser / Assistant / Custom / Image.) */
[data-testid^="stChatMessageAvatar"] {
    display: none !important;
}
/* Message row: transparent container - spacing only, no card chrome */
[data-testid="stChatMessage"] {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 2px 0 !important;
    margin: 8px 0 !important;
    max-width: none !important;
}
/* Bubble = the message content container. Streamlit exposes the role via
   aria-label ("Chat message from user|assistant") - no labels are rendered. */
[data-testid="stChatMessageContent"] {
    flex: 0 1 auto !important;
    max-width: 78%;
    border-radius: 18px !important;
    padding: 10px 16px !important;
    font-size: .92rem;
    line-height: 1.55;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] {
    margin-left: auto;
    margin-right: 0;
    background: linear-gradient(135deg, #19110D 0%, #522D14 100%) !important;
    color: #fff;
    border-bottom-right-radius: 6px;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] p,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] span,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] strong,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] em,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] li,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] ul,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] ol,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] blockquote,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h1,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h2,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h3,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h4,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h5,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h6 {
    color: #FFFFFF !important;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] a {
    color: #F5D9A7 !important;
    text-decoration-color: #F5D9A7;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from assistant"] {
    margin-right: auto;
    margin-left: 0;
    background: var(--bc-surface) !important;
    border: 1px solid var(--bc-line) !important;
    color: var(--bc-ink);
    border-bottom-left-radius: 6px;
}
/* Readable markdown inside bubbles */
[data-testid="stChatMessageContent"] p,
[data-testid="stChatMessageContent"] li,
[data-testid="stChatMessageContent"] td,
[data-testid="stChatMessageContent"] th {
    color: inherit;
}
[data-testid="stChatMessageContent"] h1,
[data-testid="stChatMessageContent"] h2,
[data-testid="stChatMessageContent"] h3,
[data-testid="stChatMessageContent"] h4,
[data-testid="stChatMessageContent"] h5,
[data-testid="stChatMessageContent"] h6,
[data-testid="stChatMessageContent"] blockquote {
    color: inherit !important;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] a {
    color: #F5D9A7 !important;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from assistant"] a {
    color: #522D14 !important;
    text-decoration-color: #AE5A3A;
}
[data-testid="stChatMessageContent"] code {
    font-size: .85em;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] code,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] pre {
    background: rgba(255, 255, 255, .14) !important;
    color: #fff !important;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from assistant"] code,
[data-testid="stChatMessageContent"][aria-label="Chat message from assistant"] pre {
    background: #D0C0B4 !important;
    color: var(--bc-ink) !important;
}
/* Composer: pill input */
.stChatInput > div {
    border-radius: 999px !important;
    border: 1.5px solid var(--bc-line) !important;
    background: #F5EFE6 !important;
    box-shadow: var(--bc-shadow) !important;
}
/* Guarantee readable text inside the composer (never white-on-white) */
.stChatInput [contenteditable="true"],
.stChatInput textarea,
.stChatInput input {
    color: var(--bc-ink) !important;
    caret-color: var(--bc-ink) !important;
}
.stChatInput [data-testid="stChatInputTextArea"] {
    color: var(--bc-ink) !important;
}
.stChatInput > div:focus-within {
    border-color: var(--bc-amber) !important;
    box-shadow: 0 0 0 3px rgba(174,90,58,.15) !important;
}
/* Chat header strip */
.bc-chat-header {
    display: flex; align-items: center; gap: 12px;
    background: linear-gradient(120deg, #D0C0B4 0%, #ACA098 100%);
    border: 1px solid var(--bc-line);
    border-radius: var(--bc-radius); padding: 16px 22px; margin-bottom: 14px;
    color: var(--bc-ink);
}
.bc-chat-header .bc-ch-avatar {
    width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0;
    background: linear-gradient(135deg, #ACA098, #78816A); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 1.2rem;
}
.bc-chat-header .bc-ch-title { font-weight: 700; font-size: 1rem; color: var(--bc-navy); }
.bc-chat-header .bc-ch-sub { font-size: .78rem; color: var(--bc-ink-2); }

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #19110D 0%, #522D14 100%) !important;
    border-right: 1px solid #522D14;
}
/* Text elements only - NEVER force color on buttons/inputs or their
   labels become invisible. */
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] .stMarkdown,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
    color: #F5EFE6 !important;
}
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 { color: #F5EFE6 !important; }
section[data-testid="stSidebar"] .stRadio label { color: #F5EFE6 !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] { display: none; }
/* Sidebar buttons keep their normal (light) styling */
section[data-testid="stSidebar"] .stButton > button {
    background: #D0C0B4 !important;
    color: #19110D !important;
    border: 1px solid #D0C0B4 !important;
}
section[data-testid="stSidebar"] .stButton > button span {
    color: #19110D !important;
}
section[data-testid="stSidebar"] .stButton > button p {
    color: #19110D !important;
}
section[data-testid="stSidebar"] [data-baseweb="select"] span {
    color: #19110D !important;
}
section[data-testid="stSidebar"] .stButton > button:hover {
    background: #D0C0B4 !important;
    border-color: #AE5A3A !important;
}
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {
    background: #AE5A3A !important;
    color: #fff !important;
    border-color: #AE5A3A !important;
}
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] span {
    color: #fff !important;
}
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] p {
    color: #fff !important;
}

/* ---------- Landing sections ---------- */
.bc-section { margin: 2.6rem 0 1.2rem; }
.bc-section h2 { font-size: 1.45rem; margin-bottom: .4rem; }
.bc-benefit {
    display: flex; gap: 14px; align-items: flex-start;
    background: var(--bc-surface); border: 1px solid var(--bc-line); border-radius: var(--bc-radius);
    padding: 18px; box-shadow: var(--bc-shadow); height: 100%;
}
.bc-benefit-icon {
    width: 40px; height: 40px; border-radius: 11px; flex-shrink: 0;
    background: var(--bc-amber-100, #D0C0B4); display: flex; align-items: center;
    justify-content: center; font-size: 1.15rem;
}
.bc-benefit-title { font-weight: 700; color: var(--bc-navy); font-size: .95rem; }
.bc-benefit-body { font-size: .83rem; color: var(--bc-ink-2); margin-top: 3px; line-height: 1.5; }

/* ---------- Footer ---------- */
.bc-footer {
    margin-top: 3rem; background: var(--bc-sand); color: var(--bc-ink-2);
    border: 1px solid #ACA098; border-radius: 18px; padding: 34px 36px;
    display: flex; flex-wrap: wrap; gap: 34px;
    box-shadow: var(--bc-shadow);
}
.bc-footer-brand { flex: 2 1 280px; }
.bc-footer-logo { font-weight: 800; font-size: 1.2rem; color: var(--bc-navy); letter-spacing: -.01em; }
.bc-footer-brand p { color: var(--bc-ink-2); font-size: .85rem; margin-top: 8px; max-width: 340px; }
.bc-footer-col { display: flex; flex-direction: column; gap: 6px; font-size: .83rem; }
.bc-footer-h { font-weight: 700; color: var(--bc-navy); font-size: .78rem; text-transform: uppercase;
    letter-spacing: .08em; margin-bottom: 4px; }
.bc-footer-col span { color: var(--bc-ink-2); }
.bc-footer-bottom {
    text-align: center; color: var(--bc-ink-2); font-size: .78rem; margin-top: 1.4rem;
}

/* ---------- Hero artwork ---------- */
.bc-hero-art { position: absolute; right: 24px; top: 50%; transform: translateY(-50%);
    opacity: .9; pointer-events: none; }
.bc-hero-art svg { display: block; transform: scale(.8); transform-origin: center; }
@media (max-width: 800px) { .bc-hero-art { display: none; } }

/* ---------- Top navbar (landing) — sticky ---------- */
.bc-navbar {
    position: sticky; top: 0; z-index: 1000;
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; flex-wrap: wrap;
    padding: 10px 18px; margin: -6px -10px 16px;
    background: rgba(208,192,180,.94);
    backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--bc-line);
    border-radius: 0 0 14px 14px;
    box-shadow: 0 2px 12px rgba(25,17,13,.10);
}
.bc-navbar .bc-nav-logo { font-weight: 800; font-size: 1.15rem; color: var(--bc-navy); letter-spacing: -.01em; white-space: nowrap; }
.bc-navbar .bc-nav-logo span { color: #78816A; }
.bc-nav-links { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.bc-nav-link {
    font-size: .88rem; font-weight: 600; color: var(--bc-ink-2);
    padding: 8px 14px; border-radius: 999px; cursor: pointer;
    background: transparent; border: none; font-family: inherit;
    text-decoration: none; display: inline-block;
    transition: all .15s ease;
}
.bc-nav-link:hover { color: #19110D; background: rgba(174,90,58,.12); }
.bc-nav-link.bc-nav-active { color: #fff; background: var(--bc-navy); }
.bc-nav-btn {
    font-size: .88rem; font-weight: 700; color: #fff; text-decoration: none;
    padding: 9px 18px; border-radius: 999px; cursor: pointer;
    background: linear-gradient(135deg, #BD975C, #AE5A3A);
    box-shadow: 0 2px 10px rgba(174,90,58,.35);
    transition: all .15s ease; display: inline-block;
}
.bc-nav-btn:hover { transform: translateY(-1px); box-shadow: 0 4px 14px rgba(174,90,58,.45); }
@media (max-width: 640px) {
    .bc-navbar { padding: 8px 12px; }
    .bc-nav-link { padding: 7px 10px; font-size: .82rem; }
    .bc-nav-btn { padding: 8px 14px; font-size: .82rem; }
}

/* ---------- Auth card ---------- */
.bc-auth-wrap { max-width: 460px; margin: 0 auto; }
.bc-auth-wrap .bc-card, .bc-auth-wrap [data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 18px !important;
    background: linear-gradient(165deg, #F5EFE6 0%, #D0C0B4 100%) !important;
    border-color: #ACA098 !important;
}

/* ---------- Proposal sections ---------- */
.bc-prop-block {
    background: var(--bc-bg); border: 1px solid var(--bc-line);
    border-radius: var(--bc-radius-sm); padding: 12px 14px; margin-top: 10px;
}
.bc-prop-block.bc-prop-inc { background: #DDE1D7; border-color: #78816A; }
.bc-prop-block.bc-prop-exc { background: #F2D8CC; border-color: #AE5A3A; }
.bc-prop-block.bc-prop-note { background: #D0C0B4; border-color: #595350; }
.bc-prop-block .bc-prop-h {
    font-size: .72rem; font-weight: 700; letter-spacing: .08em;
    text-transform: uppercase; color: var(--bc-teal); margin-bottom: 4px;
}
.bc-prop-block.bc-prop-exc .bc-prop-h { color: #95462E; }
.bc-prop-block p { margin: 0; font-size: .88rem; color: var(--bc-ink-2); }

/* ---------- Chat sidebar ---------- */
.bc-chat-history-label {
    font-size: .7rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase;
    color: var(--bc-ink-2); margin: 14px 0 6px;
}
@media (max-width: 900px) {
    .bc-footer { flex-direction: column; }
}

/* ---------- Project card header ---------- */
.bc-proj {
    margin-bottom: 8px; background: var(--bc-surface);
    border: 1px solid var(--bc-line); border-radius: 12px;
    padding: 14px 18px; box-shadow: var(--bc-shadow);
}
.bc-proj-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.bc-proj-id { font-size: .74rem; font-weight: 600; color: var(--bc-ink-3); letter-spacing: .04em; }
.bc-proj-title { font-size: 1.12rem; font-weight: 700; color: var(--bc-navy); margin-top: 2px; }
.bc-proj-meta { font-size: .84rem; color: var(--bc-ink-2); margin-top: 3px; }
.bc-proj-budget { font-size: .92rem; font-weight: 700; color: var(--bc-ink); margin-top: 6px; }

/* ---------- Misc ---------- */
.bc-welcome {
    background: linear-gradient(120deg, #D0C0B4 0%, #ACA098 100%);
    border: 1px solid #ACA098; border-radius: var(--bc-radius);
    padding: 18px 22px; margin-bottom: 14px;
}
.bc-welcome h3 { color: var(--bc-navy) !important; }
.bc-divider { border: none; border-top: 1px solid var(--bc-line); margin: 1.4rem 0; }
.bc-empty {
    text-align: center; padding: 2.4rem 1rem; color: var(--bc-ink-2);
    background: #D0C0B4; border: 1px dashed #595350;
    border-radius: var(--bc-radius);
}
.bc-empty .bc-empty-icon { font-size: 2rem; margin-bottom: .5rem; }
.bc-empty .bc-empty-title { font-weight: 700; color: var(--bc-ink-2); font-size: .98rem; }
.bc-empty .bc-empty-sub { font-size: .85rem; margin-top: 4px; }
.bc-step { display: inline-block; padding: 5px 14px; border-radius: 999px;
    font-size: .78rem; font-weight: 600; margin: 2px 3px 2px 0; }
.bc-step-done { background: var(--bc-navy); color: #fff; }
.bc-step-now { background: #AE5A3A; color: #fff; }
.bc-step-next { background: #D0C0B4; color: #19110D; }
[data-testid="stDataFrame"] { border-radius: var(--bc-radius); border: 1px solid var(--bc-line); }
.stCaption, [data-testid="stCaptionContainer"] p { color: var(--bc-ink-2) !important; }

/* ---------- Warm palette alert tones ---------- */
.stSuccess {
    background: #DDE1D7 !important;
    color: #19110D !important;
    border-left: 4px solid #78816A !important;
}
.stWarning {
    background: #D0C0B4 !important;
    color: #19110D !important;
    border-left: 4px solid #AE5A3A !important;
}
.stError {
    background: #F2D8CC !important;
    color: #19110D !important;
    border-left: 4px solid #AE5A3A !important;
}
.stInfo {
    background: #D0C0B4 !important;
    color: #19110D !important;
    border-left: 4px solid #595350 !important;
}

/* Native Streamlit alert structure (current testids + legacy classes). */
[data-testid="stAlert"] * {
    color: inherit !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]),
[data-testid="stAlert"][kind="success"],
.stSuccess {
    background: #DDE1D7 !important;
    color: #19110D !important;
    border-left: 4px solid #78816A !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]),
[data-testid="stAlert"][kind="warning"],
.stWarning {
    background: #D0C0B4 !important;
    color: #19110D !important;
    border-left: 4px solid #AE5A3A !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]),
[data-testid="stAlert"][kind="error"],
.stError {
    background: #F2D8CC !important;
    color: #19110D !important;
    border-left: 4px solid #AE5A3A !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]),
[data-testid="stAlert"][kind="info"],
.stInfo {
    background: #D0C0B4 !important;
    color: #19110D !important;
    border-left: 4px solid #595350 !important;
}
</style>
"""


def inject_theme() -> None:
    """Inject the global stylesheet. Must run on EVERY script execution —
    st.markdown output is not persisted between reruns, so gating this behind
    session_state makes all styling vanish after the first interaction."""
    st.markdown(_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Component helpers (return safe HTML strings)
# ---------------------------------------------------------------------------

_HERO_ART = """
<svg width="300" height="220" viewBox="0 0 300 220" fill="none" xmlns="http://www.w3.org/2000/svg">
  <!-- house -->
  <path d="M40 130 L110 70 L180 130" stroke="#AE5A3A" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="62" y="128" width="96" height="70" rx="6" fill="rgba(255,255,255,.10)" stroke="#fff" stroke-width="3"/>
  <rect x="100" y="152" width="20" height="46" rx="3" fill="#AE5A3A"/>
  <rect x="72" y="140" width="18" height="18" rx="3" fill="rgba(255,255,255,.35)"/>
  <rect x="130" y="140" width="18" height="18" rx="3" fill="rgba(255,255,255,.35)"/>
  <!-- ground -->
  <line x1="30" y1="200" x2="270" y2="200" stroke="rgba(255,255,255,.35)" stroke-width="3" stroke-linecap="round"/>
  <!-- tech nodes -->
  <circle cx="228" cy="60" r="16" fill="rgba(120,129,106,.9)"/>
  <circle cx="262" cy="100" r="10" fill="rgba(120,129,106,.55)"/>
  <circle cx="205" cy="105" r="8" fill="rgba(174,90,58,.8)"/>
  <path d="M228 76 L228 92 M228 92 L262 92 M228 92 L205 105" stroke="rgba(255,255,255,.5)" stroke-width="2" stroke-dasharray="4 4"/>
  <rect x="216" y="48" width="24" height="24" rx="6" fill="none" stroke="#78816A" stroke-width="2.5"/>
  <path d="M222 60 h12 M228 54 v12" stroke="#78816A" stroke-width="2.5" stroke-linecap="round"/>
</svg>"""


def hero(eyebrow: str, title: str, subtitle: str = "", meta: str = "",
         art: bool = True, image: bool = False) -> None:
    meta_html = f'<div class="bc-hero-meta">{meta}</div>' if meta else ""
    art_html = f'<div class="bc-hero-art">{_HERO_ART}</div>' if art else ""
    landing_class = " bc-landing-hero" if image else ""
    st.markdown(
        f'<div class="bc-hero{landing_class}"><span class="bc-eyebrow">{eyebrow}</span>'
        f'<h1>{title}</h1><p>{subtitle}</p>{meta_html}{art_html}</div>',
        unsafe_allow_html=True,
    )


def navbar(active: str = "home") -> None:
    """Landing-page top navigation: Home, About Us.

    Rendered as one sticky HTML bar; links navigate via the `nav` query
    param which app.py translates into session state.
    """
    def _cls(page: str) -> str:
        return "bc-nav-link bc-nav-active" if active == page else "bc-nav-link"

    st.markdown(
        '<div class="bc-navbar">'
        '<div class="bc-nav-logo">Build<span>Consult</span></div>'
        '<div class="bc-nav-links">'
        f'<a class="{_cls("home")}" href="?nav=home">Home</a>'
        f'<a class="{_cls("about")}" href="?nav=about">About Us</a>'
        '</div></div>',
        unsafe_allow_html=True,
    )


def pill(text: str, tone: str = "draft") -> str:
    """Return an HTML status pill. `tone` is a STATUS_TONES key."""
    color, bg = STATUS_TONES.get(tone, STATUS_TONES["draft"])
    return (f'<span class="bc-pill" style="color:{color};background:{bg}">{text}</span>')


def status_pill(status: str, label: str | None = None) -> str:
    return pill(label or status.replace("_", " ").title(), status)


def empty_state(icon: str, title: str, sub: str = "") -> None:
    sub_html = f'<div class="bc-empty-sub">{sub}</div>' if sub else ""
    st.markdown(
        f'<div class="bc-empty"><div class="bc-empty-icon">{icon}</div>'
        f'<div class="bc-empty-title">{title}</div>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def stepper_html(status: str, stages: list[str], labels: dict[str, str]) -> str:
    """Render a horizontal step indicator. Stages before `status` are done,
    `status` is now, later stages are upcoming. Unknown status -> plain pill."""
    if status not in stages:
        return status_pill(status)
    idx = stages.index(status)
    parts = []
    for i, s in enumerate(stages):
        cls = "bc-step-done" if i < idx else ("bc-step-now" if i == idx else "bc-step-next")
        parts.append(f'<span class="bc-step {cls}">{labels.get(s, s)}</span>')
    return '<div style="margin:6px 0 10px">' + " ".join(parts) + "</div>"


def divider() -> None:
    st.markdown('<hr class="bc-divider">', unsafe_allow_html=True)


def chat_header(title: str, subtitle: str, icon: str = "") -> None:
    avatar = (f'<div class="bc-ch-avatar">{icon}</div>' if icon else "")
    st.markdown(
        f'<div class="bc-chat-header">{avatar}'
        f'<div><div class="bc-ch-title">{title}</div>'
        f'<div class="bc-ch-sub">{subtitle}</div></div></div>',
        unsafe_allow_html=True,
    )


def project_header(project: dict, status_label: str | None = None) -> str:
    """Consistent project card header: id meta, type+location title,
    specs line, budget, status pill. Values come from the DB record."""
    pid = project.get("id")
    house = project.get("house_type") or "Project"
    location = project.get("location") or "location TBD"
    status = project.get("status") or "draft"

    specs = []
    beds = project.get("bedrooms")
    baths = project.get("bathrooms")
    area = project.get("estimated_area_sqm")
    if beds is not None:
        specs.append(f"{beds} bed")
    if baths is not None:
        specs.append(f"{baths} bath")
    if area is not None:
        specs.append(f"{area} sqm")
    specs_txt = " · ".join(specs) if specs else "details TBD"

    budget = project.get("budget")
    budget_txt = f"${float(budget):,.0f}" if budget is not None else "budget TBD"

    return (
        f'<div class="bc-proj">'
        f'<div class="bc-proj-top"><span class="bc-proj-id">Project #{pid}</span>'
        f'{status_pill(status, status_label)}</div>'
        f'<div class="bc-proj-title">{house} · {location}</div>'
        f'<div class="bc-proj-meta">{specs_txt}</div>'
        f'<div class="bc-proj-budget">{budget_txt}</div>'
        f'</div>'
    )


def msg_tag(role: str) -> None:
    """Small role label rendered above a chat message ('user' or 'assistant')."""
    label = "You" if role == "user" else "BuildConsult AI"
    cls = "bc-tag-user" if role == "user" else "bc-tag-ai"
    st.markdown(f'<span class="bc-msg-tag {cls}">{label}</span>', unsafe_allow_html=True)
