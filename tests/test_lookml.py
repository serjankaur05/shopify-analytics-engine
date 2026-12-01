"""Check the LookML project against the warehouse it describes.

Parses every .lkml file (syntax check), then for each view confirms that its
table exists in the dbt-built warehouse and that every ${TABLE}.column the view
references is a real column. Catches a renamed or dropped dbt column before it
breaks a dashboard.
"""
import glob
import os
import re

import pytest

lkml = pytest.importorskip("lkml")
duckdb = pytest.importorskip("duckdb")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOKML = os.path.join(ROOT, "pipeline", "looker")
WAREHOUSE = os.environ.get("DUCKDB_PATH", os.path.join(ROOT, "warehouse.duckdb"))


def load(path):
    with open(path) as fh:
        return lkml.load(fh)


VIEW_FILES = sorted(glob.glob(os.path.join(LOOKML, "views", "*.view.lkml")))


def test_model_parses_and_explores_use_known_views():
    model = load(os.path.join(LOOKML, "shopify_analytics.model.lkml"))
    views = {load(p)["views"][0]["name"] for p in VIEW_FILES}
    for explore in model["explores"]:
        assert explore.get("from", explore["name"]) in views, explore["name"]
        for join in explore.get("joins", []):
            assert join.get("from", join["name"]) in views, join["name"]


@pytest.mark.skipif(not os.path.exists(WAREHOUSE), reason="build the warehouse first")
@pytest.mark.parametrize("path", VIEW_FILES, ids=os.path.basename)
def test_view_columns_exist_in_warehouse(path):
    view = load(path)["views"][0]
    schema, table = view["sql_table_name"].strip().lower().split(".")
    con = duckdb.connect(WAREHOUSE, read_only=True)
    cols = {r[0].lower() for r in con.execute(
        "select column_name from information_schema.columns where table_schema = ? and table_name = ?",
        [schema, table]).fetchall()}
    con.close()
    assert cols, f"{schema}.{table} not found in the warehouse"
    with open(path) as fh:
        referenced = set(re.findall(r"\$\{TABLE\}\.(\w+)", fh.read()))
    missing = {c for c in referenced if c.lower() not in cols}
    assert not missing, f"{view['name']} references columns missing from {schema}.{table}: {missing}"
