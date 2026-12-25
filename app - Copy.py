import os, json, re, ast, sqlite3, time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import requests
import pandas as pd
import streamlit as st
import plotly.express as px

# ===================== CONFIG =====================
st.set_page_config(page_title="TalentPulse AI | Skill Demand Monitor", page_icon="∿", layout="wide", initial_sidebar_state="expanded")
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
LIVE_JOBS_FILE = DATA_DIR / "live_scraped_jobs.csv"
LIVE_SKILLS_FILE = DATA_DIR / "live_scraped_skills.csv"
GROQ_MODEL = "openai/gpt-oss-120b"

def secret(name):
    try: return st.secrets.get(name, "")
    except Exception: return ""
GROQ_KEY, FIRECRAWL_KEY = secret("GROQ_API_KEY"), secret("FIRECRAWL_API_KEY")

# ===================== THEME / SIGNAL FOUNDRY IDENTITY =====================

st.markdown(r"""<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700;800&family=Sora:wght@400;500;600;700;800&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,400,0,0&display=swap');
:root {
  --tp-bg:#F2F7FB; --tp-bg2:#EAF2F8; --tp-card:#FFFFFF; --tp-ink:#132B43;
  --tp-muted:#63788D; --tp-navy:#102A43; --tp-navy2:#163A57;
  --tp-cyan:#12B8C9; --tp-blue:#3273E8; --tp-coral:#F16D75; --tp-amber:#F2B84B;
  --tp-line:#D9E5EE; --tp-shadow:0 12px 30px rgba(27,67,100,.08);
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],section[data-testid="stMain"],
[data-testid="stAppViewBlockContainer"],[data-testid="stMainBlockContainer"] {
  background:var(--tp-bg) !important; color:var(--tp-ink) !important; font-family:'Inter',sans-serif !important;
}
.stApp {background-color:var(--tp-bg) !important;background-image:
  radial-gradient(ellipse at 88% 4%,rgba(18,184,201,.10),transparent 27%),
  radial-gradient(ellipse at 8% 42%,rgba(50,115,232,.055),transparent 30%),
  linear-gradient(180deg,#F7FAFD 0%,#EEF4F9 100%) !important;background-attachment:fixed !important;}
.block-container {max-width:1510px !important;padding-top:1.1rem !important;padding-bottom:3rem !important;}
[data-testid="stAppViewContainer"] * {font-family:'Inter',sans-serif;}
h1,h2,h3,h4,h5,h6,.tp-brand-name,.tp-page-title,.tp-overview-title {font-family:'Sora',sans-serif !important;color:var(--tp-ink) !important;letter-spacing:-.04em !important;}
h1 {font-weight:700 !important;} h2,h3 {font-weight:650 !important;}
p,li,label,.stMarkdown {color:#243E56;}
[data-testid="stCaption"],.stCaption,small {color:var(--tp-muted) !important;}
a,a:visited {color:#2467CA !important;} a:hover {color:#078E9C !important;}
hr {border-color:var(--tp-line) !important;}

/* The top Streamlit chrome is blended into the product canvas. */
header,header[data-testid="stHeader"],[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stDecoration"] {
 background:rgba(242,247,251,.92) !important;color:var(--tp-ink) !important;border-bottom:1px solid rgba(19,43,67,.07) !important;
 box-shadow:none !important;backdrop-filter:blur(14px);}
header button,header button *,[data-testid="stToolbar"] button,[data-testid="stToolbar"] button * {color:var(--tp-ink) !important;fill:var(--tp-ink) !important;}

/* Workforce observatory navigation: deep-blue rail with a live cyan pulse. */
[data-testid="stSidebar"] {background:linear-gradient(165deg,#102A43 0%,#12334F 52%,#0B233A 100%) !important;border-right:1px solid rgba(13,43,67,.18) !important;box-shadow:10px 0 38px rgba(16,42,67,.10);}
[data-testid="stSidebar"] > div:first-child {padding-top:1.15rem !important;}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] span,[data-testid="stSidebar"] div {color:#DFECF5;}
[data-testid="stSidebar"] [data-testid="stRadio"] > label {color:#92AFC4 !important;text-transform:uppercase;letter-spacing:.15em;font:600 .63rem 'IBM Plex Mono',monospace !important;}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] {gap:.35rem !important;}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label {position:relative;padding:.72rem .78rem .72rem 1rem !important;border:1px solid transparent;border-radius:11px !important;color:#C8D9E6 !important;background:rgba(255,255,255,.025) !important;transition:transform .22s ease,background .22s ease,border-color .22s ease;}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:before {content:'';position:absolute;left:0;top:20%;bottom:20%;width:3px;border-radius:0 3px 3px 0;background:transparent;transition:all .22s ease;}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:hover {transform:translateX(3px);background:rgba(255,255,255,.07) !important;border-color:rgba(255,255,255,.08) !important;}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {background:linear-gradient(100deg,rgba(18,184,201,.22),rgba(50,115,232,.13)) !important;border-color:rgba(18,184,201,.32) !important;color:#FFFFFF !important;box-shadow:inset 0 0 0 1px rgba(18,184,201,.06),0 5px 18px rgba(0,0,0,.10);}
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked):before {background:var(--tp-cyan);box-shadow:0 0 13px rgba(18,184,201,.85);}
[data-testid="stSidebar"] [data-testid="stRadio"] label p {color:inherit !important;}
[data-testid="stSidebar"] hr {border-color:rgba(255,255,255,.12) !important;}
[data-testid="stSidebar"] [data-testid="stCaption"] {color:#9AB2C5 !important;}

/* Pulse identity / compact product masthead. */
.tp-brand-lockup {display:flex;align-items:center;gap:.78rem;}
.tp-brand-mark {width:46px;height:46px;flex:0 0 46px;border-radius:14px;display:grid;place-items:center;color:#062D42;background:linear-gradient(145deg,#62E3E6,#10B6C9 58%,#2B7BE8);font:700 1.35rem 'Sora',sans-serif;position:relative;overflow:hidden;box-shadow:0 7px 18px rgba(18,184,201,.25);}
.tp-brand-mark:before {content:'';position:absolute;inset:4px;border:1px solid rgba(255,255,255,.48);border-radius:10px;}
.tp-brand-mark:after {content:'';position:absolute;width:120%;height:2px;background:rgba(255,255,255,.8);left:-130%;top:50%;transform:rotate(-28deg);animation:tpLogoScan 5.2s ease-in-out infinite;}
.tp-brand-name {font:800 1.16rem 'Sora',sans-serif;color:var(--tp-ink);letter-spacing:-.055em;}
.tp-brand-name span {color:#079EAE;}
.tp-brand-tag {color:#71859A;font:600 .58rem 'IBM Plex Mono',monospace;letter-spacing:.105em;margin-top:.2rem;}
.tp-masthead {display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:.2rem 0 .85rem;margin-bottom:.55rem;border-bottom:1px solid rgba(19,43,67,.11);}
.tp-mast-status {display:flex;align-items:center;gap:.55rem;color:#5A7186;font:600 .62rem 'IBM Plex Mono',monospace;letter-spacing:.08em;}
.tp-status-dot {width:8px;height:8px;display:inline-block;border-radius:50%;background:var(--tp-cyan);box-shadow:0 0 0 0 rgba(18,184,201,.45);animation:tpPulse 2.2s infinite;}
.tp-global-strip {position:relative;overflow:hidden;display:flex;justify-content:space-between;align-items:center;gap:.8rem;padding:.52rem .8rem;margin:.25rem 0 .9rem;border:1px solid rgba(19,43,67,.09);border-radius:12px;background:linear-gradient(95deg,#E7F5F9,#EEF4FC 62%,#F8FAFD);color:#5E7489;font:600 .59rem 'IBM Plex Mono',monospace;letter-spacing:.09em;text-transform:uppercase;}
.tp-global-strip strong {color:#087F91;font-weight:700;}
.tp-ticker {display:inline-flex;white-space:nowrap;animation:tpTicker 32s linear infinite;}

/* Page header carries the skill-network visual, not an unrelated decoration. */
.tp-pagehead {position:relative;overflow:hidden;display:flex;align-items:center;justify-content:space-between;gap:1.1rem;min-height:174px;padding:1.55rem 1.7rem;margin:.55rem 0 1.2rem;border:1px solid #D6E6EF;border-radius:20px;background:linear-gradient(112deg,#FFFFFF 0%,#EFF9FC 55%,#EAF1FC 100%);box-shadow:var(--tp-shadow);animation:tpEnter .55s cubic-bezier(.2,.8,.2,1) both;}
.tp-pagehead:before {content:'';position:absolute;right:-3.5rem;top:-7rem;width:300px;height:300px;border:1px solid rgba(18,184,201,.15);border-radius:50%;box-shadow:0 0 0 20px rgba(18,184,201,.035),0 0 0 42px rgba(50,115,232,.028),0 0 0 68px rgba(50,115,232,.018);}
.tp-pagehead:after {content:'';position:absolute;left:0;bottom:0;width:100%;height:3px;background:linear-gradient(90deg,var(--tp-cyan),var(--tp-blue) 56%,rgba(50,115,232,0) 100%);}
.tp-pagecopy {position:relative;z-index:2;max-width:790px;}
.tp-kicker {color:#078C9B;font:700 .64rem 'IBM Plex Mono',monospace;letter-spacing:.16em;text-transform:uppercase;margin-bottom:.65rem;}
.tp-page-title {font:750 clamp(1.8rem,3.1vw,2.7rem) 'Sora',sans-serif;line-height:1.05;letter-spacing:-.055em;color:#132B43 !important;}
.tp-page-subtitle {max-width:730px;margin-top:.62rem;color:#5C7287;font-size:.9rem;line-height:1.62;}
.tp-page-index {position:relative;z-index:2;align-self:flex-start;padding:.4rem .65rem;color:#087F91;background:#E0F7F8;border:1px solid #A9E4E8;border-radius:999px;font:700 .68rem 'IBM Plex Mono',monospace;letter-spacing:.08em;}
.tp-page-art {position:absolute;right:1.45rem;top:50%;width:226px;height:150px;transform:translateY(-50%);z-index:1;display:grid;place-items:center;opacity:.96;}
.tp-page-art svg {position:relative;width:100%;height:100%;overflow:visible;}
.tp-page-art .art-grid {stroke:rgba(45,94,132,.13);stroke-width:.8;fill:none;}
.tp-page-art .art-primary {stroke:#12B8C9;stroke-width:2.5;fill:none;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:7 7;animation:tpDash 11s linear infinite;}
.tp-page-art .art-secondary {stroke:#3273E8;stroke-width:1.9;fill:none;stroke-linecap:round;stroke-linejoin:round;}
.tp-page-art .art-node {fill:#F16D75;stroke:#FFFFFF;stroke-width:2;animation:tpNodePulse 2.2s ease-in-out infinite;}
.tp-page-art .art-label {fill:#58748D;font:600 7px 'IBM Plex Mono',monospace;letter-spacing:1px;}
.tp-page-art .art-dot {fill:#3273E8;stroke:#FFFFFF;stroke-width:1.5;}

/* Overview signature: the pulse line travels through a field of connected skill nodes. */
.tp-overview-hero {position:relative;overflow:hidden;display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:1.6rem 1.75rem;margin:.25rem 0 1.15rem;border:1px solid #0F4362;border-radius:22px;background:linear-gradient(112deg,#102A43 0%,#124A68 53%,#087F91 100%);box-shadow:0 18px 34px rgba(16,62,91,.20);color:#FFFFFF;}
.tp-overview-hero:before {content:'';position:absolute;inset:0;background:linear-gradient(90deg,rgba(255,255,255,.04) 1px,transparent 1px),linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px);background-size:38px 38px;mask-image:linear-gradient(90deg,transparent,#000 44%,#000);}
.tp-overview-hero:after {content:'';position:absolute;right:-65px;top:-160px;width:360px;height:360px;border:1px solid rgba(103,237,237,.24);border-radius:50%;box-shadow:0 0 0 25px rgba(103,237,237,.045),0 0 0 54px rgba(103,237,237,.026),0 0 0 88px rgba(103,237,237,.018);animation:tpOrbitSlow 32s linear infinite;}
.tp-overview-copy {position:relative;z-index:2;max-width:700px;}
.tp-overview-eyebrow {font:700 .63rem 'IBM Plex Mono',monospace;letter-spacing:.16em;color:#7EE7E9;text-transform:uppercase;margin-bottom:.65rem;}
.tp-overview-title {font:750 clamp(1.55rem,2.6vw,2.3rem) 'Sora',sans-serif;color:#FFFFFF !important;letter-spacing:-.055em;line-height:1.08;}
.tp-overview-sub {font-size:.86rem;line-height:1.62;color:#D3EAF2;margin-top:.55rem;max-width:670px;}
.tp-hero-wave {position:relative;z-index:2;width:285px;min-width:210px;height:106px;}
.tp-hero-wave svg {width:100%;height:100%;overflow:visible;}
.tp-hero-wave .wave-line {fill:none;stroke-width:2.3;stroke-linecap:round;stroke-dasharray:7 8;animation:tpDash 10s linear infinite;}
.tp-hero-wave .wave-glow {filter:drop-shadow(0 0 6px rgba(126,231,233,.65));}

/* Metric tiles, content cards, inputs and tables. */
[data-testid="stMetric"] {position:relative;overflow:hidden;min-height:112px;padding:1rem 1.05rem !important;background:#FFFFFF !important;border:1px solid #DCE8F0 !important;border-radius:16px !important;box-shadow:0 7px 20px rgba(27,67,100,.055);transition:transform .22s ease,box-shadow .22s ease;animation:tpEnter .48s ease both;}
[data-testid="stMetric"]:before {content:'';position:absolute;left:0;top:0;right:0;height:3px;background:linear-gradient(90deg,var(--tp-cyan),var(--tp-blue));}
[data-testid="stMetric"]:after {content:'';position:absolute;right:-24px;bottom:-43px;width:105px;height:105px;border:1px solid rgba(18,184,201,.14);border-radius:50%;box-shadow:0 0 0 13px rgba(18,184,201,.035),0 0 0 26px rgba(50,115,232,.025);}
[data-testid="stMetric"]:hover {transform:translateY(-4px);box-shadow:0 14px 27px rgba(27,67,100,.11);}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] * {color:#6B8093 !important;font:700 .66rem 'IBM Plex Mono',monospace !important;letter-spacing:.045em;text-transform:uppercase;}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] * {color:#153650 !important;font:750 1.85rem 'Sora',sans-serif !important;}
[data-testid="stMetricDelta"] {color:#078C9B !important;font-weight:700 !important;}
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea,[data-testid="stChatInput"] textarea,[data-baseweb="input"] input,[data-baseweb="textarea"] textarea,input,textarea {background:#FFFFFF !important;color:#17334D !important;-webkit-text-fill-color:#17334D !important;caret-color:#078E9C !important;border:1px solid #CCDBE6 !important;border-radius:11px !important;box-shadow:0 2px 7px rgba(27,67,100,.035);opacity:1 !important;}
input::placeholder,textarea::placeholder {color:#8295A7 !important;opacity:1 !important;-webkit-text-fill-color:#8295A7 !important;}
[data-testid="stTextInput"] input:focus,[data-testid="stTextArea"] textarea:focus,[data-testid="stChatInput"] textarea:focus {border-color:#12B8C9 !important;box-shadow:0 0 0 3px rgba(18,184,201,.13) !important;}
[data-testid="stSelectbox"] [data-baseweb="select"]>div,[data-testid="stMultiSelect"] [data-baseweb="select"]>div {background:#FFFFFF !important;color:#17334D !important;border:1px solid #CCDBE6 !important;border-radius:11px !important;}
[data-testid="stSelectbox"] [data-baseweb="select"] *,[data-testid="stMultiSelect"] [data-baseweb="select"] * {color:#17334D !important;}
[data-baseweb="popover"],[data-baseweb="menu"],ul[role="listbox"] {background:#FFFFFF !important;color:#17334D !important;border:1px solid #D6E3EC !important;box-shadow:0 14px 28px rgba(16,42,67,.14) !important;}
[role="option"],[role="option"] * {background:#FFFFFF !important;color:#17334D !important;}
[role="option"]:hover {background:#EAF8FA !important;}
[data-testid="stSlider"] label,[data-testid="stSlider"] p {color:#405C73 !important;}
[data-testid="stSlider"] [data-testid="stThumbValue"] {color:#176DAB !important;}
[data-testid="stBaseButton-primary"],button[kind="primary"] {background:linear-gradient(100deg,#0D9EAD,#3273E8) !important;color:#FFFFFF !important;border:1px solid #137C9C !important;border-radius:11px !important;box-shadow:0 5px 13px rgba(25,131,173,.18) !important;transition:transform .18s ease,box-shadow .18s ease,filter .18s ease;}
[data-testid="stBaseButton-primary"] *,button[kind="primary"] * {color:#FFFFFF !important;-webkit-text-fill-color:#FFFFFF !important;font-weight:700 !important;opacity:1 !important;}
[data-testid="stBaseButton-primary"]:hover,button[kind="primary"]:hover {transform:translateY(-2px);box-shadow:0 9px 19px rgba(25,131,173,.24) !important;filter:saturate(1.08);}
[data-testid="stBaseButton-secondary"],button[kind="secondary"] {background:#FFFFFF !important;color:#163A57 !important;border:1px solid #C9DCE8 !important;border-radius:11px !important;box-shadow:0 3px 9px rgba(27,67,100,.045) !important;}
[data-testid="stBaseButton-secondary"] *,button[kind="secondary"] * {color:#163A57 !important;-webkit-text-fill-color:#163A57 !important;opacity:1 !important;}
[data-testid="stDownloadButton"] button,[data-testid="stDownloadButton"] button *,.stDownloadButton button,.stDownloadButton button * {background:#173E5E !important;color:#FFFFFF !important;-webkit-text-fill-color:#FFFFFF !important;opacity:1 !important;text-shadow:none !important;}
[data-testid="stDownloadButton"] button {border:1px solid #173E5E !important;border-radius:11px !important;box-shadow:0 5px 12px rgba(19,59,91,.14) !important;transition:transform .18s ease,box-shadow .18s ease;}
[data-testid="stDownloadButton"] button:hover {transform:translateY(-2px);box-shadow:0 8px 18px rgba(19,59,91,.20) !important;}
[data-testid="stDownloadButton"] button:disabled,[data-testid="stDownloadButton"] button[disabled] {background:#DCE6EE !important;color:#75889A !important;-webkit-text-fill-color:#75889A !important;opacity:1 !important;}
[data-testid="stDownloadButton"] button:disabled *,[data-testid="stDownloadButton"] button[disabled] * {color:#75889A !important;-webkit-text-fill-color:#75889A !important;}
[data-testid="stAlert"] {background:#FFFFFF !important;border:1px solid #D8E5EE !important;border-left:4px solid #F2B84B !important;border-radius:12px !important;box-shadow:0 5px 15px rgba(27,67,100,.045);}
[data-testid="stAlert"] *,[data-testid="stNotification"] *,[data-testid="stToast"] * {color:#29445B !important;-webkit-text-fill-color:#29445B !important;opacity:1 !important;}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] p {color:#29445B !important;}
[data-testid="stDataFrame"],[data-testid="stDataEditor"],[data-testid="stTable"] {--gdg-bg-cell:#FFFFFF;--gdg-bg-cell-medium:#F2F7FB;--gdg-bg-header:#E8F1F7;--gdg-text-dark:#17334D;--gdg-text-medium:#49647A;--gdg-text-light:#6D8295;--gdg-accent-color:#12B8C9;--gdg-border-color:#D8E4EC;--gdg-link-color:#2467CA;background:#FFFFFF !important;color:#17334D !important;border:1px solid #DCE7EF !important;border-radius:13px !important;overflow:hidden !important;box-shadow:0 6px 18px rgba(27,67,100,.05);}
[data-testid="stTable"] table,.stMarkdown table {background:#FFFFFF !important;color:#17334D !important;border-collapse:collapse !important;border:1px solid #DCE7EF !important;}
[data-testid="stTable"] th,.stMarkdown th {background:#EAF3F8 !important;color:#24455F !important;border-color:#D8E4EC !important;font:700 .72rem 'IBM Plex Mono',monospace !important;letter-spacing:.02em;}
[data-testid="stTable"] td,.stMarkdown td {background:#FFFFFF !important;color:#29445B !important;border-color:#E5EDF3 !important;}
[data-testid="stExpander"] {background:#FFFFFF !important;border:1px solid #DCE7EF !important;border-radius:13px !important;box-shadow:0 5px 15px rgba(27,67,100,.04);}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary * {color:#17334D !important;}
[data-testid="stExpander"] [data-testid="stMarkdownContainer"] * {color:#29445B !important;}
[data-testid="stChatMessage"] {background:#FFFFFF !important;border:1px solid #DCE7EF !important;border-radius:15px !important;box-shadow:0 5px 15px rgba(27,67,100,.05);}
[data-testid="stChatMessage"] * {color:#29445B !important;}
[data-testid="stChatInput"] {background:#FFFFFF !important;border:1px solid #CCDBE6 !important;border-radius:13px !important;}
pre,code {color:#176DAB !important;background:#EAF4FA !important;}
[data-testid="stSubheader"] {color:#17334D !important;}
[data-testid="stPlotlyChart"] {background:#FFFFFF;border:1px solid #DCE7EF;border-radius:15px;padding:.28rem;box-shadow:0 7px 20px rgba(27,67,100,.05);animation:tpEnter .5s ease both;transition:transform .2s ease,box-shadow .2s ease;}
[data-testid="stPlotlyChart"]:hover {transform:translateY(-2px);box-shadow:0 12px 24px rgba(27,67,100,.085);}
[data-testid="stHorizontalBlock"] {gap:1rem !important;}
[data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] {animation:tpEnter .28s ease both;}

@keyframes tpEnter {from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
@keyframes tpPulse {0%{box-shadow:0 0 0 0 rgba(18,184,201,.5)}70%{box-shadow:0 0 0 8px rgba(18,184,201,0)}100%{box-shadow:0 0 0 0 rgba(18,184,201,0)}}
@keyframes tpNodePulse {0%,100%{transform:scale(1);filter:drop-shadow(0 0 0 rgba(18,184,201,0))}50%{transform:scale(1.25);filter:drop-shadow(0 0 5px rgba(18,184,201,.6))}}
@keyframes tpDash {to{stroke-dashoffset:-180}}
@keyframes tpOrbitSlow {to{transform:rotate(360deg)}}
@keyframes tpLogoScan {0%,65%,100%{left:-130%}82%{left:130%}}
@keyframes tpTicker {0%{transform:translateX(10%)}100%{transform:translateX(-30%)}}
@media (max-width:900px) {.tp-mast-status{display:none}.tp-page-art{opacity:.3;right:-1rem}.tp-pagehead{padding:1.2rem;min-height:150px}.tp-hero-wave{width:180px;min-width:135px}}
@media (max-width:600px) {.tp-overview-hero{padding:1.1rem}.tp-hero-wave{display:none}.tp-page-art{opacity:.14}.tp-pagehead{padding:1.1rem;min-height:138px}.tp-page-title{font-size:1.65rem}.tp-page-index{display:none}.block-container{padding-left:1rem !important;padding-right:1rem !important}.tp-global-strip{font-size:.52rem}}
@media (prefers-reduced-motion:reduce) {*,*:before,*:after{animation-duration:.01ms !important;animation-iteration-count:1 !important;scroll-behavior:auto !important;transition:none !important}}
/* ================= GLOBAL ALIGNMENT / RESPONSIVE POLISH ================= */
/* Prevent Streamlit's sticky toolbar from covering the product masthead. */
[data-testid="stMainBlockContainer"], [data-testid="stAppViewBlockContainer"] {
  padding-top: 1.25rem !important;
}
.block-container {
  max-width: 1440px !important;
  padding-left: clamp(1rem, 3vw, 2.6rem) !important;
  padding-right: clamp(1rem, 3vw, 2.6rem) !important;
  padding-top: 2.2rem !important;
}
/* Every flex/column section can shrink cleanly instead of pushing content sideways. */
[data-testid="stHorizontalBlock"] {align-items:stretch !important; flex-wrap:wrap !important;}
[data-testid="column"] {min-width:0 !important;}
[data-testid="stElementContainer"] {min-width:0 !important;}
/* Keep hero elements from colliding with their artwork on medium widths. */
.tp-masthead {flex-wrap:wrap;align-items:center;row-gap:.55rem;margin-top:.2rem;padding-bottom:1rem;}
.tp-mast-status {flex-wrap:wrap;white-space:normal;}
.tp-global-strip {flex-wrap:wrap;justify-content:flex-start;gap:.45rem 1.2rem;white-space:normal;line-height:1.55;}
.tp-ticker {white-space:normal;animation:none;}
.tp-pagehead {min-height:160px;align-items:center;gap:1rem;padding:clamp(1rem,2.2vw,1.65rem);margin-top:.7rem;}
.tp-pagecopy {width:min(100%,780px);min-width:0;}
.tp-page-title {overflow-wrap:anywhere;}
.tp-page-subtitle {line-height:1.65;}
.tp-page-art {width:min(230px,22vw);height:auto;max-height:145px;right:1rem;}
.tp-overview-hero {align-items:center;flex-wrap:wrap;gap:1.2rem;padding:clamp(1.1rem,2.5vw,1.7rem);}
.tp-overview-copy {min-width:0;flex:1 1 360px;}
.tp-hero-wave {flex:0 1 240px;max-width:100%;}
/* Uniform card rhythm and titles across every section. */
[data-testid="stMetric"] {height:100%;min-height:108px;box-sizing:border-box;}
[data-testid="stPlotlyChart"] {max-width:100%;overflow:hidden;}
[data-testid="stDataFrame"], [data-testid="stTable"] {max-width:100%;}
/* Standardize section spacing and reduce overly tight stacks. */
[data-testid="stVerticalBlock"] {gap:.85rem !important;}
h1,h2,h3 {line-height:1.18 !important;overflow-wrap:anywhere;}
/* Desktop / tablet / mobile: artwork becomes decorative instead of crowding text. */
@media (max-width:1100px) {
  .tp-page-art {opacity:.22;right:-.6rem;}
  .tp-pagecopy {max-width:100%;padding-right:2rem;}
  .tp-pagehead {min-height:145px;}
  .tp-overview-hero {flex-direction:column;align-items:flex-start;}
  .tp-hero-wave {width:100%;max-width:400px;min-width:0;height:90px;}
}
@media (max-width:760px) {
  .block-container {padding-top:1.4rem !important;padding-left:1rem !important;padding-right:1rem !important;}
  .tp-global-strip {font-size:.55rem;letter-spacing:.04em;}
  .tp-pagehead {min-height:125px;padding:1rem;}
  .tp-page-art {display:none;}
  .tp-pagecopy {padding-right:0;}
  .tp-page-title {font-size:1.7rem !important;}
  .tp-overview-title {font-size:1.45rem !important;}
  [data-testid="stHorizontalBlock"] {gap:.65rem !important;}
}


/* ================= FINAL GLOBAL HEADER / ALIGNMENT PASS ================= */
/* Keep a slim Streamlit control rail so the sidebar can always be opened/closed. */
header[data-testid="stHeader"],
[data-testid="stHeader"] {
  display: flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  height: 2.65rem !important;
  min-height: 2.65rem !important;
  background: rgba(242,247,251,.97) !important;
  border-bottom: 1px solid #D9E5EE !important;
  box-shadow: none !important;
  z-index: 1000 !important;
}
[data-testid="stToolbar"] {
  display: flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  height: 2.65rem !important;
  min-height: 2.65rem !important;
  background: transparent !important;
}
[data-testid="stDecoration"] { display: none !important; }
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
section[data-testid="stMain"] {
  padding-top: 0 !important;
  margin-top: 0 !important;
}
.block-container,
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"] {
  max-width: 1460px !important;
  padding-top: .9rem !important;
  padding-bottom: 2.6rem !important;
}
.block-container {
  padding-left: clamp(1.05rem, 2.7vw, 2.45rem) !important;
  padding-right: clamp(1.05rem, 2.7vw, 2.45rem) !important;
}
[data-testid="stSidebar"] > div:first-child {
  padding-top: 1.35rem !important;
}

/* Main masthead is now a compact workspace label, not a second copy of the logo. */
.tp-masthead {
  display: flex !important;
  min-height: 54px !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 1.2rem !important;
  flex-wrap: wrap !important;
  padding: .2rem 0 .78rem !important;
  margin: 0 0 .68rem !important;
  border-bottom: 1px solid #D9E5EE !important;
}
.tp-mast-context {
  display: flex;
  align-items: center;
  gap: .72rem;
  min-width: 0;
}
.tp-mast-context-mark {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: 10px;
  background: linear-gradient(145deg,#D8F8F8,#BDEAF3);
  border: 1px solid #A8DCE9;
  color: #087E93;
  font: 700 1.25rem 'Sora',sans-serif;
  box-shadow: 0 4px 12px rgba(18,184,201,.12);
}
.tp-mast-context-title {
  color: #173A56;
  font: 700 .71rem 'IBM Plex Mono',monospace;
  letter-spacing: .12em;
  line-height: 1.35;
}
.tp-mast-context-sub {
  color: #73889B;
  font: 600 .57rem 'IBM Plex Mono',monospace;
  letter-spacing: .075em;
  margin-top: .2rem;
  line-height: 1.35;
}
.tp-mast-context-sub span {color:#13A8B8;padding:0 .2rem;}
.tp-mast-status {
  display: flex !important;
  align-items: center !important;
  justify-content: flex-end !important;
  gap: .5rem !important;
  flex-wrap: wrap !important;
  color: #60798F !important;
  font: 600 .59rem 'IBM Plex Mono',monospace !important;
  letter-spacing: .07em !important;
  line-height: 1.4 !important;
}
.tp-mast-status i {font-style:normal;color:#A5B7C5;}
.tp-mast-status strong {color:#087F91 !important;font-weight:700;}

/* Two deliberate zones replace the compressed, running ticker. */
.tp-global-strip {
  display: grid !important;
  grid-template-columns: minmax(280px,.9fr) minmax(390px,1.1fr) !important;
  align-items: center !important;
  justify-content: initial !important;
  gap: .7rem 1.15rem !important;
  min-height: 44px !important;
  padding: .62rem .95rem !important;
  margin: .15rem 0 1.05rem !important;
  border: 1px solid #D8E6EF !important;
  border-radius: 12px !important;
  background: linear-gradient(100deg,#E8F6F9 0%,#F1F6FC 58%,#F8FAFD 100%) !important;
  color: #58738A !important;
  font: 600 .58rem 'IBM Plex Mono',monospace !important;
  letter-spacing: .065em !important;
  line-height: 1.5 !important;
  text-transform: uppercase;
}
.tp-global-lead {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: .38rem .55rem;
  min-width: 0;
}
.tp-global-pulse {
  display: inline-block;
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: #12B8C9;
  box-shadow: 0 0 0 4px rgba(18,184,201,.11);
}
.tp-global-lead strong {color:#087F91 !important;font-weight:800;white-space:nowrap;}
.tp-global-description {color:#627C91;letter-spacing:.035em;text-transform:none;font:600 .68rem 'Inter',sans-serif;}
.tp-global-topics {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: .36rem .62rem;
  min-width: 0;
  color: #607B92;
  white-space: normal;
}
.tp-global-topics span {white-space:nowrap;}
.tp-global-topics b {color:#13A7B8;font-weight:700;}
.tp-ticker {animation:none !important;white-space:normal !important;}

/* Consistent, safe page-title area across every workspace. */
.tp-pagehead {
  min-height: 154px !important;
  padding: 1.35rem 1.55rem !important;
  margin: .35rem 0 1.05rem !important;
  border-radius: 18px !important;
  gap: 1rem !important;
}
.tp-pagecopy {
  max-width: min(760px, calc(100% - 245px)) !important;
  min-width: 0 !important;
  padding-right: .25rem !important;
}
.tp-page-title {
  line-height: 1.12 !important;
  overflow-wrap: break-word !important;
  word-break: normal !important;
}
.tp-page-subtitle {
  max-width: 700px !important;
  line-height: 1.58 !important;
}
.tp-page-art {
  width: 210px !important;
  height: 138px !important;
  right: 1.15rem !important;
  opacity: .83 !important;
}
.tp-page-index {
  align-self: flex-start !important;
  white-space: nowrap !important;
  margin-top: .05rem !important;
}
.tp-overview-hero {
  min-height: 198px !important;
  padding: 1.5rem 1.7rem !important;
  margin: .1rem 0 1.05rem !important;
}
.tp-overview-title {line-height:1.13 !important;max-width:760px;}
.tp-overview-sub {max-width:690px;}

/* Make all content regions share a deliberate vertical rhythm. */
[data-testid="stVerticalBlock"] {gap: .78rem !important;}
[data-testid="stHorizontalBlock"] {align-items:stretch !important;gap: .9rem !important;}
[data-testid="column"] {min-width:0 !important;}
[data-testid="stElementContainer"] {min-width:0 !important;}
[data-testid="stMetric"] {min-height:108px !important;height:100%;}
[data-testid="stPlotlyChart"] {width:100% !important;max-width:100% !important;}
[data-testid="stDataFrame"], [data-testid="stTable"] {width:100% !important;max-width:100% !important;}

@media (max-width: 1120px) {
  .tp-global-strip {grid-template-columns:1fr !important;gap:.35rem !important;}
  .tp-global-topics {justify-content:flex-start !important;}
  .tp-pagecopy {max-width:calc(100% - 170px) !important;}
  .tp-page-art {width:175px !important;right:.8rem !important;opacity:.45 !important;}
  .tp-mast-status {justify-content:flex-start !important;}
}
@media (max-width: 760px) {
  .block-container,[data-testid="stMainBlockContainer"],[data-testid="stAppViewBlockContainer"] {
    padding-top:.55rem !important;
    padding-left:.9rem !important;
    padding-right:.9rem !important;
  }
  .tp-masthead {align-items:flex-start !important;gap:.55rem !important;padding-bottom:.65rem !important;}
  .tp-mast-context-title {font-size:.65rem;}
  .tp-mast-context-sub {font-size:.52rem;}
  .tp-mast-status {font-size:.54rem !important;}
  .tp-global-strip {padding:.58rem .72rem !important;}
  .tp-global-topics {gap:.3rem .45rem;font-size:.53rem !important;}
  .tp-pagehead {min-height:130px !important;padding:1.05rem !important;margin-bottom:.85rem !important;}
  .tp-pagecopy {max-width:100% !important;padding-right:0 !important;}
  .tp-page-art {display:none !important;}
  .tp-page-index {display:none !important;}
  .tp-page-title {font-size:1.65rem !important;}
  .tp-overview-hero {min-height:0 !important;padding:1.15rem !important;}
  .tp-hero-wave {display:none !important;}
  [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important;}
}



/* ================= SIDEBAR BRAND + NATIVE TOGGLE CONTROLS ================= */
/* The brand lockup lives on a dark rail: force its full wordmark to bright text. */
[data-testid="stSidebar"] .tp-brand-lockup .tp-brand-name,
[data-testid="stSidebar"] .tp-brand-lockup .tp-brand-name * {
  color: #F4FBFF !important;
  -webkit-text-fill-color: #F4FBFF !important;
  opacity: 1 !important;
  text-shadow: 0 1px 10px rgba(0,0,0,.15) !important;
}
[data-testid="stSidebar"] .tp-brand-lockup .tp-brand-name span {
  color: #49E0E8 !important;
  -webkit-text-fill-color: #49E0E8 !important;
}
[data-testid="stSidebar"] .tp-brand-lockup .tp-brand-tag {
  color: #B5D0E1 !important;
  -webkit-text-fill-color: #B5D0E1 !important;
}

/* Keep Streamlit's built-in controls visible in both sidebar states. */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapsedControl"],
button[aria-label="Collapse sidebar"],
button[aria-label="Open sidebar"],
button[title="Collapse sidebar"],
button[title="Open sidebar"] {
  display: inline-flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  pointer-events: auto !important;
  align-items: center !important;
  justify-content: center !important;
  width: 2.15rem !important;
  height: 2.15rem !important;
  min-width: 2.15rem !important;
  border-radius: 10px !important;
  background: #DDF7F8 !important;
  border: 1px solid #9ADFE7 !important;
  box-shadow: 0 3px 10px rgba(18,184,201,.12) !important;
  z-index: 1100 !important;
}
[data-testid="stSidebarCollapseButton"] svg,
[data-testid="stSidebarCollapsedControl"] svg,
button[aria-label="Collapse sidebar"] svg,
button[aria-label="Open sidebar"] svg,
button[title="Collapse sidebar"] svg,
button[title="Open sidebar"] svg {
  color: #087F91 !important;
  fill: #087F91 !important;
  stroke: #087F91 !important;
  opacity: 1 !important;
}
/* The sidebar itself follows Streamlit's native expanded/collapsed state. */
section[data-testid="stSidebar"], [data-testid="stSidebar"] {
  transition: width .22s ease, transform .22s ease !important;
}
@media (max-width: 760px) {
  [data-testid="stSidebarCollapsedControl"] {
    display: inline-flex !important;
    visibility: visible !important;
  }
}

/* FINAL: product name visibility and dependable sidebar controls */
[data-testid="stSidebar"] .tp-brand-name,
[data-testid="stSidebar"] .tp-brand-name * {
  color: #F4FBFF !important;
  -webkit-text-fill-color: #F4FBFF !important;
  opacity: 1 !important;
}
[data-testid="stSidebar"] .tp-brand-name span {
  color: #49E0E8 !important;
  -webkit-text-fill-color: #49E0E8 !important;
}
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapsedControl"] {
  display: inline-flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  pointer-events: auto !important;
}


/* ================= FINAL ICON / TOP-ALIGNMENT CORRECTION ================= */
/* Streamlit uses Material Symbols ligatures for its sidebar controls.
   The app-wide Inter font rule must never convert those icon names into text. */
[data-testid="stAppViewContainer"] [data-testid="stIconMaterial"],
[data-testid="stAppViewContainer"] [data-testid="stIconMaterial"] *,
[data-testid="stAppViewContainer"] .material-symbols-rounded,
[data-testid="stAppViewContainer"] .material-symbols-outlined,
[data-testid="stAppViewContainer"] .material-icons,
[data-testid="stSidebar"] [data-testid="stIconMaterial"],
[data-testid="stSidebar"] .material-symbols-rounded,
[data-testid="stSidebar"] .material-symbols-outlined,
[data-testid="stSidebar"] .material-icons,
[data-testid="stToolbar"] [data-testid="stIconMaterial"] {
  font-family: 'Material Symbols Rounded' !important;
  font-weight: 400 !important;
  font-style: normal !important;
  font-size: 24px !important;
  line-height: 1 !important;
  letter-spacing: normal !important;
  text-transform: none !important;
  white-space: nowrap !important;
  word-break: normal !important;
  direction: ltr !important;
  font-feature-settings: 'liga' 1 !important;
  -webkit-font-feature-settings: 'liga' 1 !important;
  -webkit-font-smoothing: antialiased !important;
}

/* Keep the sidebar chevron in a compact, predictable position. */
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {
  position: absolute !important;
  top: .55rem !important;
  right: .65rem !important;
  z-index: 1200 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  width: 2.25rem !important;
  height: 2.25rem !important;
  min-width: 2.25rem !important;
  overflow: visible !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebar"] button[aria-label*="Collapse sidebar" i],
[data-testid="stSidebar"] button[title*="Collapse sidebar" i] {
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  width: 2.2rem !important;
  height: 2.2rem !important;
  min-width: 2.2rem !important;
  padding: 0 !important;
  border-radius: 10px !important;
  background: #DDF7F8 !important;
  border: 1px solid #9ADFE7 !important;
  color: #087F91 !important;
  box-shadow: 0 3px 10px rgba(18,184,201,.12) !important;
  overflow: hidden !important;
}
[data-testid="stSidebarCollapsedControl"],
[data-testid="stSidebarCollapsedControl"] button,
button[aria-label*="Open sidebar" i],
button[title*="Open sidebar" i] {
  display: inline-flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  pointer-events: auto !important;
  align-items: center !important;
  justify-content: center !important;
}
[data-testid="stSidebarCollapsedControl"] button,
button[aria-label*="Open sidebar" i],
button[title*="Open sidebar" i] {
  width: 2.35rem !important;
  height: 2.35rem !important;
  min-width: 2.35rem !important;
  padding: 0 !important;
  border-radius: 11px !important;
  background: #DDF7F8 !important;
  border: 1px solid #9ADFE7 !important;
  color: #087F91 !important;
  box-shadow: 0 4px 14px rgba(18,184,201,.18) !important;
  z-index: 1200 !important;
}
[data-testid="stSidebarCollapseButton"] svg,
[data-testid="stSidebarCollapsedControl"] svg,
button[aria-label*="sidebar" i] svg {
  color: #087F91 !important;
  fill: #087F91 !important;
  stroke: #087F91 !important;
  opacity: 1 !important;
}

/* The Streamlit toolbar is 42px high; start app content beneath it with breathing room.
   This prevents the custom masthead from being clipped at the top of every page. */
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"],
.block-container {
  padding-top: 1.55rem !important;
  scroll-margin-top: 3.2rem !important;
}
.tp-masthead {
  min-height: 60px !important;
  align-items: center !important;
  padding-top: .3rem !important;
  padding-bottom: .82rem !important;
  margin-top: .15rem !important;
  margin-bottom: .8rem !important;
}
.tp-mast-context,
.tp-mast-context-copy,
.tp-mast-status {
  min-width: 0 !important;
}
.tp-mast-context-title,
.tp-mast-context-sub {
  display: block !important;
  overflow: visible !important;
  line-height: 1.45 !important;
}

/* On narrower viewports, wrap instead of letting the masthead collide with itself. */
@media (max-width: 900px) {
  .tp-masthead {
    flex-wrap: wrap !important;
    row-gap: .6rem !important;
    min-height: 0 !important;
    padding-top: .55rem !important;
  }
  .tp-mast-status { justify-content: flex-start !important; }
}

</style>""", unsafe_allow_html=True)

# ===================== DATA =====================
def locate_csv(name):
    for p in (DATA_DIR / name, ROOT / name):
        if p.exists():
            return p
    raise FileNotFoundError(f"Missing {name}. Place it in the project's data folder.")

@st.cache_data
def load_base_data():
    historical = pd.read_csv(locate_csv("historical_skill_trends.csv"))
    current = pd.read_csv(locate_csv("current_skill_demand.csv"))
    postings = pd.read_csv(locate_csv("current_job_postings.csv"))
    jobs = pd.read_csv(locate_csv("jobs_cleaned.csv"))
    for frame, cols in [
        (historical, ["early_demand", "late_demand", "change_pp"]),
        (current, ["job_count", "demand_percent"]),
        (jobs, ["salary_year_avg", "salary_hour_avg"]),
    ]:
        for col in cols:
            if col in frame.columns:
                frame[col] = pd.to_numeric(frame[col], errors="coerce")
    for frame in (historical, current, postings):
        if "skill" in frame.columns:
            frame["skill"] = frame["skill"].fillna("").astype(str).str.strip()
    if "trend" in historical.columns:
        historical["trend"] = historical["trend"].fillna("Unknown").astype(str).str.strip().str.title()
    return historical, current, postings, jobs

try:
    historical, current, postings, jobs = load_base_data()
except Exception as exc:
    st.error(f"Data files could not be loaded: {exc}")
    st.stop()

def parse_skill_cell(value):
    """Parse the dataset's serialized job_skills lists without executing arbitrary code."""
    if isinstance(value, list):
        raw = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = ast.literal_eval(text)
            raw = parsed if isinstance(parsed, (list, tuple, set)) else [parsed]
        except (ValueError, SyntaxError):
            raw = re.split(r"[,;|]", text)
    else:
        return []
    cleaned = []
    for item in raw:
        skill = re.sub(r"\s+", " ", str(item)).strip().lower()
        if skill and skill not in {"nan", "none", "null"}:
            cleaned.append(skill)
    return sorted(set(cleaned))


def build_skill_pair_data(frame, role="All roles", country="All countries"):
    """Return real skill co-occurrence pairs calculated from postings, optionally by role and country."""
    from collections import Counter
    from itertools import combinations
    pair_counts, skill_counts = Counter(), Counter()
    if frame.empty or "job_skills" not in frame.columns:
        return pd.DataFrame(columns=["skill_1", "skill_2", "jobs_together"]), skill_counts, 0
    work = frame.copy()
    if role != "All roles" and "job_title_short" in work.columns:
        work = work[work["job_title_short"].fillna("Unknown").astype(str).str.strip() == role]
    if country != "All countries" and "job_country" in work.columns:
        work = work[work["job_country"].fillna("Unknown").astype(str).str.strip() == country]
    analyzed = 0
    for cell in work["job_skills"].fillna(""):
        skills = parse_skill_cell(cell)
        if len(skills) < 2:
            continue
        analyzed += 1
        skill_counts.update(skills)
        pair_counts.update(combinations(skills, 2))
    pairs = pd.DataFrame(
        [(a, b, n) for (a, b), n in pair_counts.most_common()],
        columns=["skill_1", "skill_2", "jobs_together"],
    )
    return pairs, skill_counts, analyzed


def build_career_skill_profile(frame):
    """Count how many distinct postings mention each skill (not raw duplicate mentions)."""
    from collections import Counter
    counts = Counter()
    for cell in frame.get("job_skills", pd.Series(dtype=str)).fillna(""):
        counts.update(set(parse_skill_cell(cell)))
    total_jobs = int(len(frame))
    rows = [
        {"skill": skill, "job_postings": int(count),
         "demand_percent": round((count / total_jobs) * 100, 2) if total_jobs else 0.0}
        for skill, count in counts.most_common()
    ]
    return pd.DataFrame(rows, columns=["skill", "job_postings", "demand_percent"])


def build_monthly_skill_trends(frame, selected_skills):
    """Count distinct job postings by month for selected skills."""
    if frame.empty or not selected_skills or "job_posted_date" not in frame.columns:
        return pd.DataFrame(columns=["month_num", "month", "skill", "job_postings"])
    from collections import Counter
    monthly = Counter()
    wanted = set(selected_skills)
    for _, row in frame.iterrows():
        posted = pd.to_datetime(row.get("job_posted_date"), errors="coerce")
        if pd.isna(posted):
            continue
        for skill in set(parse_skill_cell(row.get("job_skills", ""))).intersection(wanted):
            monthly[(int(posted.month), skill)] += 1
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return pd.DataFrame([
        {"month_num": month, "month": month_names[month - 1], "skill": skill,
         "job_postings": int(monthly.get((month, skill), 0))}
        for month in range(1, 13) for skill in selected_skills
    ])


def build_half_year_skill_momentum(frame, minimum_first_half=5):
    """Compare unique job-posting skill prevalence in Jan-Jun vs Jul-Dec."""
    from collections import Counter
    first, second = Counter(), Counter()
    if frame.empty or "job_posted_date" not in frame.columns:
        return pd.DataFrame(columns=["skill", "first_half", "second_half", "change", "change_percent", "trend"])
    for _, row in frame.iterrows():
        posted = pd.to_datetime(row.get("job_posted_date"), errors="coerce")
        if pd.isna(posted):
            continue
        target = first if posted.month <= 6 else second
        target.update(set(parse_skill_cell(row.get("job_skills", ""))))
    rows = []
    for skill in sorted(set(first) | set(second)):
        a, b = int(first.get(skill, 0)), int(second.get(skill, 0))
        if a < int(minimum_first_half):
            continue
        change = b - a
        rows.append({
            "skill": skill, "first_half": a, "second_half": b, "change": change,
            "change_percent": round((change / a) * 100, 2),
            "trend": "Rising" if change > 0 else ("Declining" if change < 0 else "Stable"),
        })
    return pd.DataFrame(rows, columns=["skill", "first_half", "second_half", "change", "change_percent", "trend"]).sort_values("change_percent", ascending=False).reset_index(drop=True)


def skill_learning_stage(skill):
    """Group missing skills into practical study stages; this is a planning aid, not a prerequisite model."""
    foundations = {"sql", "python", "java", "r", "excel", "git", "linux", "javascript", "c++", "c#", "html", "css", "statistics", "matlab"}
    processing = {"spark", "pyspark", "hadoop", "kafka", "airflow", "pandas", "numpy", "databricks", "dbt", "etl", "data warehousing"}
    platforms = {"aws", "azure", "gcp", "snowflake", "redshift", "docker", "kubernetes", "terraform", "bigquery", "cloud"}
    value = str(skill).strip().lower()
    if value in foundations:
        return "Stage 1 · Foundations"
    if value in processing:
        return "Stage 2 · Data & processing tools"
    if value in platforms:
        return "Stage 3 · Cloud & platforms"
    return "Stage 4 · Role specialization"


def read_csv_safe(path, columns):
    if path.exists():
        try:
            df = pd.read_csv(path).fillna("")
            for col in columns:
                if col not in df.columns:
                    df[col] = ""
            return df[columns]
        except Exception:
            pass
    return pd.DataFrame(columns=columns)

JOB_COLUMNS = ["source_url", "job_title", "company", "location", "experience", "skills", "responsibilities", "analysis", "scraped_at"]
SKILL_COLUMNS = ["skill", "source_url", "job_title", "company", "scraped_at"]
live_jobs = read_csv_safe(LIVE_JOBS_FILE, JOB_COLUMNS)
live_skills = read_csv_safe(LIVE_SKILLS_FILE, SKILL_COLUMNS)

def persist_live_data():
    DATA_DIR.mkdir(exist_ok=True)
    live_jobs.to_csv(LIVE_JOBS_FILE, index=False)
    live_skills.to_csv(LIVE_SKILLS_FILE, index=False)


def chart_style(fig, height=420):
    """Apply the TalentPulse workforce-signal chart palette."""
    ink, muted = "#17334D", "#657C90"
    fig.update_layout(
        template="plotly_white", paper_bgcolor="rgba(255,255,255,0)", plot_bgcolor="rgba(255,255,255,0.78)",
        height=height, margin=dict(l=28, r=30, t=62, b=46),
        font=dict(family="Inter, sans-serif", size=12, color=ink),
        title=dict(font=dict(family="Sora, sans-serif", color=ink, size=16), x=.025, xanchor="left"),
        colorway=["#12B8C9", "#3273E8", "#F16D75", "#F2B84B", "#6E98B7", "#153650"],
        legend=dict(font=dict(family="Inter, sans-serif", color=ink, size=12), bgcolor="rgba(255,255,255,.90)",
                    bordercolor="#DCE7EF", borderwidth=1, title=dict(font=dict(color=ink, family="IBM Plex Mono, monospace", size=10))),
        xaxis=dict(showgrid=True, gridcolor="rgba(37,86,122,.09)", zerolinecolor="#C4D4E0", tickfont=dict(color=muted, size=11),
                   title=dict(font=dict(color=ink)), automargin=True, linecolor="rgba(37,86,122,.18)"),
        yaxis=dict(showgrid=True, gridcolor="rgba(37,86,122,.075)", zerolinecolor="#C4D4E0", tickfont=dict(color=muted, size=11),
                   title=dict(font=dict(color=ink)), automargin=True, linecolor="rgba(37,86,122,.18)"),
        coloraxis_colorbar=dict(tickfont=dict(color=muted), title=dict(font=dict(color=ink))),
        hoverlabel=dict(bgcolor="#102A43", bordercolor="#12B8C9", font=dict(color="#FFFFFF", size=12, family="Inter, sans-serif")),
    )
    fig.update_xaxes(tickfont=dict(color=muted), title_font=dict(color=ink))
    fig.update_yaxes(tickfont=dict(color=muted), title_font=dict(color=ink))
    for trace in fig.data:
        if getattr(trace, "type", None) == "pie":
            trace.textfont = dict(color="#FFFFFF", size=12, family="IBM Plex Mono, monospace")
            trace.marker.line = dict(color="#FFFFFF", width=2)
    return fig

def page_header(kicker, title, description, index):
    """Page masthead with a small visual tied to the selected workforce-intelligence task."""
    artworks = {
        "01": """<svg viewBox='0 0 230 150' aria-hidden='true'><g class='art-grid'><path d='M8 25H222M8 58H222M8 91H222M8 124H222M42 10V140M88 10V140M134 10V140M180 10V140'/></g><path class='art-secondary' d='M10 94C35 94 39 70 61 70S84 112 107 112S131 45 154 45S178 78 220 78'/><path class='art-primary' d='M10 78C35 78 39 37 61 37S84 96 107 96S131 23 154 23S178 61 220 61'/><circle class='art-node' cx='154' cy='23' r='5'/><circle class='art-dot' cx='107' cy='96' r='4'/><text class='art-label' x='165' y='16'>MARKET PULSE</text></svg>""",
        "02": """<svg viewBox='0 0 230 150' aria-hidden='true'><g class='art-grid'><path d='M18 15V128H218M18 91H218M18 55H218'/></g><path class='art-secondary' d='M28 105L66 89L101 94L137 57L176 66L211 30'/><path class='art-primary' d='M28 117L66 96L101 100L137 45L176 54L211 19'/><circle class='art-node' cx='137' cy='45' r='5'/><circle class='art-dot' cx='211' cy='19' r='4'/><text class='art-label' x='22' y='143'>DEMAND OVER TIME</text></svg>""",
        "03": """<svg viewBox='0 0 230 150' aria-hidden='true'><g class='art-grid'><path d='M20 22H210M20 60H210M20 98H210M20 136H210'/></g><rect x='28' y='89' width='20' height='47' rx='5' fill='#B9E9ED'/><rect x='60' y='72' width='20' height='64' rx='5' fill='#83D9E0'/><rect x='92' y='54' width='20' height='82' rx='5' fill='#12B8C9'/><rect x='124' y='38' width='20' height='98' rx='5' fill='#3273E8'/><rect x='156' y='22' width='20' height='114' rx='5' fill='#F16D75'/><path class='art-primary' d='M28 79L70 64L102 46L134 30L166 13L205 13'/><circle class='art-node' cx='166' cy='13' r='5'/><text class='art-label' x='25' y='147'>SKILL DEMAND RANK</text></svg>""",
        "04": """<svg viewBox='0 0 230 150' aria-hidden='true'><g stroke='#3273E8' stroke-width='1.6' fill='none' opacity='.75'><path d='M34 44L102 22L184 42L160 112L72 119L34 44M34 44L160 112M102 22L72 119M102 22L160 112M184 42L72 119'/></g><g fill='#FFFFFF' stroke='#12B8C9' stroke-width='2'><circle cx='34' cy='44' r='9'/><circle cx='102' cy='22' r='11'/><circle cx='184' cy='42' r='9'/><circle cx='160' cy='112' r='10'/><circle cx='72' cy='119' r='8'/></g><circle class='art-node' cx='102' cy='72' r='7'/><path class='art-primary' d='M34 44L102 72L184 42M72 119L102 72L160 112'/><text class='art-label' x='82' y='143'>SKILL CONNECTIONS</text></svg>""",
        "05": """<svg viewBox='0 0 230 150' aria-hidden='true'><g stroke='#3273E8' stroke-width='1.5' fill='none' opacity='.75'><path d='M32 30H198M32 75H198M32 120H198'/><path d='M68 30V120M114 30V120M160 30V120'/></g><path class='art-primary' d='M38 105C64 105 67 48 92 48S119 94 141 94S169 34 194 34'/><g fill='#FFFFFF' stroke='#12B8C9' stroke-width='2'><circle cx='38' cy='105' r='7'/><circle cx='92' cy='48' r='8'/><circle cx='141' cy='94' r='7'/><circle cx='194' cy='34' r='9'/></g><circle class='art-node' cx='114' cy='73' r='6'/><path class='art-secondary' d='M114 73L92 48M114 73L141 94M114 73L194 34'/><text class='art-label' x='64' y='143'>CAREER SKILL PATH</text></svg>""",
        "06": """<svg viewBox='0 0 230 150' aria-hidden='true'><rect x='35' y='20' width='148' height='112' rx='12' fill='#FFFFFF' stroke='#C9DCE8'/><rect x='35' y='20' width='148' height='23' rx='12' fill='#E6F4F8'/><circle cx='49' cy='31' r='3' fill='#12B8C9'/><circle cx='60' cy='31' r='3' fill='#3273E8'/><path class='art-secondary' d='M53 61H162M53 79H141M53 97H156'/><rect x='53' y='108' width='39' height='12' rx='6' fill='#DDF6F7'/><rect x='99' y='108' width='42' height='12' rx='6' fill='#E8EEFC'/><path class='art-primary' d='M25 51H198'/><circle class='art-node' cx='198' cy='51' r='5'/><text class='art-label' x='72' y='144'>JOB EVIDENCE</text></svg>""",
        "07": """<svg viewBox='0 0 230 150' aria-hidden='true'><path d='M48 18H152L183 49V130H48Z' fill='#FFFFFF' stroke='#C9DCE8' stroke-width='1.4'/><path d='M152 18V49H183' fill='#EAF5FA' stroke='#C9DCE8'/><path class='art-secondary' d='M67 67H160M67 84H148M67 101H158M67 118H126'/><path class='art-primary' d='M25 51H199'/><rect x='22' y='44' width='6' height='14' rx='2' fill='#12B8C9'><animate attributeName='y' values='38;108;38' dur='3.2s' repeatCount='indefinite'/></rect><text class='art-label' x='72' y='144'>LIVE EXTRACTION</text></svg>""",
        "08": """<svg viewBox='0 0 230 150' aria-hidden='true'><g stroke='#3273E8' stroke-width='1.5' opacity='.72'><path d='M35 40L105 20L188 42L65 112L164 119L188 42L105 20L164 119L35 40L65 112L188 42'/></g><g fill='#FFFFFF' stroke='#3273E8' stroke-width='1.5'><circle cx='35' cy='40' r='8'/><circle cx='105' cy='20' r='8'/><circle cx='188' cy='42' r='8'/><circle cx='65' cy='112' r='8'/><circle cx='164' cy='119' r='8'/></g><circle class='art-node' cx='112' cy='68' r='9'/><path class='art-primary' d='M35 40L112 68L188 42M65 112L112 68L164 119'/><text class='art-label' x='82' y='145'>GENERATIVE INTELLIGENCE</text></svg>""",
        "09": """<svg viewBox='0 0 230 150' aria-hidden='true'><rect x='40' y='30' width='130' height='95' rx='10' fill='#EAF4FA' stroke='#BFD5E3'/><rect x='29' y='20' width='130' height='95' rx='10' fill='#FFFFFF' stroke='#BFD5E3'/><path d='M29 38H159' stroke='#C9DCE8'/><path class='art-secondary' d='M49 57H139M49 74H128M49 91H139'/><path d='M134 20V58L123 51L112 58V20' fill='#F16D75'/><circle class='art-node' cx='182' cy='107' r='6'/><path class='art-primary' d='M182 28V96'/><text class='art-label' x='83' y='143'>SAVED SIGNALS</text></svg>""",
    }
    art = artworks.get(str(index).zfill(2), artworks["01"])
    st.markdown(
        f"""<div class="tp-pagehead"><div class="tp-pagecopy"><div class="tp-kicker">{kicker}</div>
        <div class="tp-page-title">{title}</div><div class="tp-page-subtitle">{description}</div></div>
        <div class="tp-page-index">WORKSPACE {str(index).zfill(2)}</div><div class="tp-page-art">{art}</div></div>""",
        unsafe_allow_html=True,
    )

def groq_chat(messages, temperature=.3, max_tokens=1600):
    if not GROQ_KEY: raise RuntimeError("Groq API key missing in .streamlit/secrets.toml")
    resp=requests.post("https://api.groq.com/openai/v1/chat/completions",headers={"Authorization":f"Bearer {GROQ_KEY}","Content-Type":"application/json"},
                      json={"model":GROQ_MODEL,"messages":messages,"temperature":temperature,"max_tokens":max_tokens},timeout=90)
    if not resp.ok: raise RuntimeError(f"Groq request failed ({resp.status_code}): {resp.text[:350]}")
    return resp.json()["choices"][0]["message"]["content"]

def clean_skill_list(value):
    """Normalize AI arrays, saved CSV strings, and JSON-encoded skill lists."""
    if isinstance(value, list):
        items = value
    elif isinstance(value, str):
        raw = value.strip()
        if raw.startswith("[") and raw.endswith("]"):
            try:
                parsed = json.loads(raw)
                items = parsed if isinstance(parsed, list) else [raw]
            except Exception:
                try:
                    parsed = ast.literal_eval(raw)
                    items = parsed if isinstance(parsed, list) else [raw]
                except Exception:
                    items = re.split(r"[,;\n]", raw.strip("[]"))
        else:
            items = re.split(r"[,;\n]", raw)
    else:
        items = []
    seen, out = set(), []
    for item in items:
        skill = re.sub(r"^[\s•*\-]+|[\s]+$", "", str(item)).strip(" '\"[]")
        if skill and skill.lower() not in seen and skill.lower() not in {"none", "not specified", "n/a", "nan", "null"}:
            seen.add(skill.lower())
            out.append(skill)
    return out


def clean_responsibilities(value):
    """Keep only meaningful responsibility text; remove search-page navigation noise."""
    if isinstance(value, str):
        items = re.split(r"[;\n•]+", value)
    elif isinstance(value, list):
        items = value
    else:
        items = []
    blocked = (
        "view all", "salary search", "report job", "upload your resume",
        "privacy policy", "terms of service", "jobs in ", "job search",
        "similar jobs", "related jobs", "apply now", "sign in", "log in",
    )
    out, seen = [], set()
    for item in items:
        text = re.sub(r"^[\s•*\-]+", "", str(item)).strip()
        low = text.lower()
        if not text or len(text) < 18 or any(token in low for token in blocked):
            continue
        if low not in seen:
            seen.add(low)
            out.append(text[:700])
    return out[:8]


def canonicalize_job_url(value):
    """Remove tracking parameters so the same posting is not saved more than once."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw.lstrip("/")
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        netloc = host
        if parts.port:
            netloc = f"{host}:{parts.port}"
        tracking = {"fbclid", "gclid", "dclid", "gbraid", "wbraid", "mc_cid", "mc_eid", "ref", "refid", "source", "from", "campaign", "tracking"}
        kept = []
        for key, val in parse_qsl(parts.query, keep_blank_values=True):
            low = key.lower()
            if low.startswith("utm_") or low in tracking:
                continue
            kept.append((key, val))
        query = urlencode(sorted(kept, key=lambda pair: (pair[0].lower(), pair[1])))
        path = parts.path.rstrip("/") or "/"
        return urlunsplit((parts.scheme.lower() or "https", netloc, path, query, ""))
    except Exception:
        return raw.split("#", 1)[0]


def is_search_results_url(url):
    """Identify search pages that can contain multiple unrelated job listings."""
    parts = urlsplit(str(url or "").lower())
    path, query = parts.path, parts.query
    return (
        ("/jobs" in path and any(k in query for k in ("q=", "query=", "keywords=")))
        or "/jobs/search" in path
        or "/job-search" in path
        or "/jobs/?" in str(url).lower()
    )


def is_missing_value(value):
    return str(value or "").strip().lower() in {"", "none", "nan", "null", "n/a", "not specified", "[]"}


def pretty_cell(value):
    """Make CSV values presentable in tables (lists readable, missing values explicit)."""
    if is_missing_value(value):
        return "Not available"
    raw = str(value).strip()
    if raw.startswith("[") and raw.endswith("]"):
        try:
            parsed = ast.literal_eval(raw)
            if isinstance(parsed, list):
                return "; ".join(str(x) for x in parsed) if parsed else "Not available"
        except Exception:
            pass
    return raw


def parse_json_from_ai(raw):
    cleaned = re.sub(r"```(?:json)?|```", "", str(raw), flags=re.I).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


def merge_duplicate_jobs(frame):
    """Merge older rows whose URLs differ only by tracking parameters."""
    merged = {}
    for _, series in frame.iterrows():
        row = {col: str(series.get(col, "") or "").strip() for col in JOB_COLUMNS}
        key = canonicalize_job_url(row.get("source_url", ""))
        if not key:
            continue
        row["source_url"] = key
        if key not in merged:
            merged[key] = row
            continue
        old = merged[key]
        for col in ("job_title", "company", "location", "experience", "analysis", "scraped_at"):
            if is_missing_value(old.get(col, "")) and not is_missing_value(row.get(col, "")):
                old[col] = row[col]
        for col, cleaner in (("skills", clean_skill_list), ("responsibilities", clean_responsibilities)):
            combined = cleaner(old.get(col, "")) + cleaner(row.get(col, ""))
            old[col] = "; ".join(dict.fromkeys(combined))
        if len(row.get("analysis", "")) > len(old.get("analysis", "")):
            old["analysis"] = row["analysis"]
    return pd.DataFrame(list(merged.values()), columns=JOB_COLUMNS)


def merge_duplicate_skills(frame):
    if frame.empty:
        return pd.DataFrame(columns=SKILL_COLUMNS)
    frame = frame.copy()
    frame["source_url"] = frame["source_url"].apply(canonicalize_job_url)
    frame["skill"] = frame["skill"].astype(str).str.strip()
    frame = frame[(frame["source_url"] != "") & (frame["skill"] != "")]
    frame["_skill_key"] = frame["skill"].str.lower()
    frame = frame.drop_duplicates(subset=["source_url", "_skill_key"], keep="last")
    return frame[SKILL_COLUMNS].reset_index(drop=True)


SKILL_VOCAB = [
    "Python", "SQL", "Java", "JavaScript", "TypeScript", "C++", "C#", "HTML", "CSS",
    "React", "Node.js", "Express", "Flask", "Django", "FastAPI", "REST API", "API",
    "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Git", "GitHub", "Linux",
    "MongoDB", "PostgreSQL", "MySQL", "NoSQL", "Redis", "Pandas", "NumPy", "Excel",
    "Power BI", "Tableau", "Machine Learning", "Deep Learning", "NLP", "TensorFlow",
    "PyTorch", "Selenium", "Web Scraping", "BeautifulSoup", "Regular Expressions", "Regex",
    "Data Analysis", "Data Processing", "Data Engineering", "Web Crawling", "CI/CD", "Agile", "Jira"
]
def skills_from_text(text):
    found, low = [], str(text).lower()
    for skill in SKILL_VOCAB:
        if re.search(r"(?<![a-z0-9])" + re.escape(skill.lower()) + r"(?![a-z0-9])", low):
            found.append(skill)
    # Job descriptions commonly write JavaScript as JS and regular expressions as regex.
    if re.search(r"\bjs\b", low) and "JavaScript" not in found:
        found.append("JavaScript")
    return clean_skill_list(found)

def extract_experience(text):
    """Return an explicit experience requirement; never infer a number."""
    patterns = [
        r"\b(?:\d+\s*[-–to]+\s*\d+|\d+\+?)\s+years?\s+(?:of\s+)?(?:relevant\s+)?experience\b",
        r"\b(?:\d+\s*[-–to]+\s*\d+|\d+\+?)\s+years?\b",
        r"\b(?:fresher|entry[- ]level|no experience required)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, str(text), re.I)
        if match:
            return match.group(0)
    return "Not specified"


def recover_saved_analysis(row):
    """Recover fields from the stored AI JSON when an older saved CSV row is incomplete."""
    try:
        raw = str(row.get("analysis", "") or "").strip()
        if not raw:
            return {}, []
        obj = parse_json_from_ai(raw)
        if not isinstance(obj, dict):
            return {}, []
        return obj, clean_skill_list(obj.get("skills", []))
    except Exception:
        return {}, []


# Migrate old saved rows, remove URL-tracking duplicates, and rebuild missing skill signals.
live_jobs = merge_duplicate_jobs(live_jobs)
live_skills = merge_duplicate_skills(live_skills)
repair_changed = False
if not live_jobs.empty:
    for idx, saved_row in live_jobs.iterrows():
        recovered, recovered_skills = recover_saved_analysis(saved_row)
        existing_experience = str(saved_row.get("experience", "")).strip()
        if is_missing_value(existing_experience):
            recovered_experience = str(recovered.get("experience") or "").strip()
            live_jobs.at[idx, "experience"] = recovered_experience if not is_missing_value(recovered_experience) else "Not specified"
            repair_changed = True
        existing_skills = clean_skill_list(saved_row.get("skills", ""))
        merged_skills = clean_skill_list(existing_skills + recovered_skills)
        if merged_skills:
            merged_value = "; ".join(merged_skills)
            if str(saved_row.get("skills", "")).strip() != merged_value:
                live_jobs.at[idx, "skills"] = merged_value
                repair_changed = True
        elif is_missing_value(saved_row.get("skills", "")):
            live_jobs.at[idx, "skills"] = "Not specified"
            repair_changed = True
        if merged_skills:
            saved_url = canonicalize_job_url(saved_row.get("source_url", ""))
            existing_signals = live_skills.loc[
                live_skills.source_url.astype(str) == saved_url, "skill"
            ].astype(str).str.lower().tolist()
            for skill in merged_skills:
                if skill.lower() not in existing_signals:
                    live_skills.loc[len(live_skills)] = {
                        "skill": skill, "source_url": saved_url,
                        "job_title": str(saved_row.get("job_title", "")),
                        "company": str(saved_row.get("company", "")),
                        "scraped_at": str(saved_row.get("scraped_at", "")),
                    }
                    existing_signals.append(skill.lower())
                    repair_changed = True
if not live_jobs.empty or not live_skills.empty:
    # Persist URL canonicalization, duplicate merging, and any repaired fields.
    persist_live_data()

# ===================== DYNAMIC LIVE MARKET / GENAI ENGINE =====================
TP_DB = DATA_DIR / "talentpulse_dynamic.sqlite"

def tp_db_init():
    with sqlite3.connect(TP_DB) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS live_jobs (url TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, experience TEXT, job_type TEXT, skills TEXT, responsibilities TEXT, source TEXT, analyzed_at TEXT)")

def tp_call_ai(prompt, system="You are TalentPulse AI. Ground all claims in supplied evidence; do not invent job details or statistics.", max_tokens=1800):
    return groq_chat([{"role":"system","content":system},{"role":"user","content":prompt}],temperature=.2,max_tokens=max_tokens)

def tp_parse_json(raw):
    raw=str(raw or "")
    try: return json.loads(raw)
    except Exception: pass
    m=re.search(r'\{.*\}',raw,re.S)
    if m:
        try: return json.loads(m.group(0))
        except Exception: pass
    return {}

def tp_search_web(query, limit=8):
    if not FIRECRAWL_KEY: return [], "FIRECRAWL_API_KEY is missing in .streamlit/secrets.toml"
    try:
        resp=requests.post("https://api.firecrawl.dev/v2/search",headers={"Authorization":f"Bearer {FIRECRAWL_KEY}","Content-Type":"application/json"},json={"query":query,"limit":limit,"scrapeOptions":{"formats":["markdown"]}},timeout=90)
        resp.raise_for_status(); payload=resp.json()
        results=payload.get("data",[])
        if isinstance(results,dict): results=results.get("web",[]) or results.get("results",[])
        if not results: results=payload.get("web",[]) or payload.get("results",[])
        out=[]
        for item in results or []:
            if not isinstance(item,dict): continue
            meta=item.get("metadata") or {}
            out.append({"title":item.get("title") or meta.get("title") or "Job result", "url":item.get("url") or item.get("link") or meta.get("sourceURL") or "", "snippet":item.get("description") or item.get("snippet") or item.get("markdown") or item.get("content") or "", "source":item.get("source") or meta.get("source") or "Web"})
        return out,None
    except Exception as exc: return [],f"Live search failed: {exc}"

def tp_scrape(url):
    if not FIRECRAWL_KEY or not url: return ""
    try:
        r=requests.post("https://api.firecrawl.dev/v2/scrape",headers={"Authorization":f"Bearer {FIRECRAWL_KEY}","Content-Type":"application/json"},json={"url":url,"formats":["markdown"]},timeout=75)
        r.raise_for_status(); data=r.json().get("data",{})
        return (data.get("markdown") or data.get("content") or "")[:10000]
    except Exception: return ""

def tp_analyze_job(source, title_hint=""):
    text=source.get("content","") or source.get("snippet","")
    prompt=f"Extract a single job listing from the source. Return ONLY JSON keys title, company, location, experience, job_type, skills (array), responsibilities (array). Use empty values when missing, do not infer. Title hint: {title_hint}. URL: {source.get('url','')}\nSOURCE:\n{text[:9000]}"
    data=tp_parse_json(tp_call_ai(prompt,system="You extract job posting facts precisely. Return valid JSON only."))
    return {"title":str(data.get("title") or title_hint or "Job title not detected" ,),"company":str(data.get("company") or "Not specified"),"location":str(data.get("location") or "Not specified"),"experience":str(data.get("experience") or "Not specified"),"job_type":str(data.get("job_type") or "Not specified"),"skills":clean_skill_list(data.get("skills",[])),"responsibilities":clean_responsibilities(data.get("responsibilities",[])),"url":source.get("url", ""),"source":source.get("source","Web search"),"snippet":text[:3500]}

def tp_live_search(query, limit):
    found,err=tp_search_web(query,limit)
    if err: return [],err
    jobs=[]; seen=set()
    for item in found:
        url=item.get("url","")
        if not url or url in seen: continue
        seen.add(url)
        content=tp_scrape(url) or item.get("snippet","")
        # Keep search snippets usable when Firecrawl cannot scrape individual pages.
        if not content.strip(): content=item.get("snippet","")
        job=tp_analyze_job({**item,"content":content},item.get("title",""))
        jobs.append(job)
    return jobs,None

def tp_save_jobs(jobs):
    tp_db_init(); stamp=datetime.now().isoformat(timespec="seconds")
    with sqlite3.connect(TP_DB) as conn:
        for job in jobs:
            if not job.get("url"): continue
            conn.execute("INSERT OR REPLACE INTO live_jobs(url,title,company,location,experience,job_type,skills,responsibilities,source,analyzed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(job["url"],job.get("title"),job.get("company"),job.get("location"),job.get("experience"),job.get("job_type"),json.dumps(job.get("skills",[])),json.dumps(job.get("responsibilities",[])),job.get("source"),stamp))

def tp_saved_jobs():
    tp_db_init()
    with sqlite3.connect(TP_DB) as conn: df=pd.read_sql_query("SELECT * FROM live_jobs ORDER BY analyzed_at DESC",conn)
    if not df.empty:
        df["skills_list"]=df.skills.apply(lambda s: json.loads(s) if s else [])
    return df


tp_db_init()

# ===================== NAV =====================
st.sidebar.markdown("""<div class="tp-brand-lockup" style="margin:.1rem 0 1.25rem .15rem">
  <div class="tp-brand-mark">∿</div><div><div class="tp-brand-name" style="color:#FFFFFF">TalentPulse <span>AI</span></div>
  <div class="tp-brand-tag" style="color:#A8C2D5">SKILL DEMAND INTELLIGENCE</div></div></div>""", unsafe_allow_html=True)
nav_pages = ["Overview", "Historical Trends", "Current Skill Demand", "Skill Connections", "Career Intelligence", "Job Postings", "Live Job Scraper", "GenAI Insights", "Saved Live Jobs"]
nav_icons = {
    "Overview": "◉   Market Overview",
    "Historical Trends": "↗   Skill Evolution",
    "Current Skill Demand": "▥   Demand Monitor",
    "Skill Connections": "⌘   Skill Connections",
    "Career Intelligence": "✦   Career Intelligence",
    "Job Postings": "▤   Job Evidence",
    "Live Job Scraper": "⌁   Live Extraction",
    "GenAI Insights": "✳   AI Intelligence",
    "Saved Live Jobs": "▣   Saved Signals",
}
page = st.sidebar.radio("WORKSPACE", nav_pages, format_func=lambda value: nav_icons.get(value, value))
st.sidebar.markdown("<div style='height:1px;background:linear-gradient(90deg,#12B8C9,rgba(255,255,255,.10),transparent);margin:.9rem 0 1rem'></div>", unsafe_allow_html=True)
st.sidebar.markdown("<div style='font:700 .62rem IBM Plex Mono;color:#7EE7E9;letter-spacing:.15em'>DATA SOURCES</div>", unsafe_allow_html=True)
st.sidebar.caption("Historical window · 2023")
st.sidebar.caption(f"Base postings · {len(postings):,}")
st.sidebar.caption(f"Saved live jobs · {len(live_jobs):,}")
st.sidebar.markdown("<div style='height:1px;background:rgba(255,255,255,.12);margin:1.05rem 0 .75rem'></div><div class='tp-brand-tag' style='color:#9AB2C5'>WORKFORCE SIGNAL ENGINE / LOCAL</div>", unsafe_allow_html=True)
st.markdown("""<div class="tp-masthead">
  <div class="tp-mast-context">
    <span class="tp-mast-context-mark">∿</span>
    <div class="tp-mast-context-copy">
      <div class="tp-mast-context-title">WORKFORCE INTELLIGENCE</div>
      <div class="tp-mast-context-sub">SKILL DEMAND MONITOR <span>/</span> RESEARCH WORKSPACE</div>
    </div>
  </div>
  <div class="tp-mast-status"><span class="tp-status-dot"></span><span>INTELLIGENCE ENGINE READY</span><i>/</i><strong>LOCAL DATA MODE</strong></div>
</div>
<div class="tp-global-strip">
  <div class="tp-global-lead"><span class="tp-global-pulse"></span><strong>WORKFORCE SIGNALS</strong><span class="tp-global-description">Discover skills. Connect demand. Find momentum.</span></div>
  <div class="tp-global-topics"><span>JOB EVIDENCE</span><b>/</b><span>SKILL NETWORK</span><b>/</b><span>CAREER INTELLIGENCE</span><b>/</b><span>HISTORICAL MOVEMENT</span><b>/</b><span>GENERATIVE INSIGHTS</span></div>
</div>""", unsafe_allow_html=True)

# Dynamic job-market evidence is optional and does not alter the original visual theme.
with st.expander("Dynamic job market search · GenAI evidence", expanded=False):
    d1,d2,d3=st.columns(3)
    with d1: tp_role=st.text_input("Live target role",value=st.session_state.get("tp_role","Software Developer"),key="tp_role_search")
    with d2: tp_location=st.text_input("Live location",value=st.session_state.get("tp_location","India"),key="tp_location_search")
    with d3: tp_count=st.slider("Live results to analyze",3,10,5,key="tp_result_count")
    tp_extra=st.text_input("Keywords / skills (optional)",placeholder="Python, AWS, SQL",key="tp_extra_search")
    tp_query=f"{tp_role} jobs {tp_location} {tp_extra} job description skills requirements".strip()
    if st.button("Search live job market with GenAI",key="tp_run_live_search",type="primary"):
        with st.spinner("Retrieving job evidence and extracting skills with GenAI. This may take a few minutes..."):
            fresh_jobs,tp_err=tp_live_search(tp_query,tp_count)
        if tp_err: st.error(tp_err)
        else:
            st.session_state.tp_live_jobs=fresh_jobs
            st.session_state.tp_live_query=tp_query
            st.session_state.tp_live_timestamp=datetime.now().strftime("%d %b %Y · %H:%M")
            st.success(f"Analyzed {len(fresh_jobs)} live search results. Results depend on source availability and may contain incomplete postings.")
    if st.session_state.get("tp_live_jobs"):
        live_now=st.session_state.tp_live_jobs
        st.caption(f"Last refresh: {st.session_state.get('tp_live_timestamp','')} · Query: {st.session_state.get('tp_live_query','')}")
        if st.button("Save current results to local database",key="tp_save_search_results"):
            tp_save_jobs(live_now); st.success("Saved the analyzed live results locally.")
        for ji,j in enumerate(live_now,1):
            with st.container(border=True):
                st.markdown(f"**{ji}. {j.get('title','Job posting')}**")
                st.caption(f"{j.get('company','Not specified')} · {j.get('location','Not specified')} · {j.get('experience','Not specified')}")
                if j.get("skills"): st.write("**Extracted skills:**",", ".join(j["skills"]))
                if j.get("responsibilities"): st.write("**Responsibilities:**", " · ".join(j["responsibilities"][:4]))
                if j.get("url"): st.markdown(f"[View source posting]({j['url']})")


# ===================== OVERVIEW =====================
if page=="Overview":
    page_header("01 / MARKET PULSE", "Market Overview", "A high-level view of how technical skill demand is moving across the available datasets.", "01")
    st.markdown("""<div class="tp-overview-hero">
      <div class="tp-overview-copy">
        <div class="tp-overview-eyebrow">TALENT MARKET / SIGNAL OVERVIEW</div>
        <div class="tp-overview-title">Discover the skills behind tomorrow's work.</div>
        <div class="tp-overview-sub">Follow demand as it moves, uncover the skills employers seek together, and turn real job evidence into grounded career intelligence.</div>
      </div>
      <div class="tp-hero-wave" aria-hidden="true">
        <svg viewBox="0 0 290 112" xmlns="http://www.w3.org/2000/svg">
          <g stroke="#B5EAF0" stroke-width=".7" opacity=".25"><path d="M8 20H280M8 55H280M8 90H280M45 8V104M105 8V104M165 8V104M225 8V104"/></g>
          <path class="wave-line wave-glow" stroke="#7EE7E9" d="M8 72C29 72 34 58 50 58S70 82 88 82S111 26 130 26S150 74 169 74S191 45 210 45S231 63 250 63S268 39 282 39"/>
          <path class="wave-line" stroke="#F2B84B" opacity=".9" d="M8 90C31 90 33 80 50 80S70 61 88 61S111 94 130 94S150 57 169 57S191 82 210 82S232 56 250 56S269 76 282 76"/>
          <circle cx="130" cy="26" r="4.5" fill="#F2B84B"><animate attributeName="r" values="3;6;3" dur="2.6s" repeatCount="indefinite"/></circle>
          <circle cx="210" cy="45" r="4" fill="#7EE7E9"><animate attributeName="r" values="2.5;5;2.5" dur="2.1s" repeatCount="indefinite"/></circle>
          <path d="M130 26L158 9H202" stroke="#F2B84B" stroke-width="1" stroke-dasharray="3 4" opacity=".8"/>
          <text x="205" y="11" fill="#F2B84B" font-family="IBM Plex Mono" font-size="7">DEMAND PEAK</text>
        </svg>
      </div>
    </div>""", unsafe_allow_html=True)
    rising_n=historical.loc[historical.trend.astype(str).str.lower()=="rising","skill"].nunique()
    stable_n=historical.loc[historical.trend.astype(str).str.lower()=="stable","skill"].nunique()
    declining_n=historical.loc[historical.trend.astype(str).str.lower()=="declining","skill"].nunique()
    cols=st.columns(5)
    cols[0].metric("Historical records",f"{len(historical):,}");cols[1].metric("Skills tracked",f"{historical.skill.nunique():,}");cols[2].metric("Rising skills",rising_n);cols[3].metric("Base job postings",f"{len(postings):,}");cols[4].metric("Live jobs saved",f"{len(live_jobs):,}")
    left,right=st.columns(2)
    with left:
        counts=historical.trend.value_counts().reset_index();counts.columns=["Trend","Count"]
        fig=px.pie(counts,names="Trend",values="Count",hole=.62,title="Historical Trend Distribution",color="Trend",color_discrete_map={"Rising":"#12B8C9","Stable":"#3273E8","Declining":"#F16D75"})
        st.plotly_chart(chart_style(fig,360),use_container_width=True)
    with right:
        top=current.nlargest(10,"job_count").sort_values("job_count")
        fig=px.bar(top,x="job_count",y="skill",orientation="h",title="Top 10 Skills in Current Snapshot",color="job_count",color_continuous_scale=["#F2B84B","#3273E8","#12B8C9"])
        st.plotly_chart(chart_style(fig,360),use_container_width=True)
    st.subheader("Historical Trend Summary")
    summary=historical.groupby("trend",dropna=False).agg(Skills=("skill","nunique"),Average_Change_PP=("change_pp","mean")).reset_index()
    st.dataframe(summary,use_container_width=True,hide_index=True)
    st.info("Historical and current datasets have different collection periods and methods. The live scrape sample is small and is not a representative labor-market survey.")

# ===================== HISTORICAL TRENDS =====================
elif page=="Historical Trends":
    page_header("02 / SIGNAL HISTORY", "Historical Skill Trends", "Compare early and late demand to identify skills gaining momentum, holding steady, or losing share.", "02")
    col1,col2=st.columns(2)
    with col1: trend_filter=st.selectbox("Trend category",["All","Rising","Stable","Declining"])
    with col2: search=st.text_input("Search skill",placeholder="Type a skill name")
    view=historical.copy()
    if trend_filter!="All": view=view[view.trend.str.lower()==trend_filter.lower()]
    if search: view=view[view.skill.astype(str).str.contains(search,case=False,na=False)]
    st.metric("Skills displayed",view.skill.nunique())
    if not view.empty:
        fig=px.bar(view.sort_values("change_pp"),x="change_pp",y="skill",orientation="h",color="trend",color_discrete_map={"Rising":"#12B8C9","Stable":"#3273E8","Declining":"#F16D75"},title="Change in Skill Demand (Percentage Points)",hover_data=[c for c in ["early_demand","late_demand"] if c in view.columns])
        st.plotly_chart(chart_style(fig,max(450,len(view)*20)),use_container_width=True)
        st.dataframe(view.sort_values("change_pp",ascending=False),use_container_width=True,hide_index=True)
        st.download_button("Download filtered historical trends",view.to_csv(index=False),"historical_skill_trends_filtered.csv","text/csv")
    else: st.info("No matching skills found.")

# ===================== CURRENT SKILL DEMAND =====================
elif page=="Current Skill Demand":
    page_header("03 / LIVE SNAPSHOT", "Current Skill Demand", "Explore the latest collected job-posting sample. This snapshot is separate from the 2023 historical comparison.", "03")
    st.caption("This is a limited current snapshot, separate from the 2023 historical comparison.")
    if current.empty:
        st.warning("No current skill-demand records are available in the dataset.")
    else:
        n = max(1, min(30, len(current)))
        top_n = st.slider("Number of skills to chart", min_value=1, max_value=n, value=n)
        top = current.nlargest(top_n, "job_count").sort_values("job_count")
        fig = px.bar(top, x="job_count", y="skill", orientation="h", color="demand_percent", color_continuous_scale=["#F2B84B","#3273E8","#12B8C9"], title=f"Top {top_n} Skills", hover_data=["demand_percent"])
        st.plotly_chart(chart_style(fig, max(450, top_n * 25)), use_container_width=True)
        st.subheader("Dataset Skills")
        st.dataframe(current.sort_values("job_count", ascending=False), use_container_width=True, hide_index=True)
        st.download_button("Download current demand CSV", current.to_csv(index=False), "current_skill_demand.csv", "text/csv")
    if not live_skills.empty:
        st.subheader("🌐 Skill Signals from Live Scraped Jobs (separate sample)")
        live_counts=live_skills.groupby("skill",as_index=False).agg(Job_Mentions=("source_url","nunique")).sort_values("Job_Mentions",ascending=False)
        fig=px.bar(live_counts.head(20).sort_values("Job_Mentions"),x="Job_Mentions",y="skill",orientation="h",title="Skills found in analyzed live job postings",color="Job_Mentions",color_continuous_scale=["#F2B84B","#3273E8","#12B8C9"])
        st.plotly_chart(chart_style(fig,max(420,len(live_counts.head(20))*25)),use_container_width=True)
        st.caption("Live scraped mentions are not merged into original snapshot counts.")
        st.dataframe(live_counts,use_container_width=True,hide_index=True)
        st.download_button("Download live skill signals",live_skills.to_csv(index=False),"talentpulse_live_skill_signals.csv","text/csv")
    else: st.info("Analyze and save a job posting in Live Job Scraper to collect live skill signals here.")

# ===================== SKILL CONNECTIONS =====================
elif page == "Skill Connections":
    page_header("04 / SKILL NETWORK", "Skill Connections & Combinations", "Discover which technical skills repeatedly appear together in the same job postings, using the original job dataset.", "04")
    roles = ["All roles"]
    if "job_title_short" in jobs.columns:
        roles += sorted([str(x) for x in jobs["job_title_short"].dropna().unique() if str(x).strip()])
    filter_col1, filter_col2 = st.columns(2)
    with filter_col1:
        chosen_role = st.selectbox("Explore a career area", roles, key="skill_network_role")
    country_values = sorted(jobs["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if "job_country" in jobs.columns else []
    with filter_col2:
        chosen_country = st.selectbox("Filter by country", ["All countries"] + country_values, key="skill_network_country")
    pairs, skill_counts, analyzed_jobs = build_skill_pair_data(jobs, chosen_role, chosen_country)
    if pairs.empty:
        st.warning("Skill-combination data is unavailable. Check that jobs_cleaned.csv contains a job_skills column.")
    else:
        top_pairs = pairs.head(25).copy()
        connected_skills = set(top_pairs["skill_1"]).union(set(top_pairs["skill_2"]))
        m1, m2, m3 = st.columns(3)
        m1.metric("Postings with 2+ skills", f"{analyzed_jobs:,}")
        m2.metric("Unique skills connected", f"{len(connected_skills):,}")
        m3.metric("Skill pairs discovered", f"{len(pairs):,}")
        st.caption("A pair is counted when both skills appear in the same job posting. This measures co-occurrence, not proof that one skill causes demand for another.")
        import math
        import plotly.graph_objects as go
        net_pairs = top_pairs.head(18)
        nodes = sorted(set(net_pairs["skill_1"]).union(set(net_pairs["skill_2"])))
        node_counts = {s: int(skill_counts.get(s, 0)) for s in nodes}
        pos = {s: (1.45 * math.cos(2 * math.pi * i / max(1, len(nodes))), 1.05 * math.sin(2 * math.pi * i / max(1, len(nodes)))) for i, s in enumerate(nodes)}
        fig = go.Figure()
        for row in net_pairs.itertuples(index=False):
            x0, y0 = pos[row.skill_1]; x1, y1 = pos[row.skill_2]
            fig.add_trace(go.Scatter(x=[x0, x1, None], y=[y0, y1, None], mode="lines",
                line=dict(width=1 + min(4, row.jobs_together / max(1, net_pairs.jobs_together.max()) * 4), color="rgba(50,115,232,.30)"),
                hoverinfo="skip", showlegend=False))
        sizes = [16 + 12 * (node_counts[s] / max(node_counts.values())) for s in nodes]
        fig.add_trace(go.Scatter(x=[pos[s][0] for s in nodes], y=[pos[s][1] for s in nodes], mode="markers+text",
            text=[s for s in nodes], textposition="middle center", textfont=dict(family="Inter", size=10, color="#17334D"),
            marker=dict(size=sizes, color=[node_counts[s] for s in nodes], colorscale=[[0,"#B8EDF0"],[.55,"#12B8C9"],[1,"#3273E8"]],
                        line=dict(color="#FFFFFF", width=2), showscale=True, colorbar=dict(title="Job<br>mentions", tickfont=dict(color="#657C90"))),
            customdata=[[node_counts[s]] for s in nodes], hovertemplate="<b>%{text}</b><br>Job mentions: %{customdata[0]}<extra></extra>", showlegend=False))
        fig.update_layout(title="Skill co-occurrence network · top combinations", height=510, paper_bgcolor="rgba(255,255,255,0)", plot_bgcolor="rgba(255,255,255,0)",
            margin=dict(l=20,r=20,t=60,b=20), font=dict(family="Inter",color="#17334D"), xaxis=dict(visible=False), yaxis=dict(visible=False,scaleanchor="x",scaleratio=1),
            hoverlabel=dict(bgcolor="#102A43",font=dict(color="#FFFFFF")))
        left, right = st.columns([1.25, 1])
        with left:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        with right:
            st.subheader("Most common skill combinations")
            st.dataframe(top_pairs.rename(columns={"skill_1":"Skill A","skill_2":"Skill B","jobs_together":"Jobs together"}), use_container_width=True, hide_index=True)
            st.download_button("Download skill combinations", pairs.to_csv(index=False), "talentpulse_skill_combinations.csv", "text/csv")
        st.subheader("Role-specific skill profile")
        role_counts = pd.DataFrame([{"Skill": s, "Job postings": int(n)} for s,n in skill_counts.most_common(15)])
        if not role_counts.empty:
            fig2 = px.bar(role_counts.sort_values("Job postings"), x="Job postings", y="Skill", orientation="h", title=f"Most mentioned skills · {chosen_role}", color="Job postings", color_continuous_scale=["#B8EDF0", "#12B8C9", "#3273E8"])
            st.plotly_chart(chart_style(fig2, max(380, len(role_counts)*27)), use_container_width=True)
            st.caption("Role and country filters use job_title_short and job_country in jobs_cleaned.csv.")

# ===================== CAREER INTELLIGENCE =====================
elif page == "Career Intelligence":
    page_header("05 / CAREER INTELLIGENCE", "Career & Country Intelligence", "Turn job-market evidence into a role-specific skill gap, demand-weighted readiness score, and practical learning plan.", "05")

    role_values = sorted(jobs["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if "job_title_short" in jobs.columns else []
    country_values = sorted(jobs["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if "job_country" in jobs.columns else []
    if not role_values or not country_values:
        st.warning("Career analysis requires job_title_short and job_country in jobs_cleaned.csv.")
    else:
        preferred_role = "Data Engineer" if "Data Engineer" in role_values else role_values[0]
        preferred_country = "India" if "India" in country_values else country_values[0]
        control1, control2 = st.columns([1, 1])
        with control1:
            selected_role = st.selectbox("Target career", role_values, index=role_values.index(preferred_role), key="career_target_role")
        with control2:
            selected_country = st.selectbox("Target country", country_values, index=country_values.index(preferred_country), key="career_target_country")
        user_skills_text = st.text_input(
            "Your existing skills (comma-separated)",
            value="python, sql, java",
            placeholder="For example: Python, SQL, Java",
            help="Enter skills you already know. The comparison uses the top 15 skills demanded for the selected role and country.",
            key="career_user_skills",
        )
        st.caption("The prefilled Python, SQL and Java skills are the example profile from your original notebook. Replace them with your own skills.")
        user_skills = {x.lower() for x in clean_skill_list(user_skills_text)}
        career_jobs = jobs[
            jobs["job_title_short"].fillna("").astype(str).str.strip().eq(selected_role)
            & jobs["job_country"].fillna("").astype(str).str.strip().eq(selected_country)
        ].copy()
        all_role_jobs = jobs[jobs["job_title_short"].fillna("").astype(str).str.strip().eq(selected_role)].copy()
        career_profile = build_career_skill_profile(career_jobs)
        global_profile = build_career_skill_profile(all_role_jobs)

        if career_jobs.empty or career_profile.empty:
            st.warning(f"No skill-bearing job postings were found for {selected_role} in {selected_country}. Choose another career or country.")
        else:
            required_profile = career_profile.head(15).copy()
            required_skills = set(required_profile["skill"].astype(str).str.lower())
            known_dataset_skills = set(career_profile["skill"].astype(str).str.lower())
            matched = required_skills.intersection(user_skills)
            missing = required_skills.difference(user_skills)
            unrecognized = user_skills.difference(known_dataset_skills)
            basic_match = (len(matched) / len(required_skills) * 100) if required_skills else 0.0
            required_demand = float(required_profile["job_postings"].sum())
            matched_demand = float(required_profile.loc[required_profile["skill"].str.lower().isin(matched), "job_postings"].sum())
            weighted_readiness = (matched_demand / required_demand * 100) if required_demand else 0.0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Matching job postings", f"{len(career_jobs):,}")
            k2.metric("Skills in career profile", f"{career_profile.skill.nunique():,}")
            k3.metric("Top-15 skill match", f"{basic_match:.1f}%")
            k4.metric("Demand-weighted readiness", f"{weighted_readiness:.1f}%")
            st.caption("Readiness is a dataset-based coverage indicator, not a validated prediction of hiring probability or actual career readiness.")

            fit_tab, compare_tab, country_tab, monthly_tab = st.tabs([
                "Skill Gap & Roadmap", "Career Comparison", "Country vs Global", "Monthly Momentum"
            ])

            with fit_tab:
                st.subheader(f"Demand profile · {selected_role} in {selected_country}")
                chart_data = required_profile.copy()
                chart_data["Status"] = chart_data["skill"].str.lower().apply(lambda x: "Already have" if x in matched else "To learn")
                fig = px.bar(
                    chart_data.sort_values("job_postings"), x="job_postings", y="skill", orientation="h",
                    color="Status", color_discrete_map={"Already have": "#12B8C9", "To learn": "#3273E8"},
                    title="Top 15 skills required by this career",
                    hover_data={"demand_percent": ":.1f", "Status": True},
                )
                st.plotly_chart(chart_style(fig, max(430, len(chart_data) * 27)), use_container_width=True)

                left, right = st.columns(2)
                with left:
                    st.markdown("#### Skills you already have")
                    matched_rows = required_profile[required_profile.skill.str.lower().isin(matched)][["skill", "job_postings", "demand_percent"]]
                    if matched_rows.empty:
                        st.info("Enter your existing skills above to see the skills that match this career.")
                    else:
                        st.dataframe(matched_rows.rename(columns={"skill":"Skill", "job_postings":"Job postings", "demand_percent":"Demand (%)"}), use_container_width=True, hide_index=True)
                with right:
                    st.markdown("#### Skills to prioritize")
                    missing_rows = required_profile[required_profile.skill.str.lower().isin(missing)][["skill", "job_postings", "demand_percent"]].sort_values("job_postings", ascending=False)
                    if missing_rows.empty:
                        st.success("Your entered skills cover all skills in this top-15 profile.")
                    else:
                        st.dataframe(missing_rows.rename(columns={"skill":"Skill", "job_postings":"Job postings", "demand_percent":"Demand (%)"}), use_container_width=True, hide_index=True)
                if unrecognized:
                    st.caption("Not found in this selected career profile: " + ", ".join(sorted(unrecognized)))

                st.subheader("Priority-based skill recommendations")
                recommendations = required_profile[required_profile.skill.str.lower().isin(missing)].sort_values("job_postings", ascending=False).head(5).copy()
                if recommendations.empty:
                    st.success("No missing skills remain in the top-15 career profile based on the skills you entered.")
                else:
                    recommendations.insert(0, "Priority", range(1, len(recommendations) + 1))
                    st.dataframe(recommendations.rename(columns={"skill":"Recommended skill", "job_postings":"Job postings", "demand_percent":"Demand (%)"}), use_container_width=True, hide_index=True)
                    lead = recommendations.iloc[0]
                    st.info(f"Market signal: {lead['skill'].title()} is the highest-demand missing skill in this selected sample, appearing in {int(lead['job_postings']):,} of {len(career_jobs):,} postings ({lead['demand_percent']:.1f}%).")

                st.subheader("Suggested learning roadmap")
                st.caption("The stages are a practical grouping of missing skills for planning. They are not automatically inferred prerequisites; follow the order that fits your background.")
                roadmap = required_profile[required_profile.skill.str.lower().isin(missing)].copy()
                if roadmap.empty:
                    st.success("Your top-15 skill profile is fully matched based on the skills you entered.")
                else:
                    roadmap["Learning stage"] = roadmap["skill"].apply(skill_learning_stage)
                    stage_order = ["Stage 1 · Foundations", "Stage 2 · Data & processing tools", "Stage 3 · Cloud & platforms", "Stage 4 · Role specialization"]
                    for stage in stage_order:
                        stage_rows = roadmap[roadmap["Learning stage"] == stage].sort_values("job_postings", ascending=False)
                        if not stage_rows.empty:
                            with st.expander(stage, expanded=(stage == stage_order[0])):
                                for row in stage_rows.itertuples(index=False):
                                    st.markdown(f"**{row.skill.title()}** · {int(row.job_postings)} postings · {row.demand_percent:.1f}% of selected postings")

                if GROQ_KEY:
                    if st.button("Generate personalized AI career insight", type="primary", key="career_ai_insight"):
                        context = (
                            f"Career: {selected_role}; country: {selected_country}; postings analyzed: {len(career_jobs)}.\n"
                            f"Top 15 skill profile (skill, postings, percent):\n{required_profile.to_string(index=False)}\n"
                            f"User-entered skills: {sorted(user_skills)}\nMatched: {sorted(matched)}\nMissing: {sorted(missing)}\n"
                            f"Demand-weighted coverage: {weighted_readiness:.1f}% (not a hiring-probability prediction)."
                        )
                        try:
                            with st.spinner("Generating a career insight from the selected market evidence..."):
                                insight = groq_chat([
                                    {"role":"system", "content":"You are TalentPulse AI, a career skill intelligence assistant. Use only the supplied dataset facts for numerical claims. Clearly mention the selected role, country, and sample size. Explain the highest-priority missing skills and suggest a practical learning order. Do not claim that the readiness score predicts hiring success. Distinguish evidence from advice.\n\nDATA:\n" + context},
                                    {"role":"user", "content":"Give me a concise personalized career skill analysis and a practical next-step learning plan."},
                                ], temperature=.3, max_tokens=1100)
                            st.session_state["career_ai_insight_result"] = insight
                        except Exception as exc:
                            st.error(f"Career insight could not be generated: {exc}")
                    if st.session_state.get("career_ai_insight_result"):
                        st.markdown("#### TalentPulse AI career insight")
                        st.markdown(st.session_state["career_ai_insight_result"])
                else:
                    st.caption("For a personalized AI narrative, configure GROQ_API_KEY in .streamlit/secrets.toml. The skill-match and recommendation calculations work without the API.")

            with compare_tab:
                st.subheader("Compare two careers in the same country")
                other_roles = [r for r in role_values if r != selected_role]
                if not other_roles:
                    st.info("At least two career roles are required for comparison.")
                else:
                    default_other = "Data Analyst" if "Data Analyst" in other_roles else other_roles[0]
                    compare_role = st.selectbox("Compare against", other_roles, index=other_roles.index(default_other), key="career_compare_role")
                    role_a = jobs[
                        jobs["job_title_short"].fillna("").astype(str).str.strip().eq(selected_role)
                        & jobs["job_country"].fillna("").astype(str).str.strip().eq(selected_country)
                    ]
                    role_b = jobs[
                        jobs["job_title_short"].fillna("").astype(str).str.strip().eq(compare_role)
                        & jobs["job_country"].fillna("").astype(str).str.strip().eq(selected_country)
                    ]
                    profile_a, profile_b = build_career_skill_profile(role_a), build_career_skill_profile(role_b)
                    if role_a.empty or role_b.empty:
                        st.warning(f"Not enough postings to compare both roles in {selected_country}. Choose another country or role.")
                    else:
                        st.caption(f"{selected_role}: {len(role_a):,} postings · {compare_role}: {len(role_b):,} postings")
                        skills_a = set(profile_a.head(10).skill)
                        skills_b = set(profile_b.head(10).skill)
                        compare_skills = sorted(skills_a | skills_b)
                        rows = []
                        for label, profile, denominator in [(selected_role, profile_a, len(role_a)), (compare_role, profile_b, len(role_b))]:
                            pmap = profile.set_index("skill").to_dict("index")
                            for skill in compare_skills:
                                rec = pmap.get(skill, {"job_postings": 0, "demand_percent": 0})
                                rows.append({"Career": label, "Skill": skill, "Job postings": int(rec["job_postings"]), "Demand share (%)": round(rec["job_postings"] / denominator * 100, 2)})
                        compare_frame = pd.DataFrame(rows)
                        fig = px.bar(compare_frame, x="Skill", y="Demand share (%)", color="Career", barmode="group", title="Share of postings mentioning each skill", hover_data=["Job postings"])
                        fig.update_layout(xaxis_tickangle=-35)
                        st.plotly_chart(chart_style(fig, 470), use_container_width=True)
                        st.dataframe(compare_frame.pivot(index="Skill", columns="Career", values="Job postings").fillna(0).reset_index(), use_container_width=True, hide_index=True)

            with country_tab:
                st.subheader(f"Global footprint · {selected_role}")
                country_counts = all_role_jobs["job_country"].fillna("Unknown").astype(str).str.strip().value_counts().head(10).rename_axis("Country").reset_index(name="Job postings")
                country_counts = country_counts[country_counts["Country"].ne("")]
                if not country_counts.empty:
                    country_fig = px.bar(country_counts.sort_values("Job postings"), x="Job postings", y="Country", orientation="h", title="Top 10 countries by postings for this career", color="Job postings", color_continuous_scale=["#B8EDF0", "#12B8C9", "#3273E8"])
                    st.plotly_chart(chart_style(country_fig, 390), use_container_width=True)

                st.subheader(f"{selected_country} compared with global {selected_role} demand")
                selected_profile = career_profile.copy()
                global_profile = build_career_skill_profile(all_role_jobs)
                global_jobs_n = len(all_role_jobs)
                country_skills = set(selected_profile.head(12).skill)
                global_skills = set(global_profile.head(12).skill)
                compare_skills = sorted(country_skills | global_skills)
                local_map = selected_profile.set_index("skill").to_dict("index")
                global_map = global_profile.set_index("skill").to_dict("index")
                geo_rows = []
                for skill in compare_skills:
                    local_count = int(local_map.get(skill, {}).get("job_postings", 0))
                    global_count = int(global_map.get(skill, {}).get("job_postings", 0))
                    geo_rows.append({"Skill": skill, "Market": selected_country, "Job postings": local_count, "Demand share (%)": round(local_count / len(career_jobs) * 100, 2) if len(career_jobs) else 0})
                    geo_rows.append({"Skill": skill, "Market": "Global dataset", "Job postings": global_count, "Demand share (%)": round(global_count / global_jobs_n * 100, 2) if global_jobs_n else 0})
                geo_frame = pd.DataFrame(geo_rows)
                fig = px.bar(geo_frame, x="Skill", y="Demand share (%)", color="Market", barmode="group", title="Demand share by job-posting sample", hover_data=["Job postings"])
                fig.update_layout(xaxis_tickangle=-35)
                st.plotly_chart(chart_style(fig, 470), use_container_width=True)
                st.caption(f"Country sample: {len(career_jobs):,} postings · Global role sample: {global_jobs_n:,} postings. The global dataset includes {selected_country}; this is a reference comparison, not an independent market split.")
                st.dataframe(geo_frame, use_container_width=True, hide_index=True)

                outside_jobs = all_role_jobs[all_role_jobs["job_country"].fillna("").astype(str).str.strip().ne(selected_country)]
                outside_profile = build_career_skill_profile(outside_jobs)
                outside_map = outside_profile.set_index("skill").to_dict("index") if not outside_profile.empty else {}
                local_profile_map = career_profile.set_index("skill").to_dict("index")
                advantage_rows = []
                for skill in sorted(set(local_profile_map) | set(outside_map)):
                    local_count = int(local_profile_map.get(skill, {}).get("job_postings", 0))
                    outside_count = int(outside_map.get(skill, {}).get("job_postings", 0))
                    local_share = (local_count / len(career_jobs) * 100) if len(career_jobs) else 0
                    outside_share = (outside_count / len(outside_jobs) * 100) if len(outside_jobs) else 0
                    advantage_rows.append({"Skill":skill, "Country share (%)":round(local_share,2), "Other-country share (%)":round(outside_share,2), "Difference (pp)":round(local_share-outside_share,2), "Country postings":local_count, "Other-country postings":outside_count})
                advantage = pd.DataFrame(advantage_rows)
                if not advantage.empty and len(outside_jobs):
                    advantage = advantage.sort_values("Difference (pp)", ascending=False)
                    st.subheader("Skills with higher relative demand in the selected country")
                    advantage_top = advantage.head(10).sort_values("Difference (pp)")
                    advantage_fig = px.bar(advantage_top, x="Difference (pp)", y="Skill", orientation="h", title="Country demand-share advantage vs other countries", color="Difference (pp)", color_continuous_scale=["#F16D75", "#DCEAF3", "#12B8C9"], hover_data=["Country share (%)", "Other-country share (%)", "Country postings", "Other-country postings"])
                    st.plotly_chart(chart_style(advantage_fig, max(380, len(advantage_top)*28)), use_container_width=True)
                    st.dataframe(advantage, use_container_width=True, hide_index=True)
                    st.download_button("Download country skill comparison", advantage.to_csv(index=False), "talentpulse_country_skill_comparison.csv", "text/csv")

            with monthly_tab:
                st.subheader(f"Monthly skill demand · {selected_role} · {selected_country}")
                top_five = career_profile.head(5).skill.tolist()
                month_frame = build_monthly_skill_trends(career_jobs, top_five)
                if month_frame.empty:
                    st.info("Monthly trends are unavailable because the selected rows do not include valid posting dates.")
                else:
                    fig = px.line(month_frame, x="month", y="job_postings", color="skill", markers=True, category_orders={"month":["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]}, title="Monthly postings for the five most demanded skills")
                    fig.update_layout(xaxis_title="Month in source dataset", yaxis_title="Number of job postings")
                    st.plotly_chart(chart_style(fig, 430), use_container_width=True)
                    st.caption("The supplied cleaned dataset contains 2023 job-posting dates. This chart reflects that historical sample, not a live monthly feed.")
                    monthly_table = month_frame.pivot(index="month", columns="skill", values="job_postings").reset_index()
                    st.dataframe(monthly_table, use_container_width=True, hide_index=True)
                    st.download_button("Download monthly skill trends", month_frame.to_csv(index=False), "talentpulse_monthly_skill_trends.csv", "text/csv")

                st.divider()
                st.subheader("First-half vs second-half skill momentum")
                min_baseline = st.slider("Minimum first-half postings per skill", min_value=1, max_value=30, value=5, help="Filters out skills with very small January–June baselines, where percentage changes can be misleading.")
                momentum = build_half_year_skill_momentum(career_jobs, min_baseline)
                if momentum.empty:
                    st.info("No skills meet this first-half posting threshold for the selected career and country. Lower the threshold to inspect more skills.")
                else:
                    rising_momentum = momentum[momentum["change"] > 0].head(8)
                    declining_momentum = momentum[momentum["change"] < 0].sort_values("change_percent").head(8)
                    momentum_view = pd.concat([rising_momentum, declining_momentum]).drop_duplicates("skill")
                    if momentum_view.empty:
                        st.info("Skills meeting the baseline have stable first-half and second-half counts.")
                    else:
                        momentum_view = momentum_view.sort_values("change_percent")
                        momentum_view["Direction"] = momentum_view["trend"]
                        momentum_fig = px.bar(momentum_view, x="change_percent", y="skill", orientation="h", color="Direction", color_discrete_map={"Rising":"#12B8C9", "Stable":"#3273E8", "Declining":"#F16D75"}, title="Percentage change · January–June to July–December", hover_data=["first_half", "second_half", "change"])
                        momentum_fig.update_layout(xaxis_title="Change in posting count (%)", yaxis_title="")
                        st.plotly_chart(chart_style(momentum_fig, max(380, len(momentum_view)*28)), use_container_width=True)
                    st.dataframe(momentum.rename(columns={"skill":"Skill", "first_half":"First-half postings", "second_half":"Second-half postings", "change":"Change in postings", "change_percent":"Change (%)", "trend":"Direction"}), use_container_width=True, hide_index=True)
                    st.download_button("Download half-year skill momentum", momentum.to_csv(index=False), "talentpulse_half_year_skill_momentum.csv", "text/csv")

    # Additional live-evidence skill-gap analysis; original historical analysis above remains unchanged.
    if st.session_state.get("tp_live_jobs"):
        st.divider()
        st.subheader("Live-market skill gap and roadmap (GenAI)")
        live_skill_names=sorted({s for job in st.session_state.tp_live_jobs for s in clean_skill_list(job.get("skills",[]))},key=str.lower)
        st.caption(f"Uses {len(st.session_state.tp_live_jobs)} live-analyzed postings from your latest search. This is a source-dependent sample, not the whole market.")
        live_profile_input=st.text_input("Skills you currently know",placeholder="Python, SQL, Git",key="tp_live_user_skills")
        if st.button("Generate live skill-gap analysis and roadmap",key="tp_live_gap_button"):
            prompt=(f"Analyze live job evidence for target career {st.session_state.get('tp_role','Software Developer')} in {st.session_state.get('tp_location','India')}.\n"
                    f"User skills: {live_profile_input}.\\nEvidence jobs: {json.dumps(st.session_state.tp_live_jobs,ensure_ascii=False)[:14000]}\n"
                    "Return sections: (1) skills the user already has that are mentioned in evidence, (2) prioritized missing skills with reasons, (3) a 4-week learning roadmap with weekly goals and mini-projects, (4) interview practice. Avoid unsupported percentages or claims of hiring probability. Cite job titles and URLs inline when relevant.")
            try:
                with st.spinner("Generating recommendations from live job evidence..."):
                    st.session_state.tp_live_gap_result=tp_call_ai(prompt,max_tokens=2300)
            except Exception as err: st.error(f"GenAI analysis failed: {err}")
        if st.session_state.get("tp_live_gap_result"):
            st.markdown(st.session_state.tp_live_gap_result)

# ===================== JOB POSTINGS =====================
elif page == "Job Postings":
    page_header("06 / JOB EVIDENCE", "Job Postings Explorer", "Search real postings and inspect the capabilities employers mention in each role.", "06")
    st.caption("Explore the collected base job-posting sample. This is not a full labor-market survey.")
    view = postings.copy()
    q = st.text_input("Search title, company, skill, or location", placeholder="e.g. Python, Data Analyst, SQL")
    if q:
        mask = pd.Series(False, index=view.index)
        for col in view.select_dtypes(include="object").columns:
            mask |= view[col].astype(str).str.contains(q, case=False, na=False)
        view = view[mask]
    st.caption(f"Showing {len(view)} posting(s)")
    display = view.copy()
    for col in display.columns:
        if col != "source_url":
            display[col] = display[col].apply(pretty_cell)
    st.dataframe(
        display, use_container_width=True, hide_index=True,
        column_config={"source_url": st.column_config.LinkColumn("Source URL")},
    )
    st.download_button("Download job postings CSV", view.to_csv(index=False), "job_postings_filtered.csv", "text/csv")
    if "salary_year_avg" in jobs.columns:
        salary = pd.to_numeric(jobs.salary_year_avg, errors="coerce").dropna()
        if len(salary):
            st.metric(
                "Average annual salary in cleaned dataset", f"${salary.mean():,.0f}",
                help=f"Mean of {len(salary):,} records with a reported annual salary. Missing salary values are excluded.",
            )

    # Live postings collected by the GenAI search panel above.
    if st.session_state.get("tp_live_jobs"):
        st.divider(); st.subheader("Live job evidence from the latest GenAI search")
        live_df=pd.DataFrame([{ "Title":j.get("title"),"Company":j.get("company"),"Location":j.get("location"),"Experience":j.get("experience"),"Skills":", ".join(j.get("skills",[])),"Source URL":j.get("url") } for j in st.session_state.tp_live_jobs])
        st.dataframe(live_df,use_container_width=True,hide_index=True,column_config={"Source URL":st.column_config.LinkColumn("Source URL")})
        skill_counts={}
        for job in st.session_state.tp_live_jobs:
            for skill in clean_skill_list(job.get("skills",[])): skill_counts[skill]=skill_counts.get(skill,0)+1
        if skill_counts:
            live_counts=pd.DataFrame(sorted(skill_counts.items(),key=lambda kv:kv[1],reverse=True),columns=["Skill","Live posting count"])
            st.subheader("Skills from live postings")
            st.dataframe(live_counts,use_container_width=True,hide_index=True)
            st.download_button("Download live job evidence CSV",live_df.to_csv(index=False),"talentpulse_live_evidence.csv","text/csv",key="tp_live_csv_dl")

# ===================== LIVE JOB SCRAPER =====================
elif page == "Live Job Scraper":
    page_header("07 / LIVE EXTRACTION", "Live Job Scraper & AI Analyzer", "Bring in an individual job posting, extract its requirements, and convert the result into structured skill signals.", "07")
    st.write("Paste a job posting URL. Firecrawl extracts the page content, and Groq identifies job details and skill signals.")
    url = st.text_input("Job posting URL", placeholder="https://...", key="live_scrape_url")
    if st.button("Scrape Job Page", type="primary"):
        if not FIRECRAWL_KEY:
            st.error("Firecrawl key missing in .streamlit/secrets.toml")
        elif not url.strip():
            st.warning("Enter a URL first.")
        else:
            try:
                from firecrawl import Firecrawl
                with st.spinner("Scraping page with Firecrawl..."):
                    fc = Firecrawl(api_key=FIRECRAWL_KEY)
                    result = fc.scrape(url.strip(), formats=["markdown"])
                scraped = getattr(result, "markdown", None) or (result.get("markdown") if isinstance(result, dict) else None)
                if scraped:
                    st.session_state.scraped_content = str(scraped)[:16000]
                    st.session_state.scraped_url = canonicalize_job_url(url.strip())
                    st.session_state.scraped_is_search_page = is_search_results_url(url.strip())
                    st.session_state.pop("analysis_obj", None)
                    st.session_state.pop("analysis_json", None)
                    st.session_state.pop("analysis_md", None)
                    st.success("Page scraped successfully!")
                else:
                    st.warning("Scrape returned no readable content. Try a direct job-details URL.")
            except Exception as exc:
                st.error(f"Scraping failed: {exc}")

    content = st.session_state.get("scraped_content", "")
    if content:
        is_search_page = bool(st.session_state.get("scraped_is_search_page", False))
        if is_search_page:
            st.warning(
                "This URL is a job-search results page containing multiple vacancies. "
                "The app will focus on the first likely listing, but some details may be incomplete. "
                "For reliable responsibilities and experience, use the direct URL of one job posting."
            )
        with st.expander("View scraped content"):
            st.markdown(content)
        st.subheader("AI Analysis")
        if st.button("Analyze Scraped Job with Groq", type="primary"):
            page_rule = (
                "This is a SEARCH RESULTS PAGE with several jobs. Extract only the first complete job listing at the top. "
                "Do not combine facts from other companies or listings. Ignore related jobs, navigation, salary-search links, "
                "employer links, footer text, and snippets belonging to other job titles. If a field cannot be tied clearly "
                "to that first listing, return null or an empty array."
                if is_search_page else
                "This is intended to be one individual job posting. Extract only facts that belong to this posting."
            )
            prompt = f"Extract this job posting. Return STRICT JSON with keys job_title, company, location, experience, skills (array), responsibilities (array), job_type.\n{page_rule}\nOnly use facts explicitly present in the supplied text; do not guess. Keep responsibilities concise and job-specific.\nTEXT:\n{content[:10000]}"
            try:
                with st.spinner("Analyzing job details and skill signals..."):
                    raw = groq_chat([
                        {"role": "system", "content": "You are a precise job-posting extraction engine. Return valid JSON only. Never invent details or mix separate job listings."},
                        {"role": "user", "content": prompt},
                    ], temperature=.1, max_tokens=1400)
                obj = parse_json_from_ai(raw)
                if not isinstance(obj, dict):
                    raise ValueError("The AI response was not a JSON object.")
                obj["job_title"] = str(obj.get("job_title") or "Not specified").strip()
                obj["company"] = str(obj.get("company") or "Not specified").strip()
                obj["location"] = str(obj.get("location") or "Not specified").strip()
                obj["experience"] = str(obj.get("experience") or "Not specified").strip()
                # Only scan all page text for skills when the URL is a single-job page.
                ai_skills = clean_skill_list(obj.get("skills", []))
                detected_skills = [] if is_search_page else skills_from_text(content)
                obj["skills"] = clean_skill_list(ai_skills + detected_skills)
                obj["responsibilities"] = clean_responsibilities(obj.get("responsibilities", []))
                if is_search_page:
                    # Search pages mix several employers' snippets; suppress fields that cannot be attributed safely.
                    obj["experience"] = "Not reliably available from search results page"
                    obj["responsibilities"] = []
                elif is_missing_value(obj["experience"]):
                    obj["experience"] = extract_experience(content)
                obj["source_page_type"] = "Search results page" if is_search_page else "Individual job page"
                st.session_state.analysis_obj = obj
                st.session_state.analysis_json = json.dumps(obj, indent=2, ensure_ascii=False)
                report_lines = [
                    "# TalentPulse AI — Job Evidence Analysis",
                    f"**Job title:** {obj['job_title']}",
                    f"**Company:** {obj['company']}",
                    f"**Location:** {obj['location']}",
                    f"**Experience:** {obj['experience']}",
                    f"**Source type:** {obj['source_page_type']}",
                    "", "## Skills", *([f"- {x}" for x in obj["skills"]] or ["- Not specified"]),
                    "", "## Responsibilities", *([f"- {x}" for x in obj["responsibilities"]] or ["- Not reliably identified from this page"]),
                ]
                if is_search_page:
                    report_lines += ["", "> Note: This was extracted from a search-results page. Verify details against the direct job posting."]
                st.session_state.analysis_md = "\n".join(report_lines)
            except Exception as exc:
                st.error(f"Analysis failed. Please retry. Details: {exc}")

        obj = st.session_state.get("analysis_obj")
        if obj:
            st.subheader("Extracted Job Details")
            a, b, c = st.columns(3)
            a.metric("Job Title", obj.get("job_title") or "Not specified")
            b.metric("Company", obj.get("company") or "Not specified")
            c.metric("Location", obj.get("location") or "Not specified")
            st.write("**Experience:**", obj.get("experience") or "Not specified")
            st.write("**Responsibilities**")
            responsibilities = clean_responsibilities(obj.get("responsibilities", []))
            if responsibilities:
                for item in responsibilities:
                    st.markdown(f"- {item}")
            else:
                st.info("No job-specific responsibilities could be reliably extracted from this page.")
            skills = clean_skill_list(obj.get("skills", []))
            if skills:
                st.write("**Skills identified**")
                st.dataframe(pd.DataFrame({"Skill": skills}), use_container_width=True, hide_index=True)
                if is_search_page:
                    st.caption("Skills are AI-extracted from the first likely result. Verify them on the direct job-details page.")
            else:
                st.warning("No skills could be reliably extracted. Try the direct job-details URL.")
            analysis_md = st.session_state.get("analysis_md", "")
            st.download_button("Download AI job report (Markdown)", analysis_md, "talentpulse_job_report.md", "text/markdown")
            if st.button("Save this job & skills", key="save_scraped_job"):
                source = canonicalize_job_url(st.session_state.get("scraped_url", url))
                stamp = datetime.now().isoformat(timespec="seconds")
                skills = clean_skill_list(obj.get("skills", []))
                responsibilities = clean_responsibilities(obj.get("responsibilities", []))
                row = {
                    "source_url": source,
                    "job_title": str(obj.get("job_title") or "Not specified"),
                    "company": str(obj.get("company") or "Not specified"),
                    "location": str(obj.get("location") or "Not specified"),
                    "experience": str(obj.get("experience") or "Not specified"),
                    "skills": "; ".join(skills) if skills else "Not specified",
                    "responsibilities": "; ".join(responsibilities),
                    "analysis": st.session_state.get("analysis_json", ""),
                    "scraped_at": stamp,
                }
                existing = live_jobs.index[live_jobs.source_url.apply(canonicalize_job_url) == source].tolist()
                if existing:
                    live_jobs.loc[existing[0], JOB_COLUMNS] = [row.get(col, "") for col in JOB_COLUMNS]
                else:
                    live_jobs = pd.concat([live_jobs, pd.DataFrame([row])], ignore_index=True)
                live_jobs = merge_duplicate_jobs(live_jobs)
                live_skills = live_skills[live_skills.source_url.apply(canonicalize_job_url) != source].copy()
                for skill in skills:
                    live_skills.loc[len(live_skills)] = {
                        "skill": skill, "source_url": source,
                        "job_title": row["job_title"], "company": row["company"],
                        "scraped_at": stamp,
                    }
                live_skills = merge_duplicate_skills(live_skills)
                persist_live_data()
                st.success("Saved job details and extracted skill signals locally.")
                st.rerun()
            st.download_button(
                "Download skills CSV", pd.DataFrame({"Skill": skills}).to_csv(index=False),
                "extracted_skills.csv", "text/csv",
            )
    else:
        st.info("Scrape a job URL to begin.")

# ===================== GENAI INSIGHTS =====================
elif page=="GenAI Insights":
    page_header("08 / AI INTELLIGENCE", "GenAI Skill Market Insights", "Ask grounded questions about demand patterns and explore practical learning directions from the supplied evidence.", "08")
    counts=historical.trend.value_counts();c1,c2,c3=st.columns(3)
    c1.metric("Rising",int(counts.get("Rising",0)));c2.metric("Stable",int(counts.get("Stable",0)));c3.metric("Declining",int(counts.get("Declining",0)))
    rising=historical[historical.trend=="Rising"].sort_values("change_pp",ascending=False);declining=historical[historical.trend=="Declining"].sort_values("change_pp")
    left,right=st.columns(2)
    with left: st.subheader("Skills gaining demand");st.dataframe(rising[["skill","change_pp","early_demand","late_demand"]],use_container_width=True,hide_index=True)
    with right: st.subheader("Skills losing demand");st.dataframe(declining[["skill","change_pp","early_demand","late_demand"]],use_container_width=True,hide_index=True)
    historical_context=historical[["skill","early_demand","late_demand","change_pp","trend"]].to_string(index=False)
    current_context=current.nlargest(30,"job_count")[["skill","job_count","demand_percent"]].to_string(index=False)
    pair_context_df, _, pair_jobs = build_skill_pair_data(jobs)
    pair_context = pair_context_df.head(30).to_string(index=False) if not pair_context_df.empty else "No skill-pair evidence available."
    st.caption("AI answers can draw on historical trends, the current snapshot, and skill co-occurrence calculated from the base job dataset. These are separate evidence sources.")
    if "chat_history" not in st.session_state: st.session_state.chat_history=[]
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]): st.markdown(msg["content"])
    question=st.chat_input("Ask about skills, comparisons, or learning paths...")
    if question:
        st.session_state.chat_history.append({"role":"user","content":question})
        ctx=f"Historical trend data:\n{historical_context}\n\nCurrent skill snapshot top 30:\n{current_context}\n\nMost frequent skill pairs by co-occurrence in {pair_jobs} base job postings:\n{pair_context}"
        live_evidence=json.dumps(st.session_state.get("tp_live_jobs", []),ensure_ascii=False)[:12000]
        ctx += "\n\nLIVE JOB EVIDENCE (if available):\n" + live_evidence
        try:
            with st.spinner("TalentPulse AI is reading the skill signals..."):
                answer=groq_chat([{"role":"system","content":"You are TalentPulse AI, a skills-demand intelligence analyst. Use only supplied context for numerical claims. Distinguish historical trends, the current snapshot, and base-dataset skill co-occurrence. Treat co-occurrence as skills appearing together in postings, not causation. Career skill-match percentages are coverage indicators, not hiring probabilities. Acknowledge sample limits and give grounded learning guidance when asked. Context:\n"+ctx},{"role":"user","content":question}],temperature=.35,max_tokens=1600)
            st.session_state.chat_history.append({"role":"assistant","content":answer});st.rerun()
        except Exception as e: st.error(f"AI response failed: {e}")
    if st.session_state.chat_history and st.button("Clear AI conversation"):
        st.session_state.chat_history=[];st.rerun()

# ===================== SAVED LIVE JOBS =====================
elif page == "Saved Live Jobs":
    page_header("09 / SIGNAL LIBRARY", "Saved Live Job Postings", "Keep the job evidence you have analyzed and review the skill signals collected from those postings.", "09")
    st.caption("Saved jobs and skill signals are stored locally in your project's data folder.")
    if live_jobs.empty:
        st.info("No live jobs saved yet. Scrape, analyze, then save a posting.")
    else:
        st.metric("Saved jobs", len(live_jobs))
        q = st.text_input("Search saved jobs by title, company, location, or skill")
        view = live_jobs.copy()
        for col in ["job_title", "company", "location", "experience", "skills"]:
            view[col] = view[col].apply(pretty_cell)
        if q:
            mask = pd.Series(False, index=view.index)
            for col in ["job_title", "company", "location", "experience", "skills"]:
                mask |= view[col].astype(str).str.contains(q, case=False, na=False)
            view = view[mask]
        st.dataframe(
            view[["job_title", "company", "location", "experience", "skills", "source_url", "scraped_at"]],
            use_container_width=True, hide_index=True,
            column_config={"source_url": st.column_config.LinkColumn("Source URL")},
        )
        st.download_button("Download saved live jobs CSV", live_jobs.to_csv(index=False), "talentpulse_saved_live_jobs.csv", "text/csv")
        st.subheader("Saved live skill signals")
        if live_skills.empty:
            st.info("No saved skill signals yet. Save a job with extracted skills to populate this section.")
        else:
            counts = live_skills.groupby("skill", as_index=False).agg(Job_Count=("source_url", "nunique")).sort_values("Job_Count", ascending=False)
            st.dataframe(counts, use_container_width=True, hide_index=True)
            st.download_button("Download saved skills CSV", live_skills.to_csv(index=False), "talentpulse_saved_live_skills.csv", "text/csv")
            st.caption("Each skill count is the number of distinct saved job URLs that mention that skill.")

st.divider()
st.markdown("<div class='tp-global-strip' style='margin-top:2rem'><span><strong>TALENTPULSE AI</strong> · SKILL DEMAND INTELLIGENCE</span><span>DISCOVER SKILLS. CONNECT DEMAND. FIND MOMENTUM.</span></div>", unsafe_allow_html=True)
