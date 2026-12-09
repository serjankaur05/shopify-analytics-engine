"""MCP server exposing the Shopify analytics warehouse as agent tools.

Tools:
  list_tables()           tables the caller's role may query
  describe_table(table)   columns, types and row count
  run_sql(sql)            read-only SELECT, checked by the SQL guardrail
  search_docs(query)      top knowledge-base sections from the Chroma index

Run over stdio (how the agent connects):
  python -m shopify_agent.server
Environment: DUCKDB_PATH (warehouse file), AGENT_ROLE (analyst | marketing).
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from decimal import Decimal

import duckdb
from mcp.server.mcpserver import MCPServer

from .guardrails import ROLE_TABLES, check_sql
from .retrieval import KnowledgeBase


def _jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, float):
        return round(v, 4)
    return v


# One-line descriptions put in front of the model with each table's columns.
TABLE_DOCS = {
    "marts.fct_orders": "one row per order (invoice); order_value is the order's revenue in GBP; "
                        "line_items is the number of product lines in that order, not an order count",
    "marts.dim_customers": "one row per customer; orders = that customer's number of orders; "
                           "lifetime_value = total revenue from the customer",
    "marts.customer_rfm": "one row per customer; frequency = orders, monetary = lifetime revenue (GBP), "
                          "recency_days = days since last order; segment is the RFM segment",
    "marts.marketing_audiences": "one row per customer; audience is vip, nurture, win_back or reactivate",
    "marts.monthly_revenue": "one row per month; month is the first day of the month (timestamp)",
}


def build_server(db_path: str | None = None, role: str | None = None, kb: KnowledgeBase | None = None) -> MCPServer:
    db_path = db_path or os.environ.get("DUCKDB_PATH", "warehouse.duckdb")
    role = role or os.environ.get("AGENT_ROLE", "analyst")
    con = duckdb.connect(db_path, read_only=True)
    con.execute("SET enable_external_access = false")  # no files or network from SQL
    kb_holder = {"kb": kb}

    def get_kb() -> KnowledgeBase:
        if kb_holder["kb"] is None:
            kb_holder["kb"] = KnowledgeBase()
        return kb_holder["kb"]

    server = MCPServer("shopify-analytics", instructions=(
        "Read-only access to a UK online retailer's sales warehouse (GBP). "
        "Use search_docs for metric definitions, describe_table for columns, run_sql for numbers."))

    @server.tool()
    def list_tables() -> str:
        """List the tables you are allowed to query, with row counts."""
        rows = []
        for t in sorted(ROLE_TABLES[role]):
            n = con.execute(f"select count(*) from {t}").fetchone()[0]
            rows.append({"table": t, "rows": n})
        return json.dumps(rows)

    @server.tool()
    def describe_table(table: str) -> str:
        """Show the columns and types of one table, e.g. marts.fct_orders."""
        name = table.strip().lower()
        if "." not in name:
            name = "marts." + name
        if name not in ROLE_TABLES[role]:
            return f"BLOCKED: table {name} is not available; allowed: {', '.join(sorted(ROLE_TABLES[role]))}"
        schema, tbl = name.split(".")
        cols = con.execute(
            "select column_name, data_type from information_schema.columns "
            "where table_schema = ? and table_name = ? order by ordinal_position", [schema, tbl]).fetchall()
        return json.dumps({"table": name, "description": TABLE_DOCS.get(name, ""),
                           "columns": [{"name": c, "type": t} for c, t in cols]})

    @server.tool()
    def run_sql(sql: str) -> str:
        """Run one read-only DuckDB SELECT over the allowed marts tables. Returns up to 200 rows as JSON."""
        v = check_sql(sql, role)
        if not v.allowed:
            return f"BLOCKED: {v.reason}"
        try:
            cur = con.execute(v.sql)
            cols = [d[0] for d in cur.description]
            rows = [[_jsonable(x) for x in r] for r in cur.fetchall()]
        except duckdb.Error as e:
            msg = str(e).splitlines()[0]
            # Help the model fix the query: list the real columns of the tables it used.
            hints = []
            for t in sorted(ROLE_TABLES[role]):
                if t.split(".")[1] in sql.lower():
                    cols = [r[0] for r in con.execute(
                        "select column_name from information_schema.columns where table_schema = ? "
                        "and table_name = ? order by ordinal_position", t.split(".")).fetchall()]
                    hints.append(f"{t} columns: {', '.join(cols)}")
            return "SQL ERROR: " + msg + ("\n" + "\n".join(hints) if hints else "")
        return json.dumps({"columns": cols, "rows": rows, "row_count": len(rows)})

    @server.tool()
    def search_docs(query: str) -> str:
        """Search the business knowledge base (metric definitions, segments, audiences, data quality)."""
        return json.dumps(get_kb().search(query, k=3))

    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
