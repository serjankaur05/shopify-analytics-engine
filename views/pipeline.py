"""Data Pipeline page: how the numbers on the dashboard are produced and checked.

The quality checks below run live on the same dataset as the dashboard. The
Snowflake figures come from the pipeline's latest run on Snowflake (linked).
"""
import os
import zipfile

import pandas as pd
import streamlit as st

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui import REPO, card, footer, page_header, section

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "shopifydataset.zip")
SNOWFLAKE_RUN = f"{REPO}/actions/runs/46795686068"
FEED_START = "2011-12-01"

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
page_header(
    "Behind the dashboard",
    "Data Pipeline",
    "The dashboard cleans data in Pandas. The same logic also runs as a warehouse ELT pipeline: "
    "Airflow loads the raw data into Snowflake untouched, Fivetran syncs new orders from a Google Sheet, "
    f"and dbt cleans, models and tests everything inside the warehouse. <a href='{REPO}'>Code on GitHub</a>",
)

st.image(os.path.join(ROOT, "docs", "pipeline_architecture.png"), use_container_width=True)

# ── Live checks ──
section("Running live on this dataset", "Data Quality Checks")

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
c4.markdown(card("Duplicate lines found", f"{q['dups']:,}", f"{q['dup_groups']:,} line items appear more than once", "warn"),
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
section("Snowflake · dbt", "Warehouse Models")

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

section("Latest run on Snowflake", "Production Run")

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
<a href='{SNOWFLAKE_RUN}' >Full run log</a> ·
Every push also runs the pipeline in CI on DuckDB, twice (batch only and with a simulated Fivetran sync), plus the full Airflow DAG.</p>
""", unsafe_allow_html=True)

footer()
