"""Stand-in for a Fivetran Google Sheets sync, for local runs and CI (DuckDB only).

Fivetran writes the sheet into <schema>.<table> in the warehouse, adding two
columns of its own: _row (the sheet row number) and _fivetran_synced (when the
row was synced). Column types are inferred by Fivetran, so the dbt model casts
every column explicitly; here everything is loaded as text, the hardest case.
This script writes
data/new_orders_feed.csv into DuckDB in that same shape, so the dbt models that
read the real Fivetran table in Snowflake can be built and tested here.

usage: python pipeline/fivetran/simulate_sync.py [--schema google_sheets --table new_orders]
"""
import argparse
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", default=os.path.join(ROOT, "data", "new_orders_feed.csv"))
    ap.add_argument("--duckdb-path", default=os.environ.get("DUCKDB_PATH", os.path.join(ROOT, "warehouse.duckdb")))
    ap.add_argument("--schema", default="google_sheets")
    ap.add_argument("--table", default="new_orders")
    a = ap.parse_args()

    import duckdb
    con = duckdb.connect(a.duckdb_path)
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {a.schema}")
    con.execute(f"""
        CREATE OR REPLACE TABLE {a.schema}.{a.table} AS
        SELECT row_number() OVER () + 1 AS _row,       -- sheet row 1 is the header
               *,
               current_timestamp AS _fivetran_synced
        FROM read_csv('{a.feed}', header = true, all_varchar = true)
    """)
    n = con.execute(f"SELECT count(*) FROM {a.schema}.{a.table}").fetchone()[0]
    con.close()
    print(f"simulated Fivetran sync: {n:,} rows in {a.schema}.{a.table}")


if __name__ == "__main__":
    main()
