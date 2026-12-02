"""Reconcile the dbt warehouse against the original Pandas logic in app.py.

Runs after `python pipeline/load_raw.py --target duckdb` and `dbt build`.
Recomputes the dashboard's numbers straight from the raw file with Pandas (the
same rules as clean_data() and build_orders_table() in app.py) and checks that
the warehouse marts agree: same line items, orders, customers, and revenue down
to each customer's lifetime spend.
"""
import os
import zipfile

import pandas as pd
import pytest

duckdb = pytest.importorskip("duckdb")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAREHOUSE = os.environ.get("DUCKDB_PATH", os.path.join(ROOT, "warehouse.duckdb"))

pytestmark = pytest.mark.skipif(not os.path.exists(WAREHOUSE),
                                reason="build the warehouse first (load_raw.py + dbt build)")


@pytest.fixture(scope="module")
def pandas_reference():
    with zipfile.ZipFile(os.path.join(ROOT, "data", "shopifydataset.zip")) as z:
        raw = pd.read_csv(z.open("online_retail_II.csv"))
    df = raw.dropna(subset=["Customer ID"])
    df = df[(df["Quantity"] > 0) & (df["Price"] > 0)].copy()
    df["TotalPrice"] = df["Quantity"] * df["Price"]
    df["customer_id"] = df["Customer ID"].astype(int).astype(str)
    orders = df.groupby("Invoice").agg(customer_id=("customer_id", "first"),
                                       order_value=("TotalPrice", "sum")).reset_index()
    customers = orders.groupby("customer_id")["order_value"].sum()
    return {"raw": raw, "lines": df, "orders": orders, "customers": customers}


@pytest.fixture(scope="module")
def wh():
    con = duckdb.connect(WAREHOUSE, read_only=True)
    yield con
    con.close()


def q(con, sql):
    return con.execute(sql).fetchone()[0]


def test_raw_load_is_complete(wh, pandas_reference):
    assert q(wh, "select count(*) from raw.sales") == len(pandas_reference["raw"])


def test_line_items_match(wh, pandas_reference):
    assert q(wh, "select count(*) from staging.stg_sales") == len(pandas_reference["lines"]) == 805_549


def test_orders_match(wh, pandas_reference):
    assert q(wh, "select count(*) from marts.fct_orders") == len(pandas_reference["orders"]) == 36_969


def test_customers_match(wh, pandas_reference):
    assert q(wh, "select count(*) from marts.dim_customers") == len(pandas_reference["customers"]) == 5_878
    assert q(wh, "select count(*) from marts.customer_rfm") == 5_878


def test_total_revenue_matches(wh, pandas_reference):
    warehouse_total = q(wh, "select sum(order_value) from marts.fct_orders")
    assert warehouse_total == pytest.approx(pandas_reference["lines"]["TotalPrice"].sum(), abs=0.01)


def test_every_customer_lifetime_value_matches(wh, pandas_reference):
    dbt_ltv = wh.execute("select customer_id, lifetime_value from marts.dim_customers").df()
    merged = dbt_ltv.merge(pandas_reference["customers"].rename("pandas_ltv"),
                           left_on="customer_id", right_index=True, how="outer", indicator=True)
    assert (merged["_merge"] == "both").all(), "customers present on only one side"
    assert (merged["lifetime_value"] - merged["pandas_ltv"]).abs().max() < 0.01


@pytest.mark.skipif(os.environ.get("USE_FIVETRAN_FEED", "false").lower() != "true",
                    reason="only when the Fivetran feed is enabled")
def test_fivetran_feed_is_used_and_splits_cleanly(wh, pandas_reference):
    """With the feed on, December 2011 lines come from Fivetran and the rest from the
    batch load, and together they still match the Pandas numbers (checked above)."""
    lines = pandas_reference["lines"]
    dec = (pd.to_datetime(lines["InvoiceDate"]) >= "2011-12-01").sum()
    split = dict(wh.execute("select source_system, count(*) from staging.stg_sales group by 1").fetchall())
    assert split.get("fivetran") == dec == 17_305
    assert split.get("batch_load") == len(lines) - dec
