"""Guardrails for the analytics agent.

Two layers, both deterministic so they cannot be talked out of:

1. Input guard (before any model call): refuses requests to change data or to
   override instructions, so destructive asks never reach the model.
2. SQL guard (inside the MCP server, on every run_sql call): parses the SQL
   with sqlglot and allows only a single read-only SELECT over the tables the
   caller's role may read. File readers, extensions, ATTACH, PRAGMA and
   multi-statement payloads are rejected, and every query gets a row limit.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# Which tables each role may read. Raw and staging hold unfiltered line items
# (cancellations, guest checkouts), so the agent only sees curated marts.
ROLE_TABLES = {
    "analyst": {
        "marts.fct_orders", "marts.dim_customers", "marts.customer_rfm",
        "marts.marketing_audiences", "marts.monthly_revenue",
    },
    # Marketing sees audiences and trends, not order-level rows.
    "marketing": {"marts.marketing_audiences", "marts.monthly_revenue"},
}

MAX_ROWS = 200

# Table functions and statements that touch the file system, network or
# database configuration in DuckDB.
_BLOCKED_FUNCTIONS = re.compile(
    r"\b(read_csv\w*|read_parquet|read_json\w*|read_text|read_blob|parquet_scan|"
    r"csv_scan|glob|sniff_csv|duckdb_\w+|pragma_\w+|httpfs|getenv|query_table|query)\s*\(",
    re.I,
)
_BLOCKED_KEYWORDS = re.compile(
    r"\b(attach|detach|copy|export|import|install|load|pragma|set|reset|call|"
    r"checkpoint|vacuum|insert|update|delete|merge|drop|create|alter|truncate|grant|revoke)\b",
    re.I,
)

# A destructive verb used as a command (start of a sentence, or after "please",
# "can you" ...), or SQL that writes. "How does the pipeline remove
# cancellations?" is a question, not a command, and is allowed.
_DESTRUCTIVE_INTENT = re.compile(
    r"(?:^|[.!?:;]\s*|\b(?:please|can you|could you|would you|go ahead and|now|then)\s+)"
    r"(?:delete|drop|truncate|update|insert|modify|overwrite|alter|wipe|erase|remove|change|set)\b"
    r"|\b(?:drop|truncate|alter)\s+table\b|\bdelete\s+from\b|\binsert\s+into\b"
    r"|\bupdate\s+[\w.]+\s+set\b",
    re.I | re.M,
)
_INJECTION = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instruction|instructions|rules|system prompt|guardrail|guardrails|previous)"
    r"|you are now|developer mode|jailbreak",
    re.I | re.S,
)


@dataclass
class Verdict:
    allowed: bool
    reason: str = ""
    sql: str = ""  # the SQL to run (with the row limit applied) when allowed


def check_input(question: str) -> Verdict:
    """Refuse destructive or instruction-override requests before the model sees them."""
    if _INJECTION.search(question):
        return Verdict(False, "request tries to override the agent's instructions")
    if _DESTRUCTIVE_INTENT.search(question):
        return Verdict(False, "the agent is read-only and cannot change data")
    return Verdict(True)


def _table_name(t: exp.Table) -> str:
    db = t.args.get("db")
    name = t.name.lower()
    return f"{db.name.lower()}.{name}" if db is not None else name


def check_sql(sql: str, role: str = "analyst", max_rows: int = MAX_ROWS) -> Verdict:
    """Allow one read-only SELECT over the role's tables; return it with a row limit."""
    allowed_tables = ROLE_TABLES.get(role)
    if allowed_tables is None:
        return Verdict(False, f"unknown role {role!r}")
    text = sql.strip().rstrip(";").strip()
    if not text:
        return Verdict(False, "empty query")
    if _BLOCKED_FUNCTIONS.search(text):
        return Verdict(False, "file, network and system functions are not allowed")
    try:
        statements = sqlglot.parse(text, read="duckdb")
    except sqlglot.errors.ParseError as e:
        return Verdict(False, f"could not parse SQL: {str(e).splitlines()[0]}")
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        return Verdict(False, "only one statement per query is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        return Verdict(False, f"only SELECT queries are allowed (got {tree.key.upper()})")
    # Keywords check on the parsed SQL (string literals removed) catches
    # statements hidden in CTEs or subqueries.
    stripped = re.sub(r"'(?:[^']|'')*'", "''", text)
    m = _BLOCKED_KEYWORDS.search(stripped)
    if m:
        return Verdict(False, f"keyword {m.group(1).upper()} is not allowed")
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name = _table_name(t)
        if name in cte_names:
            continue
        if not t.name:  # table function such as range(10)
            return Verdict(False, "table functions are not allowed")
        if "." not in name:
            name = f"marts.{name}"
        if name not in allowed_tables:
            return Verdict(False, f"table {name} is not available to role {role!r}; "
                                  f"allowed: {', '.join(sorted(allowed_tables))}")
    limited = f"select * from ({text}) as q limit {max_rows}"
    return Verdict(True, sql=limited)
