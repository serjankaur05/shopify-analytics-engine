"""Build the "new orders" feed that Fivetran ingests.

Takes every raw row from the feed start date onward (by default the last
month in the dataset, Dec 2011: 25,526 rows) and writes it as a CSV to upload
to Google Sheets. Fivetran's Google Sheets connector then syncs it into
Snowflake, and dbt combines it with the historical batch load.

The rows are written raw (cancellations and missing customers included), so
dbt's cleaning rules apply to both sources the same way.

usage:
  python pipeline/fivetran/make_new_orders_feed.py              # -> data/new_orders_feed.csv
  python pipeline/fivetran/make_new_orders_feed.py --start 2011-11-01
"""
import argparse
import csv
import io
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "data", "shopifydataset.zip")
OUT = os.path.join(ROOT, "data", "new_orders_feed.csv")
HEADER = ["invoice", "stock_code", "description", "quantity",
          "invoice_date", "price", "customer_id", "country"]


def feed_rows(start: str):
    """Yield raw rows dated on or after `start` (YYYY-MM-DD), customer ID as a plain integer."""
    with zipfile.ZipFile(SOURCE) as z:
        reader = csv.reader(io.TextIOWrapper(z.open("online_retail_II.csv"), encoding="utf-8"))
        next(reader)
        for row in reader:
            if row[4][:10] >= start:
                row[6] = row[6].split(".")[0]          # "13085.0" -> "13085"
                yield row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2011-12-01", help="first date in the feed (YYYY-MM-DD)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    n = 0
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        for row in feed_rows(a.start):
            w.writerow(row)
            n += 1
    print(f"wrote {n:,} rows from {a.start} onward to {a.out}")


if __name__ == "__main__":
    main()
