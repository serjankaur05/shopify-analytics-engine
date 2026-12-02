"""Extract + Load step of the ELT pipeline.

Loads the raw Online Retail II CSV into the warehouse *as is* (no cleaning),
into RAW.SALES. All cleaning and modeling happens afterwards in dbt, inside the
warehouse. That is the difference between ELT and the original ETL app, which
cleaned the data in Pandas before anything was stored.

Targets:
  snowflake  PUT the CSV into the table's internal stage, then COPY INTO.
             Credentials come from environment variables (see README).
  duckdb     Local file warehouse (warehouse.duckdb) for development and CI.

After loading, the script checks that the warehouse row count equals the
number of data rows in the file, and fails loudly if any row was dropped.

usage:
  python pipeline/load_raw.py --target duckdb
  python pipeline/load_raw.py --target snowflake
"""
import argparse
import csv
import os
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SOURCE = os.path.join(ROOT, "data", "shopifydataset.zip")
DEFAULT_DUCKDB = os.path.join(ROOT, "warehouse.duckdb")
CSV_NAME = "online_retail_II.csv"

# Raw table: same columns as the file, renamed to snake_case, typed but not cleaned.
COLUMNS = [
    ("invoice", "VARCHAR"),
    ("stock_code", "VARCHAR"),
    ("description", "VARCHAR"),
    ("quantity", "INTEGER"),
    ("invoice_date", "TIMESTAMP"),
    ("price", "DOUBLE"),
    ("customer_id", "DOUBLE"),
    ("country", "VARCHAR"),
]


def extract_csv(source: str, workdir: str) -> str:
    """Return a path to the raw CSV, unzipping it first if needed."""
    if source.lower().endswith(".zip"):
        with zipfile.ZipFile(source) as z:
            z.extract(CSV_NAME, workdir)
        return os.path.join(workdir, CSV_NAME)
    return source


def count_data_rows(csv_path: str) -> int:
    """Rows in the file, excluding the header (csv-aware, so quoted newlines count once)."""
    with open(csv_path, newline="", encoding="utf-8") as fh:
        return sum(1 for _ in csv.reader(fh)) - 1


def load_duckdb(csv_path: str, db_path: str) -> int:
    import duckdb

    con = duckdb.connect(db_path)
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    cols = ", ".join(f"'{name}': '{typ}'" for name, typ in COLUMNS)
    con.execute(f"""
        CREATE OR REPLACE TABLE raw.sales AS
        SELECT *, current_timestamp AS _loaded_at
        FROM read_csv('{csv_path}', header = true, columns = {{{cols}}},
                      timestampformat = '%Y-%m-%d %H:%M:%S')
    """)
    n = con.execute("SELECT count(*) FROM raw.sales").fetchone()[0]
    con.close()
    return n


def load_snowflake(csv_path: str) -> int:
    import snowflake.connector

    database = os.environ.get("SNOWFLAKE_DATABASE", "SHOPIFY_ANALYTICS")
    auth = {}
    if os.environ.get("SNOWFLAKE_PRIVATE_KEY"):
        # Key-pair auth (Snowflake is retiring passwords): PEM text in the env var.
        from cryptography.hazmat.primitives import serialization
        key = serialization.load_pem_private_key(
            os.environ["SNOWFLAKE_PRIVATE_KEY"].encode(), password=None)
        auth["private_key"] = key.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption())
    else:
        auth["password"] = os.environ["SNOWFLAKE_PASSWORD"]
    con = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        role=os.environ.get("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        **auth,
    )
    cur = con.cursor()
    try:
        # Create the database only if it is missing: a least-privilege role (TRANSFORMER) owns
        # the database but cannot run CREATE DATABASE, even with IF NOT EXISTS.
        if not cur.execute(f"SHOW DATABASES LIKE '{database}'").fetchall():
            cur.execute(f"CREATE DATABASE {database}")
        cur.execute(f"USE DATABASE {database}")
        cur.execute("CREATE SCHEMA IF NOT EXISTS RAW")
        cur.execute("USE SCHEMA RAW")
        col_sql = ",\n  ".join(
            f"{name} {'TIMESTAMP_NTZ' if typ == 'TIMESTAMP' else 'FLOAT' if typ == 'DOUBLE' else typ}"
            for name, typ in COLUMNS)
        cur.execute(f"""CREATE OR REPLACE TABLE SALES (
  {col_sql},
  _loaded_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
)""")
        cur.execute("""CREATE OR REPLACE FILE FORMAT RAW_CSV
  TYPE = CSV
  SKIP_HEADER = 1
  FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  EMPTY_FIELD_AS_NULL = TRUE
  NULL_IF = ('')
  TIMESTAMP_FORMAT = 'YYYY-MM-DD HH24:MI:SS'""")
        # PUT uploads the file to the table's internal stage (gzip-compressed on the way).
        cur.execute(f"PUT 'file://{csv_path}' @%SALES AUTO_COMPRESS = TRUE OVERWRITE = TRUE")
        names = ", ".join(name for name, _ in COLUMNS)
        positions = ", ".join(f"${i}" for i in range(1, len(COLUMNS) + 1))
        cur.execute(f"""COPY INTO SALES ({names})
  FROM (SELECT {positions} FROM @%SALES)
  FILE_FORMAT = (FORMAT_NAME = RAW_CSV)
  ON_ERROR = 'ABORT_STATEMENT'
  PURGE = TRUE""")
        n = cur.execute("SELECT COUNT(*) FROM SALES").fetchone()[0]
    finally:
        cur.close()
        con.close()
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--target", choices=["duckdb", "snowflake"], default="duckdb")
    ap.add_argument("--source", default=DEFAULT_SOURCE, help="raw .csv or .zip")
    ap.add_argument("--duckdb-path", default=os.environ.get("DUCKDB_PATH", DEFAULT_DUCKDB))
    a = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        csv_path = extract_csv(a.source, tmp)
        expected = count_data_rows(csv_path)
        if a.target == "duckdb":
            loaded = load_duckdb(csv_path, a.duckdb_path)
        else:
            loaded = load_snowflake(csv_path)

    print(f"loaded {loaded:,} rows into RAW.SALES ({a.target}); file has {expected:,} data rows")
    if loaded != expected:
        sys.exit(f"row count mismatch: file {expected:,} vs warehouse {loaded:,}")


if __name__ == "__main__":
    main()
