import os, json, re, ast
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import requests
import pandas as pd
import streamlit as st
import plotly.express as px
import talentpulse_backend as tp_backend
import talentpulse_memento as tp_memento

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

/* Faster rerenders: keep the visual design, remove per-element entrance animations. */
[data-testid="stVerticalBlock"] > [data-testid="stElementContainer"],
[data-testid="stPlotlyChart"],
[data-testid="stMetric"],
.tp-pagehead,
.tp-overview-hero {
  animation: none !important;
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


@st.cache_data(show_spinner=False)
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
def file_cache_signature(path):
    """Small, fast cache key that changes only when a local data file changes."""
    try:
        stat = Path(path).stat()
        return (int(stat.st_size), int(stat.st_mtime_ns))
    except OSError:
        return (-1, -1)


@st.cache_data(show_spinner=False)
def cached_read_csv_safe(path_text, columns, signature):
    # signature is intentionally part of the cache key; it invalidates after a save.
    return read_csv_safe(Path(path_text), list(columns))


live_jobs = cached_read_csv_safe(str(LIVE_JOBS_FILE), tuple(JOB_COLUMNS), file_cache_signature(LIVE_JOBS_FILE))
live_skills = cached_read_csv_safe(str(LIVE_SKILLS_FILE), tuple(SKILL_COLUMNS), file_cache_signature(LIVE_SKILLS_FILE))

@st.cache_resource(show_spinner=False)
def cached_memento_store(db_path, api_key, model):
    return tp_memento.create_store(db_path, api_key, model)

# ===================== DYNAMIC BACKEND =====================
# Keep the 2023 cleaned dataset separate from the Firecrawl-collected current sample.
BACKEND_DB_PATH = DATA_DIR / "talentpulse_backend.db"


def backend_source_signature():
    """Track the source CSV versions so cached normalized frames refresh after new evidence is saved."""
    names = (
        "historical_skill_trends.csv", "current_skill_demand.csv",
        "current_job_postings.csv", "jobs_cleaned.csv", "live_scraped_jobs.csv",
    )
    signature = []
    for name in names:
        path = next((candidate for candidate in (DATA_DIR / name, ROOT / name) if candidate.exists()), DATA_DIR / name)
        signature.append((name, file_cache_signature(path)))
    return tuple(signature)


@st.cache_data(show_spinner=False)
def cached_backend_data(root_text, source_signature):
    # Dataset loading + row-wise normalization are expensive; reuse until a source CSV changes.
    bundle = tp_backend.load_datasets(root_text)
    frames = tp_backend.build_evidence_frames(bundle)
    return bundle, frames


@st.cache_resource(show_spinner=False)
def initialize_backend_database_once(db_path_text):
    tp_backend.initialize_database(db_path_text)
    return True


@st.cache_data(show_spinner=False)
def cached_original_snapshot_history(db_path_text, db_signature):
    return tp_backend.list_market_snapshots(db_path_text, "firecrawl_current_snapshot")


try:
    backend_bundle, backend_frames = cached_backend_data(str(ROOT), backend_source_signature())
    historical_jobs_dynamic = backend_frames["historical"]
    live_evidence_jobs = backend_frames["live"]
    initialize_backend_database_once(str(BACKEND_DB_PATH))
    # Seed the original Firecrawl sample only when no matching snapshot exists.
    # The normalized sample is cached; it is not recalculated on every page rerun.
    original_snapshot_history = cached_original_snapshot_history(
        str(BACKEND_DB_PATH), file_cache_signature(BACKEND_DB_PATH)
    )
    initial_current_sample = tp_backend.normalize_job_frame(
        backend_bundle.current_postings, "firecrawl_current_snapshot"
    )
    if original_snapshot_history.empty and not initial_current_sample.empty:
        observed_values = initial_current_sample["observed_at"].dropna().astype(str)
        original_observed_at = observed_values.max() if not observed_values.empty else None
        tp_backend.save_market_snapshot(
            BACKEND_DB_PATH, initial_current_sample, "firecrawl_current_snapshot",
            "Original project Firecrawl snapshot", {"observed_at": original_observed_at},
            captured_at=(f"{original_observed_at}T00:00:00+00:00" if original_observed_at and len(original_observed_at) == 10 else original_observed_at),
        )
except Exception as backend_exc:
    st.error(f"TalentPulse backend could not initialize: {backend_exc}")
    st.stop()

# ===================== NAV =====================
st.sidebar.markdown("""<div class="tp-brand-lockup" style="margin:.1rem 0 1.25rem .15rem">
  <div class="tp-brand-mark">∿</div><div><div class="tp-brand-name" style="color:#FFFFFF">TalentPulse <span>AI</span></div>
  <div class="tp-brand-tag" style="color:#A8C2D5">SKILL DEMAND INTELLIGENCE</div></div></div>""", unsafe_allow_html=True)
nav_pages = ["Overview", "Historical Trends", "Current Skill Demand", "Skill Connections", "HR & Talent Intelligence", "Job Postings", "Live Job Scraper", "GenAI Insights", "Saved Live Jobs", "Memento Memory"]
nav_icons = {
    "Overview": "◉   Market Overview",
    "Historical Trends": "↗   Historical Skill Trends",
    "Current Skill Demand": "▥   Demand Monitor",
    "Skill Connections": "⌘   Skill Connections",
    "HR & Talent Intelligence": "✦   HR & Talent Intelligence",
    "Job Postings": "▤   Job Evidence",
    "Live Job Scraper": "⌁   Live Extraction",
    "GenAI Insights": "✳   AI Intelligence",
    "Saved Live Jobs": "▣   Saved Signals",
    "Memento Memory": "◉   Memento Memory",
}
page = st.sidebar.radio("WORKSPACE", nav_pages, format_func=lambda value: nav_icons.get(value, value))

# ===================== MEMENTO HISTORICAL MEMORY =====================
MEMENTO_DB_PATH = DATA_DIR / "talentpulse_memento.db"
MEMENTO_STATE_PATH = DATA_DIR / "memento_ingestion_state.json"
memento_store = None
memento_init_error = st.session_state.get("_tp_memento_init_error", "")
memento_seed_status = st.session_state.get("_tp_memento_seed_status", "not initialized")


def ensure_memento_store():
    """Load Memento only on pages/actions that need it; keep one shared store per app process."""
    global memento_store, memento_init_error, memento_seed_status

    if memento_store is not None:
        return memento_store

    if not GROQ_KEY:
        memento_init_error = "GROQ_API_KEY is missing; Memento cannot run its LLM-based entity extraction."
        st.session_state["_tp_memento_init_error"] = memento_init_error
        return None

    try:
        # Memento's local embedding stack is heavyweight. Do not load it on ordinary
        # analytics pages; initialize it only when the selected feature needs memory.
        store = cached_memento_store(str(MEMENTO_DB_PATH), GROQ_KEY, GROQ_MODEL)

        if not st.session_state.get("_tp_memento_initial_ingestion_attempted", False):
            historical_memory_results = tp_memento.ingest_historical_trends_once(
                store, historical, MEMENTO_STATE_PATH,
            )
            current_memory_result = tp_memento.ingest_market_snapshot_once(
                store, MEMENTO_STATE_PATH, initial_current_sample,
                "firecrawl_initial_project_snapshot", "Original Firecrawl-collected current sample",
                str(pd.to_datetime(initial_current_sample.get("observed_at"), errors="coerce").max()) if not initial_current_sample.empty else None,
            )
            memento_seed_status = "historical trends stored; initial Firecrawl snapshot " + current_memory_result.get("status", "processed")
            st.session_state["_tp_memento_seed_status"] = memento_seed_status
            # Mark the attempt complete only after successful ingestion. ingest_once()
            # is idempotent, so retrying after a partial failure will not duplicate saved evidence.
            st.session_state["_tp_memento_initial_ingestion_attempted"] = True
        else:
            memento_seed_status = st.session_state.get("_tp_memento_seed_status", "initial ingestion already checked")

        memento_store = store
        memento_init_error = ""
        st.session_state["_tp_memento_init_error"] = ""
        return memento_store
    except Exception as memory_exc:
        memento_init_error = str(memory_exc)
        st.session_state["_tp_memento_init_error"] = memento_init_error
        return None


# Only memory-related workspaces initialize Memento automatically. Other pages stay light.
if page in {"GenAI Insights", "Memento Memory"}:
    ensure_memento_store()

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


# Migrate old saved rows only when one of the saved CSV files actually changes.
# Previously this block parsed every saved AI report and rewrote both CSVs on every rerun,
# even when nothing had changed. That caused avoidable disk I/O and slow page navigation.
_saved_files_signature = (
    file_cache_signature(LIVE_JOBS_FILE),
    file_cache_signature(LIVE_SKILLS_FILE),
)
if st.session_state.get("_tp_saved_migration_signature") != _saved_files_signature:
    _saved_jobs_before = live_jobs.copy()
    _saved_skills_before = live_skills.copy()
    live_jobs = merge_duplicate_jobs(live_jobs)
    live_skills = merge_duplicate_skills(live_skills)
    repair_changed = (not live_jobs.equals(_saved_jobs_before)) or (not live_skills.equals(_saved_skills_before))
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
    if repair_changed:
        persist_live_data()
    # Store the post-migration file signature so subsequent reruns skip this work.
    st.session_state["_tp_saved_migration_signature"] = (
        file_cache_signature(LIVE_JOBS_FILE),
        file_cache_signature(LIVE_SKILLS_FILE),
    )


# Reset the actual Streamlit page scroll position only when navigation changes.
# Use st.html (same document) rather than components.html (sandboxed iframe):
# an iframe cannot reliably access the parent page's scroll container.
# The page name in the HTML makes the payload change on every page switch so
# Streamlit re-executes the navigation reset, while same-page filter reruns do not.
if st.session_state.get("_tp_last_navigation_page") != page:
    st.session_state["_tp_last_navigation_page"] = page
    _tp_navigation_page_js = json.dumps(page)
    st.html(
        f"""<div id="tp-navigation-reset" data-page={_tp_navigation_page_js}></div>
        <script>
        (() => {{
          const selectedPage = {_tp_navigation_page_js};
          const resetPageScroll = () => {{
            try {{
              // Streamlit's main section is the usual scrolling surface.
              const main = document.querySelector('[data-testid="stMain"]')
                || document.querySelector('section.main')
                || document.querySelector('[data-testid="stAppViewContainer"]');

              // Reset the main section and every scrollable ancestor up to body.
              let node = main;
              while (node && node !== document.body) {{
                node.scrollTop = 0;
                if (typeof node.scrollTo === 'function') {{
                  node.scrollTo({{ top: 0, left: 0, behavior: 'auto' }});
                }}
                node = node.parentElement;
              }}

              const mainBlock = document.querySelector('[data-testid="stMainBlockContainer"]')
                || document.querySelector('[data-testid="stAppViewBlockContainer"]');
              if (mainBlock) {{
                let parent = mainBlock.parentElement;
                while (parent && parent !== document.body) {{
                  parent.scrollTop = 0;
                  parent = parent.parentElement;
                }}
              }}

              if (document.scrollingElement) document.scrollingElement.scrollTop = 0;
              document.documentElement.scrollTop = 0;
              document.body.scrollTop = 0;
              window.scrollTo({{ top: 0, left: 0, behavior: 'auto' }});
            }} catch (error) {{
              console.warn('TalentPulse page scroll reset:', error);
            }}
          }};

          // Two animation frames let Streamlit mount the new page before resetting scroll.
          requestAnimationFrame(() => requestAnimationFrame(resetPageScroll));
          [140, 320].forEach((delay) => setTimeout(resetPageScroll, delay));
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )
st.sidebar.markdown("<div style='height:1px;background:linear-gradient(90deg,#12B8C9,rgba(255,255,255,.10),transparent);margin:.9rem 0 1rem'></div>", unsafe_allow_html=True)
st.sidebar.markdown("<div style='font:700 .62rem IBM Plex Mono;color:#7EE7E9;letter-spacing:.15em'>DATA SOURCES</div>", unsafe_allow_html=True)
st.sidebar.caption("Historical window · 2023")
st.sidebar.caption(f"Base postings · {len(postings):,}")
st.sidebar.caption(f"Saved live jobs · {len(live_jobs):,}")
st.sidebar.caption(f"Memento memory · {'Ready' if memento_store is not None else ('Unavailable' if memento_init_error else ('Loads on demand' if GROQ_KEY else 'Needs setup'))}")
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
  <div class="tp-global-lead"><span class="tp-global-pulse"></span><strong>WORKFORCE SIGNALS</strong><span class="tp-global-description">Employer demand · Skill trends · HR insights</span></div>
  <div class="tp-global-topics"><span>JOB EVIDENCE</span><b>/</b><span>SKILL TRENDS</span><b>/</b><span>HR INSIGHTS</span></div>
</div>""", unsafe_allow_html=True)

# ===================== OVERVIEW =====================
if page=="Overview":
    page_header(
        "01 / MARKET SIGNALS",
        "Market Overview",
        "Explore skill demand in historical and recently collected job postings.",
        "01",
    )
    # Keep the existing TalentPulse hero artwork and animation; simplify its message.
    st.markdown("""<div class="tp-overview-hero">
      <div class="tp-overview-copy">
        <div class="tp-overview-eyebrow">HR & TALENT / SKILL DEMAND</div>
        <div class="tp-overview-title">What skills are employers asking for?</div>
        <div class="tp-overview-sub">Historical demand trends · Recently collected job postings</div>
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

    # PART 1 — Historical skill demand (2023 dataset).
    st.subheader("Historical skill demand")
    st.caption("Explore how skill demand changed in the 2023 job-posting data.")

    hist_roles = sorted(historical_jobs_dynamic["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    hist_countries = sorted(historical_jobs_dynamic["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    historical_filter_role, historical_filter_country = st.columns(2)
    with historical_filter_role:
        overview_role = st.selectbox("Historical job role", ["All roles"] + hist_roles, key="overview_history_role")
    with historical_filter_country:
        overview_country = st.selectbox("Historical country", ["All countries"] + hist_countries, key="overview_history_country")

    overview_history = tp_backend.filter_jobs(historical_jobs_dynamic, role=overview_role, country=overview_country)
    overview_history_demand = tp_backend.skill_demand(overview_history)
    overview_momentum = tp_backend.skill_momentum(overview_history, window_months=3, min_baseline=3)

    historical_metrics = st.columns(2)
    historical_metrics[0].metric("Historical job postings", f"{len(overview_history):,}")
    historical_metrics[1].metric("Different skills identified", f"{overview_history_demand.skill.nunique():,}")

    trend_chart_col, trend_summary_col = st.columns([1.1, 1])
    with trend_chart_col:
        trend_counts = (
            overview_momentum["trend"].value_counts()
            .reindex(["Rising", "Stable", "Declining"], fill_value=0)
            .rename_axis("Trend").reset_index(name="Skills")
            if not overview_momentum.empty
            else pd.DataFrame({"Trend": ["Rising", "Stable", "Declining"], "Skills": [0, 0, 0]})
        )
        trend_counts_plot = trend_counts[trend_counts["Skills"] > 0]
        if not trend_counts_plot.empty:
            fig = px.pie(
                trend_counts_plot,
                names="Trend",
                values="Skills",
                hole=.62,
                title="How historical skill demand is changing",
                color="Trend",
                color_discrete_map={"Rising": "#12B8C9", "Stable": "#3273E8", "Declining": "#F16D75"},
            )
            fig.update_traces(
                textinfo="label+value",
                hovertemplate="%{label}<br>%{value} skills (%{percent})<extra></extra>",
            )
            st.plotly_chart(chart_style(fig, 350), use_container_width=True)
        else:
            st.info("Skill trends are not available for this selection. Try a broader role or country.")

    with trend_summary_col:
        st.markdown("#### Number of skills in each trend")
        if not overview_momentum.empty:
            summary = trend_counts.rename(columns={"Skills": "Number of skills"})
            st.dataframe(summary, use_container_width=True, hide_index=True)
            st.download_button(
                "Download skill trend details",
                overview_momentum.to_csv(index=False),
                "talentpulse_historical_skill_trends.csv",
                "text/csv",
            )
            st.caption("Rising means demand increased; declining means it decreased; stable means it changed very little.")
        else:
            st.info("Historical trends need job postings from at least two time periods. Try a broader role or country.")

    st.divider()

    # PART 2 — Recently collected job postings (Firecrawl evidence).
    st.subheader("Recently collected job postings")
    st.caption("See which skills appear in the job postings collected by TalentPulse AI. This sample is separate from the 2023 historical data.")

    # Present familiar role families while matching them to the real job titles
    # available in the collected live-posting data. Do not offer roles with no evidence.
    raw_live_roles = (
        sorted(
            live_evidence_jobs["job_title_short"]
            .dropna()
            .astype(str)
            .str.strip()
            .loc[lambda titles: titles.ne("")]
            .unique()
            .tolist()
        )
        if not live_evidence_jobs.empty and "job_title_short" in live_evidence_jobs.columns
        else []
    )
    role_family_patterns = [
        ("Business Analyst", r"\bbusiness analyst\b"),
        ("Data Analyst", r"\bdata analyst\b"),
        ("Data Visualization Analyst", r"\bdata visualization analyst\b"),
        ("Python Developer", r"\bpython\b.*\bdeveloper\b|\bdeveloper\b.*\bpython\b"),
        ("Quality Analyst", r"\bquality\b.*\banalyst\b"),
    ]
    live_role_groups = {}
    for raw_title in raw_live_roles:
        role_family = next(
            (label for label, pattern in role_family_patterns if re.search(pattern, raw_title, flags=re.IGNORECASE)),
            raw_title,
        )
        live_role_groups.setdefault(role_family, []).append(raw_title)

    preferred_role_order = [label for label, _ in role_family_patterns]
    live_role_options = [label for label in preferred_role_order if label in live_role_groups]
    live_role_options += sorted(label for label in live_role_groups if label not in preferred_role_order)

    live_filter_col, live_count_col = st.columns([2, 1])
    with live_filter_col:
        overview_live_role = st.selectbox(
            "Choose job role",
            ["All roles"] + live_role_options,
            key="overview_live_role_family",
        )

    if overview_live_role == "All roles":
        overview_live = live_evidence_jobs.copy()
    else:
        matching_titles = live_role_groups.get(overview_live_role, [])
        live_title_values = live_evidence_jobs["job_title_short"].fillna("").astype(str).str.strip()
        overview_live = live_evidence_jobs[live_title_values.isin(matching_titles)].copy()

    overview_live_demand = tp_backend.skill_demand(overview_live)
    with live_count_col:
        st.metric("Matching live job postings", f"{len(overview_live):,}")

    top = overview_live_demand.nlargest(10, "job_count").sort_values("job_count") if not overview_live_demand.empty else pd.DataFrame(columns=["skill", "job_count", "demand_percent"])
    if not top.empty:
        fig = px.bar(
            top,
            x="job_count",
            y="skill",
            orientation="h",
            title="Skills mentioned in these job postings",
            labels={"job_count": "Number of job postings", "skill": "Skill"},
            color_discrete_sequence=["#12B8C9"],
            hover_data={"job_count": True, "demand_percent": ":.1f"},
        )
        fig.update_traces(hovertemplate="<b>%{y}</b><br>Job postings mentioning this skill: %{x}<extra></extra>")
        st.plotly_chart(chart_style(fig, max(360, len(top) * 34)), use_container_width=True)
    else:
        st.info("No skills were found in the selected live job postings. Try another role or collect more job postings.")

    current_observed = live_evidence_jobs["observed_at"].dropna().astype(str).max() if not live_evidence_jobs.empty and "observed_at" in live_evidence_jobs else ""
    observed_date = pd.to_datetime(current_observed, errors="coerce")
    observed_label = observed_date.strftime("%d %b %Y") if pd.notna(observed_date) else "Date unavailable"
    st.caption(f"Data sources: Historical job postings from 2023 · Recently collected job postings via Firecrawl · Latest live record: {observed_label}")

# ===================== HISTORICAL TRENDS =====================
elif page=="Historical Trends":
    page_header("02 / HISTORY", "Historical Skill Trends", "Compare skill demand across early and late periods in the 2023 job sample.", "02")
    hist_roles = sorted(historical_jobs_dynamic["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    hist_countries = sorted(historical_jobs_dynamic["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    f1, f2 = st.columns(2)
    with f1:
        selected_hist_role = st.selectbox("Filter by job role", ["All roles"] + hist_roles, key="history_role_filter")
    with f2:
        selected_hist_country = st.selectbox("Filter by country", ["All countries"] + hist_countries, key="history_country_filter")
    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        trend_filter=st.selectbox("Trend category",["All","Rising","Stable","Declining"], key="history_trend_filter", help="Rising: above +1.50 pp · Stable: −1.50 to +1.50 pp · Declining: below −1.50 pp")
    with col2:
        search=st.text_input("Search skill",placeholder="Type a skill name", key="history_skill_search")
    with col3:
        baseline=st.slider("Minimum early-period postings", min_value=1, max_value=30, value=5, key="history_min_baseline", help="Hide skills with fewer than this many early-period postings.")
    history_filtered = tp_backend.filter_jobs(historical_jobs_dynamic, role=selected_hist_role, country=selected_hist_country)
    view = tp_backend.skill_momentum(history_filtered, window_months=3, min_baseline=baseline)
    if trend_filter!="All":
        view=view[view.trend.str.lower()==trend_filter.lower()]
    if search:
        view=view[view.skill.astype(str).str.contains(search,case=False,na=False)]
    c1,c2,c3=st.columns(3)
    c1.metric("Job postings analyzed",f"{len(history_filtered):,}")
    c2.metric("Skills displayed",f"{view.skill.nunique():,}")
    c3.metric("Date range", "2023" if not history_filtered.empty else "No records")
    st.caption("Demand is the share of postings mentioning a skill. Trend labels compare early- and late-period demand.")
    if not view.empty:
        fig=px.bar(view.sort_values("change_pp"),x="change_pp",y="skill",orientation="h",color="trend",color_discrete_map={"Rising":"#12B8C9","Stable":"#3273E8","Declining":"#F16D75"},title="Change in Skill Demand (Percentage Points)",hover_data=[c for c in ["early_demand_percent","late_demand_percent","early_jobs","late_jobs"] if c in view.columns])
        st.plotly_chart(
            chart_style(fig, max(450, len(view) * 20)),
            use_container_width=True,
            config={
                "scrollZoom": False,
                "modeBarButtonsToRemove": ["zoom2d", "zoomIn2d", "zoomOut2d", "pan2d", "select2d", "lasso2d"],
            },
        )
        display=view.rename(columns={"skill":"Skill","early_jobs":"Early-period postings","late_jobs":"Late-period postings","change_jobs":"Change in postings","early_demand_percent":"Early demand (%)","late_demand_percent":"Late demand (%)","change_pp":"Change (pp)","trend":"Trend"})
        st.dataframe(display,use_container_width=True,hide_index=True)
        st.download_button("Download recalculated historical skill themes",view.to_csv(index=False),"talentpulse_historical_trends_filtered.csv","text/csv")
    else:
        st.info("No skills match these filters. Broaden the selection or lower the minimum.")

    st.divider()
    st.subheader("Saved market snapshots")
    st.caption("Saved Firecrawl searches create dated snapshots. Two or more captures are needed to compare demand over time.")
    saved_snapshots = tp_backend.list_market_snapshots(BACKEND_DB_PATH)
    if saved_snapshots.empty:
        st.info("No snapshots yet. Save a Firecrawl search to start a series.")
    else:
        snapshot_queries = sorted(saved_snapshots["query_text"].fillna("").astype(str).unique().tolist())
        selected_snapshot_query = st.selectbox("Snapshot series", snapshot_queries, key="historical_snapshot_series")
        selected_snapshots = saved_snapshots[saved_snapshots.query_text.fillna("").astype(str).eq(selected_snapshot_query)].copy()
        expanded_snapshots = tp_backend.snapshot_skill_history(selected_snapshots)
        snapshot_count = selected_snapshots.captured_at.nunique()
        sc1, sc2, sc3 = st.columns(3)
        sc1.metric("Saved observations", f"{snapshot_count:,}")
        sc2.metric("Postings in latest observation", f"{int(selected_snapshots.iloc[-1].sample_size):,}")
        sc3.metric("Series source", str(selected_snapshots.iloc[-1].source_type).replace("_", " ").title())
        if snapshot_count >= 2 and not expanded_snapshots.empty:
            top_snapshot_skills = expanded_snapshots.groupby("skill").job_count.sum().nlargest(5).index.tolist()
            chart_snapshots = expanded_snapshots[expanded_snapshots.skill.isin(top_snapshot_skills)].copy()
            chart_snapshots["captured_at"] = pd.to_datetime(chart_snapshots.captured_at, errors="coerce")
            fig_snapshot = px.line(chart_snapshots, x="captured_at", y="demand_percent", color="skill", markers=True, title="Skill demand across saved market snapshots")
            fig_snapshot.update_layout(xaxis_title="Snapshot captured", yaxis_title="Share of postings in each snapshot (%)")
            st.plotly_chart(chart_style(fig_snapshot, 420), use_container_width=True)
            st.dataframe(expanded_snapshots.sort_values("captured_at", ascending=False), use_container_width=True, hide_index=True)
        else:
            st.info("One snapshot saved. Run the same search again later to compare skill demand.")
        st.download_button("Download saved market snapshot history", expanded_snapshots.to_csv(index=False), "talentpulse_market_snapshot_history.csv", "text/csv")

# ===================== CURRENT SKILL DEMAND =====================
elif page=="Current Skill Demand":
    page_header("03 / LIVE DATA", "Current Skill Demand", "See the skills most often found in the latest Firecrawl job sample.", "03")
    st.caption("Based on collected job postings; not a full labor-market survey.")
    live_roles = sorted(live_evidence_jobs["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not live_evidence_jobs.empty else []
    f1, f2 = st.columns([1, 1])
    with f1:
        current_role_filter = st.selectbox("Filter by job title", ["All roles"] + live_roles, key="current_demand_role")
    with f2:
        current_search = st.text_input("Search a skill", placeholder="e.g. Python, SQL, Power BI", key="current_demand_search")
    current_view_jobs = tp_backend.filter_jobs(live_evidence_jobs, role=current_role_filter)
    dynamic_current = tp_backend.skill_demand(current_view_jobs)
    if current_search:
        dynamic_current = dynamic_current[dynamic_current.skill.str.contains(current_search, case=False, na=False)]
    observed = current_view_jobs["observed_at"].dropna().astype(str).max() if not current_view_jobs.empty else "Not available"
    m1,m2,m3=st.columns(3)
    m1.metric("Current postings",f"{len(current_view_jobs):,}")
    m2.metric("Skills extracted",f"{dynamic_current.skill.nunique():,}")
    m3.metric("Observed snapshot",observed)
    if dynamic_current.empty:
        st.warning("No matching skills. Try another role or clear the search.")
    else:
        n = max(1, min(30, len(dynamic_current)))
        top_n = st.slider("Number of skills to chart", min_value=1, max_value=n, value=min(n, 20))
        top = dynamic_current.nlargest(top_n, "job_count").sort_values("job_count")
        fig = px.bar(top, x="job_count", y="skill", orientation="h", color="demand_percent", color_continuous_scale=["#F2B84B","#3273E8","#12B8C9"], title=f"Top {top_n} Skills · Recalculated from Current Postings", hover_data=["demand_percent"])
        st.plotly_chart(chart_style(fig, max(450, top_n * 25)), use_container_width=True)
        st.subheader("Skills in the selected sample")
        st.dataframe(dynamic_current.sort_values("job_count", ascending=False), use_container_width=True, hide_index=True)
        st.download_button("Download recalculated current demand CSV", dynamic_current.to_csv(index=False), "talentpulse_current_skill_demand_dynamic.csv", "text/csv")
    if not live_skills.empty:
        st.subheader("Saved skill signals")
        live_counts=live_skills.groupby("skill",as_index=False).agg(Job_Mentions=("source_url","nunique")).sort_values("Job_Mentions",ascending=False)
        st.dataframe(live_counts,use_container_width=True,hide_index=True)

# ===================== SKILL CONNECTIONS =====================
elif page == "Skill Connections":
    page_header("04 / SKILL NETWORK", "Skill Connections", "See which skills are frequently requested together in job postings.", "04")
    roles = ["All roles"]
    if "job_title_short" in jobs.columns:
        roles += sorted([str(x) for x in jobs["job_title_short"].dropna().unique() if str(x).strip()])
    filter_col1, filter_col2 = st.columns(2)
    with filter_col1:
        chosen_role = st.selectbox("Job role", roles, key="skill_network_role")
    country_values = sorted(jobs["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if "job_country" in jobs.columns else []
    with filter_col2:
        chosen_country = st.selectbox("Filter by country", ["All countries"] + country_values, key="skill_network_country")
    pairs, skill_counts, analyzed_jobs = build_skill_pair_data(jobs, chosen_role, chosen_country)
    if pairs.empty:
        st.warning("No skill-pair data found. Check the historical job-skills data.")
    else:
        top_pairs = pairs.head(25).copy()
        connected_skills = set(top_pairs["skill_1"]).union(set(top_pairs["skill_2"]))
        m1, m2, m3 = st.columns(3)
        m1.metric("Postings with 2+ skills", f"{analyzed_jobs:,}")
        m2.metric("Unique skills connected", f"{len(connected_skills):,}")
        m3.metric("Skill pairs discovered", f"{len(pairs):,}")
        st.caption("Pairs show skills that appear together in the same posting; co-occurrence does not prove causation.")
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
            st.subheader("Top skill combinations")
            st.dataframe(top_pairs.rename(columns={"skill_1":"Skill A","skill_2":"Skill B","jobs_together":"Jobs together"}), use_container_width=True, hide_index=True)
            st.download_button("Download skill combinations", pairs.to_csv(index=False), "talentpulse_skill_combinations.csv", "text/csv")
        st.subheader("Top skills by role")
        role_counts = pd.DataFrame([{"Skill": s, "Job postings": int(n)} for s,n in skill_counts.most_common(15)])
        if not role_counts.empty:
            fig2 = px.bar(role_counts.sort_values("Job postings"), x="Job postings", y="Skill", orientation="h", title=f"Most mentioned skills · {chosen_role}", color="Job postings", color_continuous_scale=["#B8EDF0", "#12B8C9", "#3273E8"])
            st.plotly_chart(chart_style(fig2, max(380, len(role_counts)*27)), use_container_width=True)
            st.caption("Filters use the historical job-posting dataset.")

# ===================== CAREER INTELLIGENCE =====================
elif page == "HR & Talent Intelligence":
    page_header(
        "05 / HR TOOLS",
        "HR & Talent Intelligence",
        "Explore skill demand by role, compare hiring needs and generate evidence-backed insights.",
        "05",
    )
    trend_data = historical.copy() if historical is not None else pd.DataFrame()
    if not trend_data.empty and {"skill", "trend", "change_pp"}.issubset(trend_data.columns):
        trend_data["skill"] = trend_data["skill"].fillna("").astype(str).str.strip()
        trend_data["trend"] = trend_data["trend"].fillna("Unknown").astype(str).str.strip().str.title()
        trend_data["change_pp"] = pd.to_numeric(trend_data["change_pp"], errors="coerce")
        trend_data = trend_data[trend_data["skill"].ne("") & trend_data["trend"].isin(["Rising", "Stable", "Declining"])].copy()
    else:
        trend_data = pd.DataFrame(columns=["skill", "trend", "change_pp", "early_demand", "late_demand", "dataset_period", "analysis_date"])

    role_values = sorted(historical_jobs_dynamic["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    country_values = sorted(historical_jobs_dynamic["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
    if not role_values or not country_values:
        st.warning("The historical job dataset needs job_title_short and job_country fields for HR role/country analysis.")
    else:
        preferred_role = "Data Analyst" if "Data Analyst" in role_values else role_values[0]
        preferred_country = "India" if "India" in country_values else country_values[0]
        f1, f2 = st.columns(2)
        with f1:
            selected_role = st.selectbox("Job role", role_values, index=role_values.index(preferred_role), key="hr_target_role")
        with f2:
            selected_country = st.selectbox("Country", country_values, index=country_values.index(preferred_country), key="hr_target_country")

        selected_role_jobs = historical_jobs_dynamic[
            historical_jobs_dynamic["job_title_short"].fillna("").astype(str).str.strip().eq(selected_role)
            & historical_jobs_dynamic["job_country"].fillna("").astype(str).str.strip().eq(selected_country)
        ].copy()
        selected_role_profile = tp_backend.skill_demand(selected_role_jobs)
        rising_count = int((trend_data["trend"] == "Rising").sum()) if not trend_data.empty else 0
        stable_count = int((trend_data["trend"] == "Stable").sum()) if not trend_data.empty else 0
        declining_count = int((trend_data["trend"] == "Declining").sum()) if not trend_data.empty else 0
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Historical job postings", f"{len(selected_role_jobs):,}")
        m2.metric("Skills requested in selected market", f"{selected_role_profile.skill.nunique():,}" if not selected_role_profile.empty else "0")
        m3.metric("Rising skill themes", f"{rising_count:,}")
        m4.metric("Stable / Declining themes", f"{stable_count:,} / {declining_count:,}")
        st.caption("Role metrics use the 2023 job sample. Historical trend themes represent the overall market.")

        demand_tab, trend_tab, compare_tab, ai_tab = st.tabs([
            "Employer Skill Demand", "Historical Skill Themes", "Role Comparison", "GenAI for HR Teams"
        ])

        with demand_tab:
            st.subheader(f"Top skills · {selected_role} · {selected_country}")
            if selected_role_profile.empty:
                st.info("No skill data for this role and country. Try another selection.")
            else:
                top_profile = selected_role_profile.head(20).copy()
                d1, d2, d3 = st.columns(3)
                d1.metric("Postings", f"{len(selected_role_jobs):,}")
                d2.metric("Distinct skills", f"{selected_role_profile.skill.nunique():,}")
                d3.metric("Top skill", str(top_profile.iloc[0]["skill"]).title())
                fig = px.bar(
                    top_profile.sort_values("job_count"), x="job_count", y="skill", orientation="h",
                    title="Most requested skills",
                    color="demand_percent", color_continuous_scale=["#B8EDF0", "#12B8C9", "#3273E8"],
                    hover_data={"demand_percent": ":.1f", "job_count": True},
                )
                fig.update_layout(xaxis_title="Job postings mentioning skill", yaxis_title="")
                st.plotly_chart(chart_style(fig, max(430, len(top_profile) * 25)), use_container_width=True)
                display = top_profile.rename(columns={
                    "skill": "Skill", "job_count": "Postings mentioning skill", "demand_percent": "Share of selected postings (%)"
                })
                st.dataframe(display, use_container_width=True, hide_index=True)
                st.caption("Percentages show the share of selected postings, not the entire labor market.")

        with trend_tab:
            st.subheader("Historical skill trends")
            if trend_data.empty:
                st.warning("The supplied historical_skill_trends.csv does not contain usable trend records.")
            else:
                hist_period = str(trend_data["dataset_period"].dropna().iloc[0]) if "dataset_period" in trend_data and trend_data["dataset_period"].notna().any() else "Historical comparison period not supplied"
                hist_date = str(trend_data["analysis_date"].dropna().max()) if "analysis_date" in trend_data and trend_data["analysis_date"].notna().any() else "Analysis date not supplied"
                st.caption(f"Period: {hist_period} · Updated: {hist_date}")
                counts = trend_data["trend"].value_counts().reindex(["Rising", "Stable", "Declining"], fill_value=0).rename_axis("Theme").reset_index(name="Skills")
                fig = px.bar(counts, x="Theme", y="Skills", color="Theme", title="Skills by trend category",
                    color_discrete_map={"Rising": "#12B8C9", "Stable": "#3273E8", "Declining": "#F16D75"}, text="Skills")
                st.plotly_chart(chart_style(fig, 330), use_container_width=True, config={"displayModeBar": False})
                shown = trend_data.sort_values("change_pp", ascending=False).rename(columns={
                    "skill": "Skill", "early_demand": "Early-period demand (%)", "late_demand": "Late-period demand (%)",
                    "change_pp": "Change (percentage points)", "trend": "Skill theme", "dataset_period": "Comparison period",
                    "analysis_date": "Analysis date"
                })
                preferred_cols = [c for c in ["Skill", "Early-period demand (%)", "Late-period demand (%)", "Change (percentage points)", "Skill theme", "Comparison period", "Analysis date"] if c in shown.columns]
                st.dataframe(shown[preferred_cols], use_container_width=True, hide_index=True)
                st.download_button("Download historical skill themes", trend_data.to_csv(index=False), "talentpulse_historical_skill_themes.csv", "text/csv")
                

        with compare_tab:
            st.subheader(f"Compare roles · {selected_country}")
            comparison_roles = [r for r in role_values if r != selected_role]
            if not comparison_roles:
                st.info("Choose at least two roles to compare.")
            else:
                default_compare = "Data Engineer" if "Data Engineer" in comparison_roles else comparison_roles[0]
                comparison_role = st.selectbox("Second role", comparison_roles, index=comparison_roles.index(default_compare), key="hr_comparison_role")
                role_a = selected_role_jobs
                role_b = historical_jobs_dynamic[
                    historical_jobs_dynamic["job_title_short"].fillna("").astype(str).str.strip().eq(comparison_role)
                    & historical_jobs_dynamic["job_country"].fillna("").astype(str).str.strip().eq(selected_country)
                ].copy()
                profile_a, profile_b = tp_backend.skill_demand(role_a).head(15), tp_backend.skill_demand(role_b).head(15)
                left, right = st.columns(2)
                with left:
                    st.markdown(f"**{selected_role}** · {len(role_a):,} postings")
                    st.dataframe(profile_a.rename(columns={"skill": "Skill", "job_count": "Postings", "demand_percent": "Share (%)"}), use_container_width=True, hide_index=True)
                with right:
                    st.markdown(f"**{comparison_role}** · {len(role_b):,} postings")
                    st.dataframe(profile_b.rename(columns={"skill": "Skill", "job_count": "Postings", "demand_percent": "Share (%)"}), use_container_width=True, hide_index=True)
                if role_a.empty or role_b.empty:
                    st.info("One selected role has no postings in this country.")

        with ai_tab:
            st.subheader("Ask GenAI")
            hr_question = st.text_area(
                "Your question",
                value=f"What should HR monitor when hiring for {selected_role} in {selected_country}? Use the selected job evidence and overall historical trends.",
                height=85, key="hr_skill_demand_question",
            )
            if st.button("Generate HR insight", type="primary", key="hr_generate_interpretation"):
                if not GROQ_KEY:
                    st.error("GROQ_API_KEY is missing from .streamlit/secrets.toml.")
                elif selected_role_jobs.empty:
                    st.warning("There are no selected job postings to analyze. Choose another role or country.")
                else:
                    try:
                        # Strictly cap every evidence source so the complete request stays
                        # comfortably below Groq's 8K tokens-per-minute request ceiling.
                        memory_question = (
                            f"Recall historical skill themes for {selected_role} hiring."
                        )
                        hr_memory_store = ensure_memento_store()
                        if hr_memory_store is not None:
                            try:
                                memento_context = str(
                                    tp_memento.recall_text(hr_memory_store, memory_question)
                                )[:240]
                            except Exception as memory_exc:
                                memento_context = f"Memento recall unavailable: {str(memory_exc)[:100]}"
                        else:
                            memento_context = memento_init_error or "Memento store is not configured."

                        role_profile = tp_backend.skill_demand(selected_role_jobs).head(5)
                        role_rows = []
                        for row in role_profile.to_dict("records"):
                            role_rows.append({
                                "skill": str(row.get("skill", ""))[:70],
                                "postings": int(row.get("job_count", 0) or 0),
                                "share_percent": round(float(row.get("demand_percent", 0) or 0), 1),
                            })

                        period = (
                            str(trend_data["dataset_period"].dropna().iloc[0])
                            if "dataset_period" in trend_data and trend_data["dataset_period"].notna().any()
                            else "2023 Jan-Mar vs Oct-Dec"
                        )
                        analysis_date = (
                            str(trend_data["analysis_date"].dropna().max())
                            if "analysis_date" in trend_data and trend_data["analysis_date"].notna().any()
                            else "2026-11-21"
                        )
                        theme_counts = {
                            theme: int((trend_data["trend"] == theme).sum())
                            for theme in ["Rising", "Stable", "Declining"]
                        }
                        trend_examples = {}
                        if not trend_data.empty:
                            cols = [c for c in ["skill", "change_pp", "trend"] if c in trend_data.columns]
                            rising = trend_data[trend_data["trend"].eq("Rising")].sort_values("change_pp", ascending=False).head(2)
                            declining = trend_data[trend_data["trend"].eq("Declining")].sort_values("change_pp", ascending=True).head(2)
                            role_skill_names = {str(x).casefold() for x in role_profile.get("skill", [])}
                            stable = trend_data[
                                trend_data["trend"].eq("Stable")
                                & trend_data["skill"].astype(str).str.casefold().isin(role_skill_names)
                            ].head(2)
                            for theme, frame in [("Rising", rising), ("Stable", stable), ("Declining", declining)]:
                                trend_examples[theme] = [
                                    {"skill": str(r.get("skill", ""))[:55], "change_pp": round(float(r.get("change_pp", 0) or 0), 2)}
                                    for r in frame[cols].to_dict("records")
                                ]

                        evidence = {
                            "role": selected_role,
                            "country": selected_country,
                            "historical_postings_in_sample": int(len(selected_role_jobs)),
                            "role_top_skills": role_rows,
                            "historical_period": period,
                            "historical_analysis_date": analysis_date,
                            "historical_scope": "overall market; not role-specific",
                            "trend_rule": "Rising > +1.50 pp; Declining < -1.50 pp; otherwise Stable",
                            "theme_counts_out_of_65": theme_counts,
                            "examples": trend_examples,
                            "memento_recall": memento_context,
                        }
                        user_content = (
                            str(hr_question)[:320]
                            + "\nUse only this compact evidence; distinguish measured facts from HR interpretation:\n"
                            + json.dumps(evidence, ensure_ascii=False, separators=(",", ":"), default=str)
                        )[:4200]
                        system_content = (
                            "You are TalentPulse AI for HR teams. Use only supplied evidence; never invent facts. "
                            "The role sample and 2023 overall-market trend comparison are different scopes. "
                            "State the sample size, keep historical dates clear, and separate measurements from "
                            "HR interpretation. Give a concise answer under headings: Evidence, Historical themes, "
                            "HR interpretation, Monitor next."
                        )
                        with st.spinner("Analyzing a compact evidence sample and Memento memory..."):
                            result = tp_backend.groq_chat(
                                [
                                    {"role": "system", "content": system_content},
                                    {"role": "user", "content": user_content},
                                ],
                                api_key=GROQ_KEY,
                                model=GROQ_MODEL,
                                temperature=0.2,
                                max_tokens=350,
                            )
                        st.session_state["hr_skill_demand_result"] = result
                    except Exception as exc:
                        st.error(f"HR skill-demand interpretation could not be generated: {exc}")
            if st.session_state.get("hr_skill_demand_result"):
                st.markdown("#### AI insight")
                st.markdown(st.session_state["hr_skill_demand_result"])
elif page == "Job Postings":
    page_header("06 / JOB EVIDENCE", "Job Postings", "Search and review job records collected or saved in TalentPulse.", "06")
    st.caption("Showing current Firecrawl results and saved job records.")
    view = live_evidence_jobs.copy()
    query = st.text_input("Search title, company, skill, or location", placeholder="e.g. Python, Data Analyst, SQL", key="job_postings_search")
    source_options = ["All sources"] + sorted(view.source_type.dropna().astype(str).unique().tolist()) if not view.empty else ["All sources"]
    selected_source = st.selectbox("Source", source_options, key="job_postings_source")
    if selected_source != "All sources":
        view = view[view.source_type.eq(selected_source)]
    if query:
        mask = pd.Series(False, index=view.index)
        for col in ["job_title", "job_title_short", "company_name", "job_location", "job_country", "job_skills"]:
            if col in view.columns:
                mask |= view[col].astype(str).str.contains(query, case=False, na=False)
        view = view[mask]
    st.caption(f"{len(view):,} job posting(s)")
    display_cols = [c for c in ["job_title", "company_name", "job_location", "job_country", "job_skills", "source_type", "observed_at", "source_url"] if c in view.columns]
    display = view[display_cols].copy()
    for col in display.columns:
        if col != "source_url":
            display[col] = display[col].apply(pretty_cell)
    st.dataframe(display, use_container_width=True, hide_index=True,
        column_config={"source_url": st.column_config.LinkColumn("Source URL")})
    st.download_button("Download CSV", view.to_csv(index=False), "talentpulse_job_evidence_filtered.csv", "text/csv")
    if "salary_year_avg" in jobs.columns:
        salary = pd.to_numeric(jobs.salary_year_avg, errors="coerce").dropna()
        if len(salary):
            st.metric("Average reported salary · 2023", f"${salary.mean():,.0f}",
                help=f"Mean of {len(salary):,} historical records with a reported annual salary. Missing salary values are excluded.")

# ===================== LIVE JOB SCRAPER =====================
elif page == "Live Job Scraper":
    page_header("07 / LIVE EXTRACTION", "Live Job Scraper", "Find public job postings and extract employer-requested skills.", "07")
    with st.expander("Search job postings", expanded=True):
        search_col1, search_col2 = st.columns([1.2, 1])
        with search_col1:
            market_query = st.text_input("Job role or search phrase", value="Data Analyst", key="firecrawl_market_query")
        with search_col2:
            market_location = st.text_input("Location", value="India", key="firecrawl_market_location")
        result_limit = st.slider(
            "Maximum search results", min_value=1, max_value=3, value=1,
            key="firecrawl_market_limit",
            help="Each result uses a Groq extraction request. Start with 1 result to limit API usage.",
        )
        career_domains_text = st.text_input(
            "Career-page domains (optional, comma-separated)",
            placeholder="careers.company.com, jobs.industry.org",
            help="Leave blank to search the web, or enter domains to focus the search.",
            key="firecrawl_career_domains",
        )
        career_domains = [x.strip().removeprefix("https://").removeprefix("http://").strip("/") for x in career_domains_text.split(",") if x.strip()]
        if st.button("Search jobs", type="primary", key="firecrawl_market_search"):
            if not FIRECRAWL_KEY:
                st.error("Firecrawl key missing in .streamlit/secrets.toml")
            elif not GROQ_KEY:
                st.error("Groq key missing in .streamlit/secrets.toml")
            elif not market_query.strip():
                st.warning("Enter a job role or search phrase.")
            else:
                try:
                    search_text = f"{market_query.strip()} job posting vacancies {market_location.strip()}".strip()
                    with st.spinner("Searching and extracting job details..."):
                        result_frame = tp_backend.search_and_extract_jobs(
                            search_text, FIRECRAWL_KEY, GROQ_KEY, limit=result_limit,
                            location=market_location.strip() or None, model=GROQ_MODEL,
                            include_domains=career_domains or None)
                    st.session_state["firecrawl_search_results"] = result_frame.to_dict("records")
                    st.session_state["firecrawl_search_query"] = search_text
                    st.success(f"Retrieved and analyzed {len(result_frame)} job posting(s). Review the records before saving.")
                except Exception as exc:
                    st.error(f"Live job search failed: {exc}")
        search_rows = st.session_state.get("firecrawl_search_results", [])
        if search_rows:
            results_frame = pd.DataFrame(search_rows)
            preview_cols = [c for c in ["job_title", "company", "location", "job_country", "job_posted_date", "skills", "source_url"] if c in results_frame.columns]
            preview = results_frame[preview_cols].copy()
            for c in ["skills"]:
                if c in preview:
                    preview[c] = preview[c].apply(lambda x: ", ".join(tp_backend.parse_skills(x)))
            st.dataframe(preview, use_container_width=True, hide_index=True,
                column_config={"source_url": st.column_config.LinkColumn("Source URL")})
            if st.button("Save jobs", type="primary", key="save_firecrawl_results"):
                new_rows_for_db = []
                for item in search_rows:
                    source = canonicalize_job_url(str(item.get("source_url", "")))
                    if not source:
                        continue
                    skills = clean_skill_list(item.get("skills", []))
                    row = {
                        "source_url": source,
                        "job_title": str(item.get("job_title") or "Not specified"),
                        "company": str(item.get("company") or "Not specified"),
                        "location": str(item.get("location") or "Not specified"),
                        "experience": str(item.get("experience") or "Not specified"),
                        "skills": "; ".join(skills),
                        "responsibilities": "; ".join(item.get("responsibilities", [])),
                        "analysis": json.dumps(item.get("extracted", {}), ensure_ascii=False),
                        "scraped_at": str(item.get("observed_at") or datetime.now().isoformat(timespec="seconds")),
                    }
                    existing_idx = live_jobs.index[live_jobs.source_url.apply(canonicalize_job_url) == source].tolist()
                    if existing_idx:
                        live_jobs.loc[existing_idx[0], JOB_COLUMNS] = [row.get(col, "") for col in JOB_COLUMNS]
                    else:
                        live_jobs.loc[len(live_jobs)] = {col: row.get(col, "") for col in JOB_COLUMNS}
                    live_skills = live_skills[live_skills.source_url.apply(canonicalize_job_url) != source].copy()
                    for skill in skills:
                        live_skills.loc[len(live_skills)] = {"skill": skill, "source_url": source,
                            "job_title": row["job_title"], "company": row["company"], "scraped_at": row["scraped_at"]}
                    item_db = dict(item)
                    item_db["source_url"] = source
                    item_db["source_type"] = "firecrawl_live_search"
                    new_rows_for_db.append(item_db)
                live_jobs = merge_duplicate_jobs(live_jobs)
                live_skills = merge_duplicate_skills(live_skills)
                persist_live_data()
                if new_rows_for_db:
                    tp_backend.save_job_evidence(BACKEND_DB_PATH, new_rows_for_db)
                    saved_frame = tp_backend.normalize_job_frame(pd.DataFrame(new_rows_for_db), "firecrawl_live_search")
                    snapshot_query = st.session_state.get("firecrawl_search_query", "")
                    tp_backend.save_market_snapshot(BACKEND_DB_PATH, saved_frame, "firecrawl_live_search", snapshot_query, {"location": market_location, "career_page_domains": career_domains})
                    try:
                        live_memory_store = ensure_memento_store()
                        if live_memory_store is not None:
                            memento_result = tp_memento.ingest_market_snapshot_once(
                                live_memory_store, MEMENTO_STATE_PATH, saved_frame,
                                "firecrawl_live_search", snapshot_query, str(datetime.now().astimezone().isoformat(timespec="seconds")),
                            )
                            st.session_state["memento_last_ingestion"] = memento_result.get("status", "stored")
                            st.session_state.pop("_tp_genai_memento_context_loaded", None)
                            st.session_state.pop("_tp_genai_memento_context", None)
                        else:
                            st.session_state["memento_last_ingestion"] = memento_init_error or "not configured"
                    except Exception as memory_exc:
                        st.session_state["memento_last_ingestion"] = f"failed: {memory_exc}"
                st.session_state.pop("firecrawl_search_results", None)
                st.success("Jobs saved. Current demand and Job Postings are updated.")
                st.rerun()
    st.divider()
    st.subheader("Scrape a job URL")
    url = st.text_input("Job posting URL", placeholder="https://...", key="live_scrape_url")
    if st.button("Fetch job page", type="primary"):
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
        st.subheader("Extract job details with AI")
        if st.button("Analyze with AI", type="primary"):
            page_rule = (
                "This is a SEARCH RESULTS PAGE with several jobs. Extract only the first complete job listing at the top. "
                "Do not combine facts from other companies or listings. Ignore related jobs, navigation, salary-search links, "
                "employer links, footer text, and snippets belonging to other job titles. If a field cannot be tied clearly "
                "to that first listing, return null or an empty array."
                if is_search_page else
                "This is intended to be one individual job posting. Extract only facts that belong to this posting."
            )
            prompt = f"Extract this job posting. Return STRICT JSON with keys job_title, company, location, experience, skills (array), responsibilities (array), job_type.\n{page_rule}\nUse only explicit facts. Keep skills specific and responsibilities concise.\nTEXT:\n{content[:5000]}"
            try:
                with st.spinner("Analyzing job details and skill signals..."):
                    raw = groq_chat([
                        {"role": "system", "content": "You are a precise job-posting extraction engine. Return valid JSON only. Never invent details or mix separate job listings."},
                        {"role": "user", "content": prompt},
                    ], temperature=.1, max_tokens=650)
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
                st.info("No responsibilities found on this page.")
            skills = clean_skill_list(obj.get("skills", []))
            if skills:
                st.write("**Skills identified**")
                st.dataframe(pd.DataFrame({"Skill": skills}), use_container_width=True, hide_index=True)
                if is_search_page:
                    st.caption("Search-page results may need verification against the original job posting.")
            else:
                st.warning("No skills found. Try the direct job-details URL.")
            analysis_md = st.session_state.get("analysis_md", "")
            st.download_button("Download AI job report (Markdown)", analysis_md, "talentpulse_job_report.md", "text/markdown")
            if st.button("Save job and skills", key="save_scraped_job"):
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
                db_row = dict(row)
                db_row["source_type"] = "manual_firecrawl_scrape"
                tp_backend.save_job_evidence(BACKEND_DB_PATH, [db_row])
                db_frame = tp_backend.normalize_job_frame(pd.DataFrame([db_row]), "manual_firecrawl_scrape")
                snapshot_stamp = str(datetime.now().astimezone().isoformat(timespec="seconds"))
                tp_backend.save_market_snapshot(BACKEND_DB_PATH, db_frame, "manual_firecrawl_scrape", source, {"source_url": source})
                memory_status = "not configured"
                try:
                    manual_memory_store = ensure_memento_store()
                    if manual_memory_store is not None:
                        memory_result = tp_memento.ingest_market_snapshot_once(
                            manual_memory_store, MEMENTO_STATE_PATH, db_frame,
                            "manual_firecrawl_scrape", source, snapshot_stamp,
                        )
                        memory_status = memory_result.get("status", "stored")
                        st.session_state.pop("_tp_genai_memento_context_loaded", None)
                        st.session_state.pop("_tp_genai_memento_context", None)
                    else:
                        memory_status = memento_init_error or "not configured"
                except Exception as memory_exc:
                    memory_status = f"failed: {memory_exc}"
                st.success(f"Job and skills saved. Memory status: {memory_status}.")
                st.rerun()
            st.download_button(
                "Download skills CSV", pd.DataFrame({"Skill": skills}).to_csv(index=False),
                "extracted_skills.csv", "text/csv",
            )
    else:
        st.info("Scrape a job URL to begin.")

# ===================== GENAI INSIGHTS =====================
elif page=="GenAI Insights":
    page_header("08 / AI INTELLIGENCE", "GenAI Insights", "Generate evidence-backed reports and ask questions about skill demand.", "08")
    evidence_choice = st.radio("Evidence source", ["Current Firecrawl sample + saved jobs", "Historical 2023 job dataset"], horizontal=True, key="genai_evidence_choice")
    if evidence_choice == "Historical 2023 job dataset":
        ai_roles = sorted(historical_jobs_dynamic["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
        ai_countries = sorted(historical_jobs_dynamic["job_country"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not historical_jobs_dynamic.empty else []
        ai_f1, ai_f2 = st.columns(2)
        with ai_f1:
            ai_role = st.selectbox("Job-role filter", ["All roles"] + ai_roles, key="genai_history_role")
        with ai_f2:
            ai_country = st.selectbox("Country filter", ["All countries"] + ai_countries, key="genai_history_country")
        selected_evidence = tp_backend.filter_jobs(historical_jobs_dynamic, role=ai_role, country=ai_country)
        evidence_label = f"Historical 2023 dataset; role={ai_role}; country={ai_country}"
        momentum_ai = tp_backend.skill_momentum(selected_evidence, window_months=3, min_baseline=3)
    else:
        ai_roles = sorted(live_evidence_jobs["job_title_short"].dropna().astype(str).str.strip().loc[lambda x: x.ne("")].unique().tolist()) if not live_evidence_jobs.empty else []
        ai_role = st.selectbox("Current job-role filter", ["All roles"] + ai_roles, key="genai_live_role")
        selected_evidence = tp_backend.filter_jobs(live_evidence_jobs, role=ai_role)
        evidence_label = f"Current Firecrawl sample and saved live jobs; role={ai_role}"
        momentum_ai = pd.DataFrame()

    ai_demand = tp_backend.skill_demand(selected_evidence)
    ai_pairs = tp_backend.skill_pairs(selected_evidence, top_n=25)
    a1,a2,a3=st.columns(3)
    a1.metric("Postings analyzed", f"{len(selected_evidence):,}")
    a2.metric("Skills extracted", f"{ai_demand.skill.nunique():,}")
    a3.metric("Skill combinations", f"{len(ai_pairs):,}")
    with st.expander("View selected evidence"):
        st.dataframe(ai_demand.head(30), use_container_width=True, hide_index=True)
        if not ai_pairs.empty:
            st.dataframe(ai_pairs.head(15), use_container_width=True, hide_index=True)
        st.caption(evidence_label)

    memento_question = "Summarize historical skill-demand observations, including rising, stable, and declining skill themes, with dates and evidence sources."
    memento_context = ""
    if memento_store is not None:
        # The same memory question was being recalled on every widget/filter rerun.
        # Reuse the session result until a new job snapshot is ingested.
        if not st.session_state.get("_tp_genai_memento_context_loaded", False):
            try:
                recalled_context = tp_memento.recall_text(memento_store, memento_question)
            except Exception as memory_exc:
                recalled_context = f"Memento recall unavailable: {memory_exc}"
            st.session_state["_tp_genai_memento_context"] = recalled_context
            st.session_state["_tp_genai_memento_context_loaded"] = True
        memento_context = st.session_state.get("_tp_genai_memento_context", "")
    with st.expander("Historical memory context"):
        st.write(memento_context or "No Memento memory was retrieved. Configure Memento to enable historical recall.")

    if st.button("Generate market report", type="primary", key="genai_market_report"):
        if not GROQ_KEY:
            st.error("Groq key missing in .streamlit/secrets.toml")
        elif selected_evidence.empty:
            st.warning("The selected evidence source contains no job postings to analyze.")
        else:
            try:
                with st.spinner("GenAI is analyzing the selected job evidence..."):
                    report = tp_backend.generate_market_insights(selected_evidence, GROQ_KEY, GROQ_MODEL, evidence_label, memento_context)
                st.session_state["genai_market_report_result"] = report
                st.session_state["genai_market_report_label"] = evidence_label
            except Exception as exc:
                st.error(f"AI report generation failed: {exc}")
    if st.session_state.get("genai_market_report_result"):
        st.subheader("Market report")
        st.caption(st.session_state.get("genai_market_report_label", ""))
        st.markdown(st.session_state["genai_market_report_result"])

    if "chat_history" not in st.session_state: st.session_state.chat_history=[]
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]): st.markdown(msg["content"])
    question=st.chat_input("Ask about skill demand or hiring trends...")
    if question:
        st.session_state.chat_history.append({"role":"user","content":question})
        ctx=tp_backend.build_ai_context(selected_evidence, evidence_label)
        try:
            with st.spinner("TalentPulse AI is reading the selected job evidence..."):
                answer=groq_chat([
                    {"role":"system","content":("You are TalentPulse AI, an HR and Talent skill-demand analyst. Use only the supplied job evidence and Memento historical memory for factual claims. State the source, date range, and sample size when available. Do not invent counts, dates, rankings, or employer facts. Identify Rising, Stable, and Declining themes only when supported by historical comparisons. Explain that skill co-occurrence is not causation. Separate measured evidence from HR/workforce-planning interpretation and state limitations.\n\nJOB EVIDENCE JSON:\n" + ctx + "\n\nMEMENTO HISTORICAL MEMORY:\n" + memento_context)},
                    {"role":"user","content":question}],temperature=.3,max_tokens=1600)
            st.session_state.chat_history.append({"role":"assistant","content":answer});st.rerun()
        except Exception as e: st.error(f"AI response failed: {e}")
    if st.session_state.chat_history and st.button("Clear chat"):
        st.session_state.chat_history=[];st.session_state.pop("genai_market_report_result",None);st.rerun()

# ===================== MEMENTO MEMORY =====================
elif page == "Memento Memory":
    page_header("10 / KNOWLEDGE BASE", "Memento Memory", "Search dated skill observations from historical and live job evidence.", "10")
    
    if memento_store is None:
        st.error("Memento is unavailable. Check the setup details below.")
        with st.expander("Setup details"):
            st.caption(memento_init_error or "Unknown initialization error")
            st.code('pip install "memento-memory[openai,local-embeddings]"', language="powershell")
            st.caption("Configure GROQ_API_KEY and FIRECRAWL_API_KEY in .streamlit/secrets.toml.")
    else:
        try:
            memory_health = tp_memento.health_dict(memento_store)
            h1, h2, h3, h4 = st.columns(4)
            h1.metric("Entities", f"{int(memory_health.get('node_count', 0)):,}")
            h2.metric("Relationships", f"{int(memory_health.get('edge_count', 0)):,}")
            h3.metric("Properties", f"{int(memory_health.get('active_property_count', 0)):,}")
            h4.metric("Open conflicts", f"{int(memory_health.get('unresolved_conflicts', 0)):,}")
            latest_memory_status = st.session_state.get("memento_last_ingestion", memento_seed_status)
            st.caption(f"Memory status · {latest_memory_status}")
            if memento_init_error:
                st.warning(memento_init_error)
        except Exception as exc:
            st.warning(f"Memento health check could not be read: {exc}")
        st.divider()
        st.subheader("Search stored memory")
        memory_query = st.text_input(
            "Ask about stored skill trends",
            value="Which skills were rising, stable or declining in the 2023 analysis?",
            key="memento_recall_question",
        )
        if st.button("Search memory", type="primary", key="memento_recall_button"):
            try:
                with st.spinner("Retrieving the historical trend memory..."):
                    recall_result = tp_memento.recall_text(memento_store, memory_query)
                st.session_state["memento_recall_result"] = recall_result
            except Exception as exc:
                st.error(f"Memento recall failed: {exc}")
        if st.session_state.get("memento_recall_result"):
            st.markdown(st.session_state["memento_recall_result"])

# ===================== SAVED LIVE JOBS =====================
elif page == "Saved Live Jobs":
    page_header("09 / JOB LIBRARY", "Saved Live Jobs", "Review job postings and skills saved from live extraction.", "09")
    
    if live_jobs.empty:
        st.info("No saved jobs yet. Use Live Job Scraper to add one.")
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
        st.subheader("Skills from saved jobs")
        if live_skills.empty:
            st.info("No saved skills yet. Save a job with extracted skills to see them here.")
        else:
            counts = live_skills.groupby("skill", as_index=False).agg(Job_Count=("source_url", "nunique")).sort_values("Job_Count", ascending=False)
            st.dataframe(counts, use_container_width=True, hide_index=True)
            st.download_button("Download saved skills CSV", live_skills.to_csv(index=False), "talentpulse_saved_live_skills.csv", "text/csv")
            st.caption("Counts show how many saved job postings mention each skill.")

st.divider()
st.markdown("<div class='tp-global-strip' style='margin-top:2rem'><span><strong>TALENTPULSE AI</strong> · SKILL DEMAND INTELLIGENCE</span><span>EMPLOYER DEMAND · SKILL TRENDS · HR INSIGHTS</span></div>", unsafe_allow_html=True)
