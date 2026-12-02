"""Shared look for every page: palette, typography, cards and page chrome."""
import streamlit as st

REPO = "https://github.com/serjankaur05/shopify-analytics-engine"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
:root {
  --ink:#1b2430; --muted:#5b6675; --faint:#8a94a3; --line:#e4e1d8; --bg:#fbfaf7; --card:#ffffff;
  --accent:#2f6f5e; --accent-soft:#e6f0ec; --blue:#2a7fb8; --warm:#b4542d; --warm-soft:#fbeee6;
}
html, body, [class*="css"], .stApp, .stMarkdown, button, input { font-family: 'Inter', system-ui, sans-serif; }
.stApp { background: var(--bg); color: var(--ink); }
.block-container { padding-top: 2.4rem; max-width: 1280px; }
[data-testid="stSidebar"] { background: #f4f2ec; border-right: 1px solid var(--line); }
h1, h2, h3 { color: var(--ink); letter-spacing: -0.01em; }

.kicker { font-size: 12px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: var(--accent); }
.page-title { font-size: 34px; font-weight: 700; color: var(--ink); margin: 4px 0 6px; letter-spacing: -0.02em; }
.page-sub { color: var(--muted); font-size: 15.5px; max-width: 860px; line-height: 1.55; margin-bottom: 10px; }

.section-header { font-size: 12px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: var(--accent); margin-top: 8px; }
.section-title { font-size: 21px; font-weight: 650; color: var(--ink); margin: 2px 0 16px; padding-bottom: 10px; border-bottom: 1px solid var(--line); }

.kpi-card, .card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; height: 100%; }
.kpi-label, .card .label { font-size: 11.5px; font-weight: 600; letter-spacing: .07em; text-transform: uppercase; color: var(--faint); margin-bottom: 6px; }
.kpi-value, .card .value { font-size: clamp(19px, 1.9vw, 26px); font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; white-space: nowrap; }
.kpi-sub, .card .sub { font-size: 12.5px; color: var(--muted); margin-top: 4px; line-height: 1.45; }
.card.warn { border-left: 4px solid var(--warm); } .card.ok { border-left: 4px solid var(--accent); }

.note { color: var(--muted); font-size: 14.5px; line-height: 1.6; max-width: 980px; }
.note b { color: var(--ink); }
a, a:visited { color: var(--accent); }
.side-kicker { font-size: 12px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: var(--muted); margin: 6px 0 4px; }
.side-note { font-size: 12px; color: var(--faint); line-height: 1.6; margin-top: 18px; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
[data-testid="stPageLink"] a { background: var(--accent-soft); border: 1px solid #cfe0d9; border-radius: 8px; }
.foot { margin-top: 48px; padding-top: 18px; border-top: 1px solid var(--line); display: flex; justify-content: space-between; color: var(--faint); font-size: 12.5px; }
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
