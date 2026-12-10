"""Export marts.fct_orders from the DuckDB warehouse to orders.jsonl for the producer."""
import json
import os
import sys

import duckdb

db = os.environ.get("DUCKDB_PATH", "../warehouse.duckdb")
out = sys.argv[1] if len(sys.argv) > 1 else "orders.jsonl"
con = duckdb.connect(db, read_only=True)
rows = con.execute(
    "select order_id, customer_id, country, strftime(ordered_at, '%Y-%m-%dT%H:%M:%S'), order_value "
    "from marts.fct_orders order by ordered_at, order_id").fetchall()
with open(out, "w") as fh:
    for oid, cid, country, ts, value in rows:
        fh.write(json.dumps({"order_id": oid, "customer_id": cid, "country": country,
                             "ordered_at": ts, "order_value": float(value)}) + "\n")
print(f"wrote {len(rows)} orders to {out}")
