"""Shared look for every page: palette, typography, cards and page chrome."""
import streamlit as st

REPO = "https://github.com/serjankaur05/shopify-analytics-engine"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,300..900&display=swap');
:root {
  --ink:#e6f1f5; --muted:#8aa3b1; --faint:#6c8796; --line:#1b3241; --bg:#07131c; --card:#0c1c28;
  --accent:#7fe7f2; --accent-soft:rgba(127,231,242,.10); --blue:#4aa8d8; --warm:#f2b880; --warm-soft:rgba(242,184,128,.10);
}
html, body, [class*="css"], .stApp, .stMarkdown, button, input { font-family: 'Archivo', system-ui, sans-serif; }
.stApp { background: var(--bg); color: var(--ink); }
.block-container { padding-top: 2.6rem; max-width: 1280px; }
[data-testid="stSidebar"] { background: #0a1822; border-right: 1px solid var(--line); }
[data-testid="stHeader"] { background: transparent; }
h1, h2, h3 { color: var(--ink); letter-spacing: -0.01em; }

.kicker { font-size: 14px; font-weight: 500; color: var(--accent); }
.page-title { font-size: clamp(34px, 4.4vw, 54px); font-weight: 850; font-variation-settings: "wdth" 125; color: var(--ink);
  margin: 6px 0 10px; letter-spacing: -0.02em; line-height: 1; }
.page-sub { color: var(--muted); font-size: 16.5px; max-width: 760px; line-height: 1.6; margin-bottom: 14px; }

.section-header { font-size: 14px; font-weight: 500; color: var(--accent); margin-top: 8px; }
.section-title { font-size: 26px; font-weight: 800; font-variation-settings: "wdth" 118; color: var(--ink); margin: 4px 0 18px;
  padding-bottom: 12px; border-bottom: 1px solid var(--line); letter-spacing: -0.01em; }

.kpi-card, .card { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 18px 20px; height: 100%; }
.kpi-label, .card .label { font-size: 13.5px; font-weight: 500; color: var(--muted); margin-bottom: 8px; }
.kpi-value, .card .value { font-size: clamp(20px, 2vw, 28px); font-weight: 750; font-variation-settings: "wdth" 115; color: var(--accent);
  font-variant-numeric: tabular-nums; white-space: nowrap; }
.card .value { font-size: clamp(18px, 1.55vw, 23px); white-space: normal; line-height: 1.2; }
.kpi-sub, .card .sub { font-size: 13px; color: var(--faint); margin-top: 6px; line-height: 1.45; }
.card.warn { border-left: 3px solid var(--warm); } .card.warn .value { color: var(--warm); }
.card.ok { border-left: 3px solid var(--accent); }

.note { color: var(--muted); font-size: 15px; line-height: 1.65; max-width: 900px; }
.note b { color: var(--ink); }
a, a:visited, .stMarkdown a { color: var(--accent) !important; }
.side-kicker { font-size: 14px; font-weight: 600; color: var(--ink); margin: 6px 0 4px; }
.side-note { font-size: 13px; color: var(--faint); line-height: 1.6; margin-top: 18px; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; }
[data-testid="stPageLink"] a { background: var(--accent-soft); border: 1px solid rgba(127,231,242,.35); border-radius: 999px; }
[data-testid="stTable"] table, .stMarkdown table { border-color: var(--line); }
.stMarkdown th { color: var(--muted); font-weight: 500; }
[data-baseweb="tag"], [data-tag] { background: var(--accent-soft) !important; border: 1px solid rgba(127,231,242,.3); color: var(--accent) !important; }
[data-baseweb="tag"] *, [data-tag] * { color: var(--accent) !important; }
.foot { margin-top: 56px; padding-top: 20px; border-top: 1px solid var(--line); display: flex; justify-content: space-between; color: var(--faint); font-size: 13px; }
</style>
"""


def apply_theme():
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(kicker: str, title: str, subtitle: str = ""):
    st.markdown(f"<div class='kicker'>{kicker}</div><div class='page-title'>{title}</div>"
                f"<div class='page-sub'>{subtitle}</div>", unsafe_allow_html=True)


def section(kicker: str, title: str):
    st.markdown(f"<div style='height:18px'></div><div class='section-header'>{kicker}</div>"
                f"<div class='section-title'>{title}</div>", unsafe_allow_html=True)


def card(label: str, value: str, sub: str = "", tone: str = "") -> str:
    return (f"<div class='card {tone}'><div class='label'>{label}</div><div class='value'>{value}</div>"
            f"<div class='sub'>{sub}</div></div>")


def footer():
    st.markdown(f"<div class='foot'><span>Serjan Kaur</span>"
                f"<a href='{REPO}'>github.com/serjankaur05/shopify-analytics-engine</a></div>",
                unsafe_allow_html=True)
