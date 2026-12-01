"""Airflow DAG: daily ELT run for the Shopify analytics warehouse.

    load_raw  ->  dbt_run_staging  ->  dbt_test_staging  ->  dbt_run_marts  ->  dbt_test_marts

* load_raw copies the source file into RAW.SALES untouched and checks the row count.
* Staging is built and tested before the marts, so a bad load never reaches the
  mart tables. "cautious" selection keeps tests that also need the marts
  (like revenue reconciliation) for the final step.
* Every task retries twice, 5 minutes apart. A failed test stops the run.

Set the warehouse with the environment variable ELT_TARGET:
  duckdb (default, local file)  or  snowflake (needs SNOWFLAKE_* env vars).
"""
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
DBT = f"cd {DBT_DIR} && {DBT_BIN} {{cmd}} --profiles-dir . --target {DBT_TARGET}"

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
    tags=["elt", "dbt", TARGET],
) as dag:

    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"{PYTHON_BIN} {REPO}/pipeline/load_raw.py --target {TARGET}",
    )

    dbt_run_staging = BashOperator(
        task_id="dbt_run_staging",
        bash_command=DBT.format(cmd="run --select staging"),
    )

    dbt_test_staging = BashOperator(
        task_id="dbt_test_staging",
        bash_command=DBT.format(cmd="test --select source:raw staging --indirect-selection cautious"),
    )

    dbt_run_marts = BashOperator(
        task_id="dbt_run_marts",
        bash_command=DBT.format(cmd="run --select marts"),
    )

    dbt_test_marts = BashOperator(
        task_id="dbt_test_marts",
        bash_command=DBT.format(cmd="test --select marts"),
    )

    load_raw >> dbt_run_staging >> dbt_test_staging >> dbt_run_marts >> dbt_test_marts
