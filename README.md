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
- Approximately 500,000+ line items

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

## 🗂 Project Structure

```
shopify-analytics-engine/
├── data/
│   └── online_retail_II.csv      # Dataset 
├── app.py                         # Streamlit dashboard (main entry point)
├── requirements.txt               # Python dependencies
└── README.md                      # This file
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

---

## 🚀 How to Run Locally

### 1. Clone the repository
```bash
git clone https://github.com/yourusername/shopify-analytics-engine.git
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