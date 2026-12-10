# 📦 Shopify Analytics Engine

> A production-grade ecommerce analytics dashboard built with Python, Pandas, and Streamlit — demonstrating real-world data science skills for a portfolio.

![Python](https://img.shields.io/badge/Python-3.10+-blue?style=flat-square)
![Streamlit](https://img.shields.io/badge/Streamlit-1.32+-red?style=flat-square)
![Plotly](https://img.shields.io/badge/Plotly-5.18+-green?style=flat-square)
![Pandas](https://img.shields.io/badge/Pandas-2.0+-orange?style=flat-square)

---

## 📌 Project Objective

This project simulates an analytics platform for ecommerce merchants — similar to what you would build for a Shopify seller who wants to understand their business data. It transforms raw transaction-level data into actionable merchant insights across revenue, products, customers, and behaviour patterns.

The goal is to demonstrate end-to-end data product skills:

- **Data Engineering** — loading, cleaning, and transforming messy transactional data
- **Feature Engineering** — deriving meaningful business metrics from raw rows
- **Business Analytics** — computing KPIs, trends, and segmentation models (RFM)
- **Data Visualisation** — building interactive Plotly charts
- **Product Thinking** — packaging everything as a usable Streamlit dashboard

---

## 📊 Dataset

**Source:** [Online Retail II — UCI Machine Learning Repository](https://archive.ics.uci.edu/ml/datasets/Online+Retail+II)

| Field | Description |
|---|---|
| `Invoice` | Order number |
| `StockCode` | Product identifier |
| `Description` | Product name |
| `Quantity` | Units purchased |
| `InvoiceDate` | Date and time of order |
| `Price` | Unit price (GBP) |
| `Customer ID` | Unique customer identifier |
| `Country` | Customer location |

**Dataset notes:**
- Covers December 2009 – December 2011
- A UK-based online gift retailer
- Includes cancellations (negative quantities), which are filtered out during cleaning
- 1,067,371 raw invoice lines (805,549 after cleaning)

---

## ✨ Key Features

### 🧹 Data Cleaning Pipeline
- Removes cancellations (`Quantity <= 0`) and invalid prices
- Drops rows with missing `Customer ID`
- Parses and validates `InvoiceDate`
- Engineers `TotalPrice = Quantity × Price`

### 📦 Order-Level Aggregation
Collapses line-item rows into one row per order with `order_value`, `customer_id`, `country`, and timestamp.

### 📈 Revenue Analytics
- Monthly revenue and order count trends
- Dual-axis chart (bars for revenue, line for orders)

### 🛍️ Product Analytics
- Top 10 products by revenue (horizontal bar chart)
- Top 10 products by quantity sold (table)

### 🌍 Geographic Breakdown
- Revenue by country (top 10 bar chart)

### 👤 Customer Analytics
- Top customers by total lifetime spend
- Spend distribution buckets
- Median/mean metrics

### 🎯 RFM Segmentation
Computes **Recency, Frequency, Monetary** scores per customer and assigns segment labels:

| Segment | Description |
|---|---|
| **Champions** | High R + F + M — your best customers |
| **Loyal Customers** | Frequent buyers with solid spend |
| **At Risk** | Good history, haven't bought recently |
| **Need Attention** | Moderate scores across the board |
| **Lost** | Low scores — inactive customers |

---

## 🏗 ELT Pipeline: Airflow + Snowflake + dbt

The dashboard above cleans data in Pandas inside the app (ETL). `pipeline/` rebuilds the same logic as a warehouse **ELT pipeline**: raw data is loaded untouched, then transformed and tested with SQL inside the warehouse.

```
data/shopifydataset.zip  (1,067,371 raw invoice lines)
      │  load_raw            Airflow task: PUT + COPY INTO, row-count check
      ▼
RAW.SALES                    exactly as in the file, including cancellations
      │  dbt_run_staging  →  dbt_test_staging
      ▼
STAGING.STG_SALES            805,549 valid line items
      │  dbt_run_marts    →  dbt_test_marts
      ▼
MARTS.FCT_ORDERS             36,969 orders
MARTS.DIM_CUSTOMERS          5,878 customers
MARTS.CUSTOMER_RFM           RFM scores + marketing segment per customer
MARTS.MONTHLY_REVENUE        revenue trend
```

| Piece | Where | What it does |
|---|---|---|
| **Airflow DAG** | `pipeline/dags/shopify_elt.py` | Daily schedule, 5 tasks, 2 retries each. Staging is tested before the marts are built, so a bad load never reaches them. |
| **Loader** | `pipeline/load_raw.py` | Snowflake: `PUT` to the table stage, `COPY INTO` with `ON_ERROR = ABORT_STATEMENT`. DuckDB for local runs and CI. Fails if the warehouse row count differs from the file. |
| **dbt models** | `pipeline/dbt/models/` | Staging view with the cleaning rules, plus 4 mart tables. Cross-database macros, so the same SQL runs on Snowflake and DuckDB. |
| **dbt tests** | `schema.yml`, `pipeline/dbt/tests/` | 29 data tests: not-null, unique, relationships, accepted values, positive amounts, no cancellations, revenue reconciliation across all three grains, every customer scored. |
| **Reconciliation** | `tests/test_reconciliation.py` | pytest recomputes the dashboard's numbers in Pandas and checks the warehouse matches, down to every customer's lifetime value. |
| **CI** | `.github/workflows/elt.yml` | On every push: load + `dbt build` + pytest, and a full `airflow dags test` run of the DAG. |

### Fivetran, Hightouch and Looker
The pipeline extends to the rest of the modern data stack. Setup steps: [`pipeline/SETUP_MODERN_DATA_STACK.md`](pipeline/SETUP_MODERN_DATA_STACK.md).

| Tool | Where | What it does |
|---|---|---|
| **Fivetran** | `pipeline/fivetran/`, `stg_sales.sql` | New orders (Dec 2011) sync from a Google Sheet; dbt unions them with the batch history, split on `feed_start` so no order is counted twice. A freshness check in the DAG stops the run if Fivetran hasn't synced in 48 hours. |
| **Hightouch** | `marts/marketing_audiences.sql` | Reverse ETL: every customer labelled `vip`, `nurture`, `win_back` or `reactivate` from their RFM segment, ready to sync to marketing tools. |
| **Looker** | `pipeline/looker/` | LookML model with *Orders* and *Marketing Audiences* explores; CI checks every referenced column exists in the warehouse. |
| **Access control** | `pipeline/snowflake/access_control.sql` | Least-privilege Snowflake roles: dbt writes staging/marts, BI and Hightouch read marts only. |

CI runs the whole pipeline twice: batch only, and with a simulated Fivetran sync. Both must reconcile to the same 805,549 line items, 36,969 orders and 5,878 customers.

### Data-quality finding
A warn-level dbt test found **26,124 exact duplicate invoice lines** (24,712 distinct lines repeated) in the cleaned data. They are kept so the warehouse matches the original dashboard; the test makes the issue visible on every run instead of hiding it.

### Run it locally (DuckDB, no accounts needed)
```bash
pip install -r pipeline/requirements.txt
python pipeline/load_raw.py --target duckdb          # -> warehouse.duckdb
cd pipeline/dbt && dbt build --profiles-dir . && cd ../..
pytest tests/
```

### Run it on Snowflake
1. Create a free trial at [signup.snowflake.com](https://signup.snowflake.com).
2. Set credentials (never commit them):
   ```bash
   export SNOWFLAKE_ACCOUNT=<account identifier, e.g. abc12345.ca-central-1.aws>
   export SNOWFLAKE_USER=<user>  SNOWFLAKE_PASSWORD=<password>
   export SNOWFLAKE_WAREHOUSE=COMPUTE_WH  SNOWFLAKE_ROLE=ACCOUNTADMIN
   ```
3. Run:
   ```bash
   pip install -r pipeline/requirements-snowflake.txt
   python pipeline/load_raw.py --target snowflake
   cd pipeline/dbt && dbt build --profiles-dir . --target snowflake
   ```

### Run it with Airflow
```bash
pip install apache-airflow
export AIRFLOW__CORE__DAGS_FOLDER=$PWD/pipeline/dags ELT_TARGET=duckdb   # or snowflake
airflow standalone          # UI at http://localhost:8080, trigger "shopify_elt"
# or, without the UI:
airflow db migrate && airflow dags reserialize && airflow dags test shopify_elt
```

---

## ⚡ Real-time Streaming: Kafka + Go, Exactly-Once

[`streaming/`](streaming/) replays the orders as 369,690 live events through **Kafka** to a group of **Go** consumers. Offsets are stored in Postgres in the same transaction as the revenue totals, so when a consumer is **SIGKILLed mid-stream** the totals stay exact (0 duplicates, £0.00 error). The Kafka auto-commit baseline double-counted 47,584 events in the same test. See [streaming/README.md](streaming/README.md).

## 🤖 Analytics Agent: MCP + RAG + Guardrails + Evaluation

[`agent/`](agent/) adds a tool-calling AI agent on top of the warehouse. An **MCP server** gives the model four tools (search the knowledge base, list and describe tables, run SQL). Definitions come from a **Chroma** vector index (RAG), every query passes a **SQL guardrail** (read-only, role-based table access, no file or network functions), a **router** sends hard questions to a larger model, and an **evaluation pipeline** scores accuracy, groundedness, tool errors, guardrails, latency and tokens on open-source Qwen2.5 models. See [agent/README.md](agent/README.md).

## 🗂 Project Structure

```
shopify-analytics-engine/
├── app.py                         # Streamlit dashboard (main entry point)
├── data/shopifydataset.zip        # Online Retail II dataset
├── pipeline/
│   ├── load_raw.py                # Extract + load into Snowflake or DuckDB
│   ├── dags/shopify_elt.py        # Airflow DAG
│   └── dbt/                       # dbt project: models, tests, macros, profiles
├── tests/test_reconciliation.py   # warehouse vs. Pandas reconciliation
├── .github/workflows/elt.yml      # CI: dbt build, pytest, Airflow DAG run
├── requirements.txt               # dashboard dependencies
└── README.md
```

---

## 🛠 Tech Stack

| Tool | Purpose |
|---|---|
| **Python 3.10+** | Core language |
| **Pandas** | Data cleaning, transformation, aggregation |
| **Plotly** | Interactive charts |
| **Streamlit** | Dashboard framework |
| **NumPy** | Numerical operations |
| **Apache Airflow** | Orchestration: scheduling, task order, retries |
| **Snowflake** | Cloud data warehouse (production target) |
| **dbt** | SQL transformations, data tests, lineage |
| **DuckDB** | Local and CI warehouse |
| **Fivetran** | Managed ingestion (Google Sheets feed) |
| **Hightouch** | Reverse ETL of marketing audiences |
| **Looker / LookML** | Semantic model and dashboards |
| **GitHub Actions** | CI: dbt build, reconciliation tests, DAG run |

---

## 🚀 How to Run Locally

### 1. Clone the repository
```bash
git clone https://github.com/serjankaur05/shopify-analytics-engine.git
cd shopify-analytics-engine
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Download the dataset
Download **online_retail_II.xlsx** or **online_retail_II.csv** from the [UCI ML Repository](https://archive.ics.uci.edu/ml/datasets/Online+Retail+II) and place it in the `data/` folder.

If you downloaded the `.xlsx` version, convert it to CSV first:
```python
import pandas as pd
df = pd.read_excel("data/online_retail_II.xlsx", sheet_name="Year 2009-2010")
df2 = pd.read_excel("data/online_retail_II.xlsx", sheet_name="Year 2010-2011")
pd.concat([df, df2]).to_csv("data/online_retail_II.csv", index=False)
```

### 4. Launch the dashboard
```bash
python -m streamlit run app.py
```

The app will open at `http://localhost:8501`.

---

## 🧠 Design Decisions & Best Practices

- **`@st.cache_data`** decorators on all data functions to avoid reloading on every interaction
- **Modular functions** (`load_data`, `clean_data`, `build_orders_table`, `compute_rfm`, etc.) for testability and reuse
- **Side-panel filters** for country and date range that propagate through all charts
- **Graceful error handling** — informative message if the dataset path is incorrect
- **RFM quintile scoring** using `pd.qcut` with `duplicates="drop"` to handle uneven distributions

---

## 📬 Contact

Built as a data science portfolio project. Feel free to fork, extend, or use as a reference.