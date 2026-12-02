import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
from datetime import datetime
import warnings
warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# PAGE CONFIG
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="Shopify Analytics Engine",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────
# CUSTOM CSS — clean dark analytics aesthetic
# ─────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background-color: #0d0f14;
    color: #e2e8f0;
}

/* Sidebar */
[data-testid="stSidebar"] {
    background-color: #111318 !important;
    border-right: 1px solid #1e2130;
}

[data-testid="stSidebar"] .stMarkdown h1,
[data-testid="stSidebar"] .stMarkdown h2,
[data-testid="stSidebar"] .stMarkdown h3 {
    color: #94a3b8;
}

/* KPI Cards */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 16px;
    margin-bottom: 32px;
}

.kpi-card {
    background: linear-gradient(135deg, #151823 0%, #1a1f2e 100%);
    border: 1px solid #1e2540;
    border-radius: 12px;
    padding: 20px 24px;
    position: relative;
    overflow: hidden;
}

.kpi-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: linear-gradient(90deg, #4f46e5, #7c3aed);
}

.kpi-label {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #64748b;
    margin-bottom: 8px;
}

.kpi-value {
    font-size: 26px;
    font-weight: 600;
    color: #f1f5f9;
    font-family: 'DM Mono', monospace;
    line-height: 1.2;
}

.kpi-sub {
    font-size: 12px;
    color: #475569;
    margin-top: 6px;
}

/* Section headers */
.section-header {
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #4f46e5;
    margin-bottom: 4px;
}

.section-title {
    font-size: 22px;
    font-weight: 600;
    color: #e2e8f0;
    margin-bottom: 20px;
    border-bottom: 1px solid #1e2130;
    padding-bottom: 12px;
}

/* Divider */
hr {
    border-color: #1e2130 !important;
}

/* Plotly chart backgrounds */
.js-plotly-plot .plotly .bg {
    fill: transparent !important;
}

/* Table overrides */
[data-testid="stDataFrame"] {
    border: 1px solid #1e2130;
    border-radius: 10px;
    overflow: hidden;
}

/* Streamlit metric widget */
[data-testid="metric-container"] {
    background: #151823;
    border: 1px solid #1e2540;
    border-radius: 10px;
    padding: 16px;
}
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
# DATA FUNCTIONS
# ─────────────────────────────────────────────

@st.cache_data
def load_data(filepath: str) -> pd.DataFrame:
    """
    Load raw Online Retail II dataset.
    Supports .csv, .zip (containing a CSV or XLSX), and .xlsx files.
    """
    import zipfile, os

    ext = os.path.splitext(filepath)[1].lower()

    if ext == ".zip":
        with zipfile.ZipFile(filepath, "r") as z:
            names = z.namelist()
            csv_files = [n for n in names if n.lower().endswith(".csv")]
            xlsx_files = [n for n in names if n.lower().endswith(".xlsx")]
            if csv_files:
                with z.open(csv_files[0]) as f:
                    try:
                        df = pd.read_csv(f, encoding="utf-8")
                    except UnicodeDecodeError:
                        with z.open(csv_files[0]) as f2:
                            df = pd.read_csv(f2, encoding="latin-1")
            elif xlsx_files:
                with z.open(xlsx_files[0]) as f:
                    xl = pd.ExcelFile(f)
                    frames = [xl.parse(s) for s in xl.sheet_names]
                    df = pd.concat(frames, ignore_index=True)
            else:
                raise FileNotFoundError(f"No CSV or XLSX inside zip. Contents: {names}")
    elif ext in (".xlsx", ".xls"):
        xl = pd.ExcelFile(filepath)
        frames = [xl.parse(s) for s in xl.sheet_names]
        df = pd.concat(frames, ignore_index=True)
    else:
        try:
            df = pd.read_csv(filepath, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(filepath, encoding="latin-1")

    return df


@st.cache_data
def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean the raw dataset:
    - Remove cancellations (Quantity <= 0)
    - Remove rows with missing Customer ID
    - Parse InvoiceDate to datetime
    - Add TotalPrice column
    """
    df = df.copy()

    # Drop missing Customer IDs
    df = df.dropna(subset=["Customer ID"])

    # Remove cancellations and returns
    df = df[df["Quantity"] > 0]
    df = df[df["Price"] > 0]

    # Parse dates
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    df = df.dropna(subset=["InvoiceDate"])

    # Feature engineering
    df["TotalPrice"] = df["Quantity"] * df["Price"]
    df["Customer ID"] = df["Customer ID"].astype(int).astype(str)

    return df


@st.cache_data
def build_orders_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate line-item rows to order-level.
    Returns one row per invoice.
    """
    orders = (
        df.groupby("Invoice")
        .agg(
            order_date=("InvoiceDate", "min"),
            customer_id=("Customer ID", "first"),
            country=("Country", "first"),
            order_value=("TotalPrice", "sum"),
            num_items=("Quantity", "sum"),
        )
        .reset_index()
        .rename(columns={"Invoice": "order_id"})
    )
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    orders["month"] = orders["order_date"].dt.to_period("M").astype(str)
    orders["date"] = orders["order_date"].dt.date
    return orders


@st.cache_data
def compute_kpis(orders: pd.DataFrame) -> dict:
    """Compute top-line store KPIs."""
    total_revenue = orders["order_value"].sum()
    total_orders = len(orders)
    unique_customers = orders["customer_id"].nunique()
    aov = total_revenue / total_orders if total_orders else 0

    # Repeat customer rate
    order_counts = orders.groupby("customer_id")["order_id"].count()
    repeat_customers = (order_counts > 1).sum()
    repeat_rate = repeat_customers / unique_customers if unique_customers else 0

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "unique_customers": unique_customers,
        "aov": aov,
        "repeat_rate": repeat_rate,
        "repeat_customers": int(repeat_customers),
    }


@st.cache_data
def compute_revenue_trends(orders: pd.DataFrame) -> pd.DataFrame:
    """Monthly revenue and order counts."""
    monthly = (
        orders.groupby("month")
        .agg(revenue=("order_value", "sum"), orders=("order_id", "count"))
        .reset_index()
        .sort_values("month")
    )
    return monthly


@st.cache_data
def compute_product_analytics(df: pd.DataFrame) -> pd.DataFrame:
    """Top products by revenue and quantity."""
    product = (
        df.groupby("Description")
        .agg(
            revenue=("TotalPrice", "sum"),
            quantity=("Quantity", "sum"),
            orders=("Invoice", "nunique"),
        )
        .reset_index()
        .sort_values("revenue", ascending=False)
    )
    return product


@st.cache_data
def compute_customer_analytics(orders: pd.DataFrame) -> pd.DataFrame:
    """Customer-level spending and order frequency."""
    customer = (
        orders.groupby("customer_id")
        .agg(
            total_spend=("order_value", "sum"),
            num_orders=("order_id", "count"),
            avg_order_value=("order_value", "mean"),
            first_order=("order_date", "min"),
            last_order=("order_date", "max"),
        )
        .reset_index()
        .sort_values("total_spend", ascending=False)
    )
    customer["avg_order_value"] = customer["avg_order_value"].round(2)
    customer["total_spend"] = customer["total_spend"].round(2)
    return customer


@st.cache_data
def compute_rfm(orders: pd.DataFrame) -> pd.DataFrame:
    """
    Compute RFM (Recency, Frequency, Monetary) scores per customer.
    Reference date = day after the latest transaction.
    """
    snapshot_date = orders["order_date"].max() + pd.Timedelta(days=1)

    rfm = (
        orders.groupby("customer_id")
        .agg(
            last_purchase=("order_date", "max"),
            Frequency=("order_id", "count"),
            Monetary=("order_value", "sum"),
        )
        .reset_index()
    )

    rfm["Recency"] = (snapshot_date - rfm["last_purchase"]).dt.days
    rfm = rfm.drop(columns=["last_purchase"])
    rfm["Monetary"] = rfm["Monetary"].round(2)

    # RFM scores (1–5 quintiles, higher is better)
    rfm["R_Score"] = pd.qcut(rfm["Recency"], q=5, labels=[5, 4, 3, 2, 1], duplicates="drop").astype(float)
    rfm["F_Score"] = pd.qcut(rfm["Frequency"].rank(method="first"), q=5, labels=[1, 2, 3, 4, 5]).astype(float)
    rfm["M_Score"] = pd.qcut(rfm["Monetary"].rank(method="first"), q=5, labels=[1, 2, 3, 4, 5]).astype(float)
    rfm["RFM_Score"] = rfm["R_Score"] + rfm["F_Score"] + rfm["M_Score"]

    # Segment labels
    def segment(row):
        score = row["RFM_Score"]
        if score >= 13:
            return "Champions"
        elif score >= 10:
            return "Loyal Customers"
        elif score >= 7:
            return "At Risk"
        elif score >= 5:
            return "Need Attention"
        else:
            return "Lost"

    rfm["Segment"] = rfm.apply(segment, axis=1)
    rfm = rfm.sort_values("RFM_Score", ascending=False)

    return rfm[["customer_id", "Recency", "Frequency", "Monetary", "R_Score", "F_Score", "M_Score", "RFM_Score", "Segment"]]


# ─────────────────────────────────────────────
# CHART HELPERS
# ─────────────────────────────────────────────

CHART_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="DM Sans", color="#94a3b8", size=12),
    margin=dict(l=0, r=0, t=30, b=0),
    xaxis=dict(showgrid=False, showline=False, tickfont=dict(color="#64748b")),
    yaxis=dict(gridcolor="#1e2130", showline=False, tickfont=dict(color="#64748b")),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8")),
)

ACCENT_COLORS = ["#4f46e5", "#7c3aed", "#0ea5e9", "#06b6d4", "#10b981", "#f59e0b"]


def revenue_trend_chart(monthly: pd.DataFrame) -> go.Figure:
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(
        go.Bar(
            x=monthly["month"],
            y=monthly["revenue"],
            name="Revenue (£)",
            marker_color="#4f46e5",
            opacity=0.85,
        ),
        secondary_y=False,
    )

    fig.add_trace(
        go.Scatter(
            x=monthly["month"],
            y=monthly["orders"],
            name="Orders",
            line=dict(color="#06b6d4", width=2.5),
            mode="lines+markers",
            marker=dict(size=5),
        ),
        secondary_y=True,
    )

    fig.update_layout(**CHART_LAYOUT, title=None, barmode="overlay")
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    fig.update_yaxes(title_text="Revenue (£)", secondary_y=False, tickformat=",.0f", gridcolor="#1e2130", tickfont=dict(color="#64748b"))
    fig.update_yaxes(title_text="Orders", secondary_y=True, showgrid=False, tickfont=dict(color="#64748b"))
    return fig


def top_products_chart(products: pd.DataFrame, n: int = 10) -> go.Figure:
    top = products.nlargest(n, "revenue").sort_values("revenue")
    top["Description"] = top["Description"].str.title().str[:35]

    fig = go.Figure(
        go.Bar(
            x=top["revenue"],
            y=top["Description"],
            orientation="h",
            marker=dict(
                color=top["revenue"],
                colorscale=[[0, "#1e2540"], [1, "#4f46e5"]],
                showscale=False,
            ),
            text=top["revenue"].apply(lambda v: f"£{v:,.0f}"),
            textposition="outside",
            textfont=dict(color="#94a3b8", size=11),
        )
    )
    fig.update_layout(**CHART_LAYOUT, height=420)
    fig.update_yaxes(tickfont=dict(color="#94a3b8", size=11), showgrid=False)
    fig.update_xaxes(tickformat=",.0f", showgrid=True, gridcolor="#1e2130")
    return fig


def rfm_segment_donut(rfm: pd.DataFrame) -> go.Figure:
    seg_counts = rfm["Segment"].value_counts().reset_index()
    seg_counts.columns = ["Segment", "Count"]

    colors = ["#4f46e5", "#7c3aed", "#0ea5e9", "#10b981", "#f59e0b"]

    fig = go.Figure(
        go.Pie(
            labels=seg_counts["Segment"],
            values=seg_counts["Count"],
            hole=0.6,
            marker=dict(colors=colors[:len(seg_counts)]),
            textinfo="label+percent",
            textfont=dict(size=12, color="#e2e8f0"),
        )
    )
    fig.update_layout(**CHART_LAYOUT, showlegend=False, height=300)
    fig.update_layout(
        margin=dict(l=20, r=20, t=20, b=20),
        annotations=[dict(text="Segments", x=0.5, y=0.5, font_size=14, font_color="#94a3b8", showarrow=False)],
    )
    return fig


def country_bar_chart(orders: pd.DataFrame, n: int = 10) -> go.Figure:
    country_rev = (
        orders.groupby("country")["order_value"]
        .sum()
        .reset_index()
        .sort_values("order_value", ascending=False)
        .head(n)
    )

    fig = px.bar(
        country_rev,
        x="country",
        y="order_value",
        color_discrete_sequence=["#4f46e5"],
    )
    fig.update_traces(marker_opacity=0.85)
    fig.update_layout(**CHART_LAYOUT, xaxis_title=None, yaxis_title="Revenue (£)", height=320)
    fig.update_yaxes(tickformat=",.0f", gridcolor="#1e2130", tickfont=dict(color="#64748b"))
    return fig


# ─────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
    <div style='padding: 8px 0 24px 0;'>
        <div style='font-size:11px; letter-spacing:0.1em; text-transform:uppercase; color:#4f46e5; font-weight:600;'>Portfolio Project</div>
        <div style='font-size:20px; font-weight:600; color:#e2e8f0; margin-top:4px;'>📦 Analytics Engine</div>
    </div>
    """, unsafe_allow_html=True)

    data_file = st.text_input(
        "Dataset path",
        value="data/shopifydataset.zip",
        help="Relative or absolute path to the Online Retail II CSV file.",
    )

    st.markdown("---")
    st.markdown("### Filters")

    # Placeholder — populated after data load
    country_filter = st.empty()
    date_filter = st.empty()

    st.markdown("---")
    st.markdown("""
    <div style='font-size:11px; color:#334155; line-height:1.6;'>
    Dataset: <b style='color:#475569'>Online Retail II</b><br>
    Dec 2009 – Dec 2011<br>
    UK-based e-commerce store
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# MAIN CONTENT
# ─────────────────────────────────────────────

st.markdown("""
<div style='margin-bottom:32px;'>
    <div style='font-size:11px; letter-spacing:0.1em; text-transform:uppercase; color:#4f46e5; font-weight:600; margin-bottom:4px;'>Ecommerce Intelligence</div>
    <h1 style='font-size:32px; font-weight:600; color:#f1f5f9; margin:0;'>Store Analytics Dashboard</h1>
    <p style='color:#64748b; margin-top:8px; font-size:14px;'>Transform raw transaction data into merchant insights</p>
</div>
""", unsafe_allow_html=True)

# Link to the pipeline page. If the page registry isn't available (e.g. the app started
# before the page was added), fall back to a plain link so the dashboard never breaks.
try:
    st.page_link("pages/1_Data_Pipeline.py",
                 label="See the Airflow + Fivetran + Snowflake + dbt pipeline and live data-quality checks behind these numbers",
                 icon="🛠️")
except Exception:
    st.markdown("🛠️ [See the Airflow + Fivetran + Snowflake + dbt pipeline and live data-quality checks "
                "behind these numbers](Data_Pipeline)")

# ── Load & process ──
try:
    with st.spinner("Loading dataset…"):
        raw = load_data(data_file)
        df = clean_data(raw)
        orders = build_orders_table(df)

except FileNotFoundError:
    st.error(f"**File not found:** `{data_file}`\n\nPlace the dataset CSV at the path above or update the sidebar field.")
    st.stop()

# ── Sidebar filters ──
all_countries = sorted(orders["country"].unique().tolist())
selected_countries = country_filter.multiselect(
    "Countries",
    options=all_countries,
    default=all_countries[:10] if len(all_countries) > 10 else all_countries,
)

min_date = orders["order_date"].min().date()
max_date = orders["order_date"].max().date()
date_range = date_filter.date_input(
    "Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

# Apply filters
if selected_countries:
    orders = orders[orders["country"].isin(selected_countries)]

if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
    start, end = date_range
    orders = orders[(orders["order_date"].dt.date >= start) & (orders["order_date"].dt.date <= end)]
    df = df[df["InvoiceDate"].dt.date >= start]
    df = df[df["InvoiceDate"].dt.date <= end]

# ── KPIs ──
kpis = compute_kpis(orders)

st.markdown("""
<div class='section-header'>Store Overview</div>
<div class='section-title'>Key Performance Indicators</div>
""", unsafe_allow_html=True)

k1, k2, k3, k4, k5 = st.columns(5)

def kpi_card(label, value, sub=""):
    return f"""
    <div class='kpi-card'>
        <div class='kpi-label'>{label}</div>
        <div class='kpi-value'>{value}</div>
        <div class='kpi-sub'>{sub}</div>
    </div>
    """

with k1:
    st.markdown(kpi_card(
        "Total Revenue",
        f"£{kpis['total_revenue']:,.0f}",
        "gross sales"
    ), unsafe_allow_html=True)

with k2:
    st.markdown(kpi_card(
        "Total Orders",
        f"{kpis['total_orders']:,}",
        "completed invoices"
    ), unsafe_allow_html=True)

with k3:
    st.markdown(kpi_card(
        "Customers",
        f"{kpis['unique_customers']:,}",
        "unique buyers"
    ), unsafe_allow_html=True)

with k4:
    st.markdown(kpi_card(
        "Avg Order Value",
        f"£{kpis['aov']:,.2f}",
        "per invoice"
    ), unsafe_allow_html=True)

with k5:
    st.markdown(kpi_card(
        "Repeat Rate",
        f"{kpis['repeat_rate']:.1%}",
        f"{kpis['repeat_customers']:,} returning customers"
    ), unsafe_allow_html=True)

st.markdown("<div style='height:32px'></div>", unsafe_allow_html=True)

# ── Revenue Trends ──
st.markdown("""
<div class='section-header'>Revenue Analytics</div>
<div class='section-title'>Revenue & Order Trends</div>
""", unsafe_allow_html=True)

monthly = compute_revenue_trends(orders)
st.plotly_chart(revenue_trend_chart(monthly), use_container_width=True)

st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

# ── Product + Country ──
st.markdown("""
<div class='section-header'>Product Analytics</div>
<div class='section-title'>Product & Geographic Performance</div>
""", unsafe_allow_html=True)

col_prod, col_geo = st.columns([3, 2])

products = compute_product_analytics(df)

with col_prod:
    st.markdown("**Top 10 Products by Revenue**")
    st.plotly_chart(top_products_chart(products, n=10), use_container_width=True)

with col_geo:
    st.markdown("**Revenue by Country (Top 10)**")
    st.plotly_chart(country_bar_chart(orders, n=10), use_container_width=True)

    st.markdown("**Top 10 Products by Quantity Sold**")
    top_qty = products.nlargest(10, "quantity")[["Description", "quantity", "revenue"]].copy()
    top_qty["Description"] = top_qty["Description"].str.title().str[:30]
    top_qty.columns = ["Product", "Qty Sold", "Revenue (£)"]
    top_qty["Revenue (£)"] = top_qty["Revenue (£)"].apply(lambda x: f"£{x:,.0f}")
    st.dataframe(top_qty, use_container_width=True, hide_index=True)

st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

# ── Customer Analytics ──
st.markdown("""
<div class='section-header'>Customer Analytics</div>
<div class='section-title'>Customer Lifetime Value & Behaviour</div>
""", unsafe_allow_html=True)

customers = compute_customer_analytics(orders)

col_cust_table, col_cust_meta = st.columns([3, 2])

with col_cust_table:
    st.markdown("**Top 20 Customers by Total Spend**")
    display_cust = customers.head(20).copy()
    display_cust["total_spend"] = display_cust["total_spend"].apply(lambda x: f"£{x:,.2f}")
    display_cust["avg_order_value"] = display_cust["avg_order_value"].apply(lambda x: f"£{x:,.2f}")
    display_cust.columns = ["Customer ID", "Total Spend", "Orders", "Avg Order", "First Order", "Last Order"]
    display_cust["First Order"] = pd.to_datetime(display_cust["First Order"]).dt.strftime("%Y-%m-%d")
    display_cust["Last Order"] = pd.to_datetime(display_cust["Last Order"]).dt.strftime("%Y-%m-%d")
    st.dataframe(display_cust, use_container_width=True, hide_index=True)

with col_cust_meta:
    st.markdown("**Spend Distribution**")
    spend_bins = pd.cut(
        customers["total_spend"],
        bins=[0, 100, 500, 1000, 5000, 50000],
        labels=["£0–100", "£101–500", "£501–1K", "£1K–5K", "£5K+"],
    ).value_counts().sort_index()

    fig_dist = go.Figure(
        go.Bar(
            x=spend_bins.index.astype(str),
            y=spend_bins.values,
            marker_color=ACCENT_COLORS[:len(spend_bins)],
            opacity=0.85,
        )
    )
    fig_dist.update_layout(**CHART_LAYOUT, height=260, xaxis_title=None, yaxis_title="# Customers")
    fig_dist.update_yaxes(gridcolor="#1e2130", tickfont=dict(color="#64748b"))
    st.plotly_chart(fig_dist, use_container_width=True)

    st.markdown("**Customer Stats**")
    cs1, cs2 = st.columns(2)
    cs1.metric("Median Spend", f"£{customers['total_spend'].median():,.0f}")
    cs2.metric("Median Orders", f"{customers['num_orders'].median():.0f}")
    cs1.metric("Top 10% Revenue Share", f"{customers.head(int(len(customers)*0.1))['total_spend'].sum() / customers['total_spend'].sum():.1%}")
    cs2.metric("Avg Orders / Customer", f"{customers['num_orders'].mean():.1f}")

st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

# ── RFM Segmentation ──
st.markdown("""
<div class='section-header'>Customer Segmentation</div>
<div class='section-title'>RFM Analysis</div>
""", unsafe_allow_html=True)

rfm = compute_rfm(orders)

col_rfm_chart, col_rfm_table = st.columns([1, 2])

with col_rfm_chart:
    st.markdown("**Segment Distribution**")
    st.plotly_chart(rfm_segment_donut(rfm), use_container_width=True)

    seg_summary = rfm.groupby("Segment").agg(
        Customers=("customer_id", "count"),
        Avg_Monetary=("Monetary", "mean"),
    ).reset_index()
    seg_summary["Avg_Monetary"] = seg_summary["Avg_Monetary"].apply(lambda x: f"£{x:,.0f}")
    seg_summary.columns = ["Segment", "Customers", "Avg. Spend"]
    st.dataframe(seg_summary, use_container_width=True, hide_index=True)

with col_rfm_table:
    st.markdown("**RFM Score Preview (Top 50 Champions)**")
    rfm_display = rfm.head(50).copy()
    rfm_display["Monetary"] = rfm_display["Monetary"].apply(lambda x: f"£{x:,.2f}")
    rfm_display.columns = ["Customer ID", "Recency (days)", "Frequency", "Monetary", "R", "F", "M", "RFM Score", "Segment"]
    st.dataframe(rfm_display, use_container_width=True, hide_index=True, height=460)

# ── Footer ──
st.markdown("""
<div style='margin-top:48px; padding-top:24px; border-top:1px solid #1e2130; text-align:center; color:#334155; font-size:12px;'>
    Shopify Analytics Engine ·  Built with Streamlit & Plotly
</div>
""", unsafe_allow_html=True)