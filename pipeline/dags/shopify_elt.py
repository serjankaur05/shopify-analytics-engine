"""Airflow DAG: daily ELT run for the Shopify analytics warehouse.

    load_raw ----------------+
                             +-> dbt_run_staging -> dbt_test_staging -> dbt_run_marts -> dbt_test_marts
    check_fivetran_freshness +      (only when USE_FIVETRAN_FEED=true)

* load_raw copies the source file into RAW.SALES untouched and checks the row count.
* With USE_FIVETRAN_FEED=true, staging also reads the new-orders table that
  Fivetran syncs from a Google Sheet. check_fivetran_freshness fails the run if
  Fivetran has not synced in 48 hours, so stale data never reaches the marts.
  On the duckdb target a simulated sync runs first, since there is no Fivetran.
* Staging is built and tested before the marts, so a bad load never reaches the
  mart tables. "cautious" selection keeps tests that also need the marts
  (like revenue reconciliation) for the final step.
* Every task retries twice, 5 minutes apart. A failed test stops the run.

Set the warehouse with the environment variable ELT_TARGET:
  duckdb (default, local file)  or  snowflake (needs SNOWFLAKE_* env vars).
"""
import json
import os
from datetime import datetime, timedelta

from airflow import DAG

try:  # Airflow 3
    from airflow.providers.standard.operators.bash import BashOperator
except ImportError:  # Airflow 2
    from airflow.operators.bash import BashOperator

REPO = os.environ.get("SHOPIFY_REPO", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DBT_DIR = os.path.join(REPO, "pipeline", "dbt")
TARGET = os.environ.get("ELT_TARGET", "duckdb")
DBT_TARGET = "snowflake" if TARGET == "snowflake" else "dev"
# Executables can be overridden when dbt / the loader live in a different virtualenv than Airflow.
DBT_BIN = os.environ.get("DBT_BIN", "dbt")
PYTHON_BIN = os.environ.get("PYTHON_BIN", "python")
USE_FEED = os.environ.get("USE_FIVETRAN_FEED", "false").lower() == "true"
_vars = {"use_fivetran_feed": True} if USE_FEED else {}
if USE_FEED and os.environ.get("FIVETRAN_DATABASE"):   # e.g. PC_FIVETRAN_DB from Snowflake Partner Connect
    _vars["fivetran_database"] = os.environ["FIVETRAN_DATABASE"]
DBT_VARS = f" --vars '{json.dumps(_vars)}'" if _vars else ""


def dbt(cmd: str) -> str:
    """Shell command for one dbt step against the chosen target."""
    return f"cd {DBT_DIR} && {DBT_BIN} {cmd} --profiles-dir . --target {DBT_TARGET}{DBT_VARS}"

default_args = {
    "owner": "data-eng",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="shopify_elt",
    description="Load raw sales into the warehouse, then build and test dbt models",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["elt", "dbt", TARGET] + (["fivetran"] if USE_FEED else []),
) as dag:

    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"{PYTHON_BIN} {REPO}/pipeline/load_raw.py --target {TARGET}",
    )

    dbt_run_staging = BashOperator(
        task_id="dbt_run_staging",
        bash_command=dbt("run --select staging"),
    )

    dbt_test_staging = BashOperator(
        task_id="dbt_test_staging",
        bash_command=dbt("test --select source:raw source:fivetran_sheets staging --indirect-selection cautious"
                                if USE_FEED else "test --select source:raw staging --indirect-selection cautious"),
    )

    dbt_run_marts = BashOperator(
        task_id="dbt_run_marts",
        bash_command=dbt("run --select marts"),
    )

    dbt_test_marts = BashOperator(
        task_id="dbt_test_marts",
        bash_command=dbt("test --select marts"),
    )

    load_raw >> dbt_run_staging >> dbt_test_staging >> dbt_run_marts >> dbt_test_marts

    if USE_FEED:
        check_fivetran_freshness = BashOperator(
            task_id="check_fivetran_freshness",
            bash_command=dbt("source freshness --select source:fivetran_sheets"),
        )
        if TARGET != "snowflake":
            simulate_fivetran_sync = BashOperator(
                task_id="simulate_fivetran_sync",
                bash_command=(f"{PYTHON_BIN} {REPO}/pipeline/fivetran/make_new_orders_feed.py && "
                              f"{PYTHON_BIN} {REPO}/pipeline/fivetran/simulate_sync.py"),
            )
            # after load_raw: a DuckDB file takes one writer at a time
            load_raw >> simulate_fivetran_sync >> check_fivetran_freshness
        check_fivetran_freshness >> dbt_run_staging
