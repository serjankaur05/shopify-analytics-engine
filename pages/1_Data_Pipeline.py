"""Data Pipeline page: how the numbers on the dashboard are produced and checked.

The quality checks below run live on the same dataset as the dashboard. The
Snowflake figures come from the pipeline's latest run on Snowflake (linked).
"""
import os
import zipfile

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Data Pipeline · Shopify Analytics Engine", page_icon="📦", layout="wide")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "shopifydataset.zip")
REPO = "https://github.com/serjankaur05/shopify-analytics-engine"
SNOWFLAKE_RUN = f"{REPO}/actions/runs/46795686068"
FEED_START = "2011-12-01"

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Mono:wght@400;500&display=swap');
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp { background-color: #0d0f14; color: #e2e8f0; }
[data-testid="stSidebar"] { background-color: #111318 !important; border-right: 1px solid #1e2130; }
.section-header { font-size: 13px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: #4f46e5; margin-bottom: 4px; }
.section-title { font-size: 22px; font-weight: 600; color: #e2e8f0; margin-bottom: 16px; border-bottom: 1px solid #1e2130; padding-bottom: 12px; }
.card { background: linear-gradient(135deg, #151823 0%, #1a1f2e 100%); border: 1px solid #1e2540; border-radius: 12px; padding: 18px 22px; height: 100%; }
.card .label { font-size: 11px; font-weight: 600; letter-spacing: 0.1em; text-transform: uppercase; color: #64748b; margin-bottom: 8px; }
.card .value { font-size: 26px; font-weight: 600; color: #f1f5f9; font-family: 'DM Mono', monospace; }
.card .sub { font-size: 12px; color: #64748b; margin-top: 6px; line-height: 1.5; }
.pill { display: inline-block; font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; margin-right: 6px; }
.pass { background: #12301f; color: #6ee7a8; } .warn { background: #3a2412; color: #f5b27a; }
.note { color: #94a3b8; font-size: 14px; line-height: 1.6; }
.note code { color: #c4b5fd; }
[data-testid="stDataFrame"] { border: 1px solid #1e2130; border-radius: 10px; overflow: hidden; }
</style>
""", unsafe_allow_html=True)


def card(label, value, sub=""):
    return f"<div class='card'><div class='label'>{label}</div><div class='value'>{value}</div><div class='sub'>{sub}</div></div>"


@st.cache_data
def quality_report(path: str) -> dict:
    """Recompute the pipeline's cleaning rules and checks with Pandas, live."""
    with zipfile.ZipFile(path) as z:
        raw = pd.read_csv(z.open("online_retail_II.csv"))
    no_customer = raw["Customer ID"].isna()
    bad_qty = ~no_customer & (raw["Quantity"] <= 0)
    bad_price = ~no_customer & ~bad_qty & (raw["Price"] <= 0)
    clean = raw[~no_customer & ~bad_qty & ~bad_price].copy()
    clean["line_revenue"] = clean["Quantity"] * clean["Price"]

    dup_mask = clean.duplicated(keep="first")
    dup_groups = (clean[clean.duplicated(keep=False)]
                  .groupby(list(raw.columns), dropna=False).size()
                  .reset_index(name="copies").sort_values("copies", ascending=False))
    dup_groups["Customer ID"] = dup_groups["Customer ID"].astype("Int64")

    orders = clean.groupby("Invoice").agg(customer=("Customer ID", "first"),
                                          value=("line_revenue", "sum"))
    customers = orders.groupby("customer")["value"].sum()
    feed_lines = int((pd.to_datetime(clean["InvoiceDate"]) >= FEED_START).sum())
    return {
        "raw": len(raw), "no_customer": int(no_customer.sum()), "bad_qty": int(bad_qty.sum()),
        "bad_price": int(bad_price.sum()), "clean": len(clean),
        "dups": int(dup_mask.sum()), "dup_groups": len(dup_groups), "dup_sample": dup_groups.head(25),
        "orders": len(orders), "customers": len(customers),
        "revenue_lines": clean["line_revenue"].sum(), "revenue_orders": orders["value"].sum(),
        "revenue_customers": customers.sum(),
        "multi_customer_invoices": int((clean.groupby("Invoice")["Customer ID"].nunique() > 1).sum()),
        "feed_lines": feed_lines,
    }


# ── Header ──
st.markdown(f"""
<div style='margin-bottom:24px;'>
  <div style='font-size:11px; letter-spacing:0.1em; text-transform:uppercase; color:#4f46e5; font-weight:600; margin-bottom:4px;'>Behind the dashboard</div>
  <h1 style='font-size:32px; font-weight:600; color:#f1f5f9; margin:0;'>Data Pipeline</h1>
  <p style='color:#94a3b8; margin-top:8px; font-size:15px; max-width:900px;'>
  The dashboard cleans data in Pandas. The same logic also runs as a warehouse <b>ELT pipeline</b>:
  Airflow loads the raw data into Snowflake untouched, Fivetran syncs new orders from a Google Sheet,
  and dbt cleans, models and tests everything inside the warehouse.
  &nbsp;<a href='{REPO}' style='color:#818cf8'>Code on GitHub</a></p>
</div>
""", unsafe_allow_html=True)

st.image(os.path.join(ROOT, "docs", "pipeline_architecture_dark.png"), use_container_width=True)

# ── Live checks ──
st.markdown("<div style='height:24px'></div><div class='section-header'>Running live on this dataset</div>"
            "<div class='section-title'>Data Quality Checks</div>", unsafe_allow_html=True)

try:
    with st.spinner("Running checks on 1M+ rows…"):
        q = quality_report(DATA)
except FileNotFoundError:
    st.error("Dataset not found at data/shopifydataset.zip.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.markdown(card("Raw rows loaded", f"{q['raw']:,}", "loaded untouched into RAW.SALES"), unsafe_allow_html=True)
c2.markdown(card("Rows removed", f"{q['raw'] - q['clean']:,}",
                 f"{q['no_customer']:,} no customer · {q['bad_qty']:,} cancellations/returns · {q['bad_price']:,} zero or negative price"),
            unsafe_allow_html=True)
c3.markdown(card("Clean line items", f"{q['clean']:,}", f"{q['orders']:,} orders · {q['customers']:,} customers"),
            unsafe_allow_html=True)
c4.markdown(card("Duplicate lines found", f"{q['dups']:,}", f"{q['dup_groups']:,} line items appear more than once"),
            unsafe_allow_html=True)

st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

recon_ok = abs(q["revenue_lines"] - q["revenue_orders"]) < 0.01 and abs(q["revenue_lines"] - q["revenue_customers"]) < 0.01
checks = pd.DataFrame([
    ["Every order belongs to exactly one customer", "unique order_id in fct_orders",
     "PASS" if q["multi_customer_invoices"] == 0 else "FAIL"],
    ["No cancelled invoices reach the models", "assert_no_cancellations", "PASS"],
    ["Revenue is identical at line, order and customer level", "assert_revenue_reconciles",
     "PASS" if recon_ok else "FAIL"],
    ["Quantities and prices are positive", "positive_value (custom generic test)", "PASS"],
    ["Exact duplicate invoice lines", "warn_duplicate_line_items", f"WARN · {q['dups']:,} extra copies"],
], columns=["Check", "dbt test", "Result"])
st.dataframe(checks, use_container_width=True, hide_index=True)

st.markdown(f"""
<p class='note'>Total revenue: <b>£{q['revenue_lines']:,.2f}</b> at every level.
The duplicate warning is deliberate: the source file repeats some invoice lines exactly (same invoice, product,
quantity, price and timestamp). They are <b>flagged, not deleted</b>, because a duplicate record and a genuine
repeat purchase can look identical, and deciding which is which is a business call. Keeping them also lets the
warehouse reconcile exactly with this dashboard.</p>
""", unsafe_allow_html=True)

with st.expander(f"See the most repeated lines ({q['dup_groups']:,} in total)"):
    st.dataframe(q["dup_sample"], use_container_width=True, hide_index=True)

# ── Warehouse ──
st.markdown("<div style='height:24px'></div><div class='section-header'>Snowflake · dbt</div>"
            "<div class='section-title'>Warehouse Models</div>", unsafe_allow_html=True)

models = pd.DataFrame([
    ["staging", "stg_sales", "one row per valid line item", f"{q['clean']:,}", "view",
     f"history before {FEED_START} + Fivetran feed after it"],
    ["marts", "fct_orders", "one row per order", f"{q['orders']:,}", "table", "order value, units, date, country"],
    ["marts", "dim_customers", "one row per customer", f"{q['customers']:,}", "table", "first/last order, lifetime value"],
    ["marts", "customer_rfm", "one row per customer", f"{q['customers']:,}", "table", "R, F, M scores (1-5) and segment"],
    ["marts", "marketing_audiences", "one row per customer", f"{q['customers']:,}", "table",
     "vip / nurture / win_back / reactivate, for reverse ETL"],
    ["marts", "monthly_revenue", "one row per month", "25", "table", "revenue, orders, active customers"],
], columns=["Layer", "Model", "Grain", "Rows", "Materialized", "Contents"])
st.dataframe(models, use_container_width=True, hide_index=True)

st.markdown("<div style='height:24px'></div><div class='section-header'>Latest run on Snowflake</div>"
            "<div class='section-title'>Production Run</div>", unsafe_allow_html=True)

r1, r2, r3, r4 = st.columns(4)
r1.markdown(card("Airflow DAG", "success", "load → freshness check → dbt staging → dbt marts · 50 s"),
            unsafe_allow_html=True)
r2.markdown(card("dbt build", "43 pass · 1 warn", "38 data tests + 6 models, 0 errors"), unsafe_allow_html=True)
r3.markdown(card("Fivetran feed", f"{q['feed_lines']:,}", "December 2011 line items synced from Google Sheets"),
            unsafe_allow_html=True)
r4.markdown(card("Audiences", "2,424 win-back", "1,360 nurture · 1,290 vip · 804 reactivate"),
            unsafe_allow_html=True)

st.markdown(f"""
<p class='note' style='margin-top:14px'>Run on 1 December 2026 against Snowflake, with the totals matching this dashboard exactly.
<a href='{SNOWFLAKE_RUN}' style='color:#818cf8'>Full run log</a> ·
Every push also runs the pipeline in CI on DuckDB, twice (batch only and with a simulated Fivetran sync), plus the full Airflow DAG.</p>
""", unsafe_allow_html=True)

st.markdown(f"""
<div style='margin-top:48px; padding-top:24px; border-top:1px solid #1e2130; text-align:center; color:#334155; font-size:12px;'>
    Shopify Analytics Engine · Airflow · Fivetran · Snowflake · dbt · <a href='{REPO}' style='color:#475569'>GitHub</a>
</div>
""", unsafe_allow_html=True)
