"""Read-only SQL runner for analyst-authored queries (requires sqlglot)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

from finpulse.config import Paths, load_local_env


ALLOWED_TABLES = {"customers", "invoices", "general_ledger", "budgets"}
MAX_ROWS = 500
BLOCKED_EXPRESSIONS = tuple(
    expression for expression in (
        getattr(exp, "Insert", None), getattr(exp, "Update", None),
        getattr(exp, "Delete", None), getattr(exp, "Drop", None),
        getattr(exp, "Create", None), getattr(exp, "Alter", None),
        getattr(exp, "Command", None), getattr(exp, "Copy", None),
    ) if expression is not None
)


def validate_query(query: str) -> str:
    statements = sqlglot.parse(query, read="duckdb")
    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Submit exactly one SQL statement")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise ValueError("Only SELECT queries are allowed")
    if any(tree.find(node) is not None for node in BLOCKED_EXPRESSIONS):
        raise ValueError("Query contains a blocked operation")
    referenced = {table.name.lower() for table in tree.find_all(exp.Table)}
    if not referenced or not referenced.issubset(ALLOWED_TABLES):
        raise ValueError(f"Only these warehouse tables may be queried: {', '.join(sorted(ALLOWED_TABLES))}")
    current_limit = tree.args.get("limit")
    if current_limit is None:
        tree = tree.limit(MAX_ROWS, copy=True)
    else:
        limit_value = current_limit.expression
        if limit_value is not None and limit_value.is_number and int(limit_value.this) > MAX_ROWS:
            tree = tree.limit(MAX_ROWS, copy=True)
    return tree.sql(dialect="duckdb")


def execute_query(database: Path, query: str, log_path: Path) -> pd.DataFrame:
    started = datetime.now(timezone.utc).isoformat()
    safe_sql = ""
    status, error = "PASS", ""
    try:
        safe_sql = validate_query(query)
        with duckdb.connect(str(database), read_only=True) as con:
            return con.execute(safe_sql).df()
    except Exception as exc:
        status, error = "FAIL", str(exc)
        raise
    finally:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        record = pd.DataFrame([{"timestamp_utc": started, "query": safe_sql or query, "status": status, "error": error}])
        record.to_csv(log_path, mode="a", header=not log_path.exists(), index=False)


def main() -> int:
    load_local_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="A single read-only SELECT statement")
    parser.add_argument("--database", type=Path, default=Paths().database)
    parser.add_argument("--log", type=Path, default=Path("output/query_log.csv"))
    args = parser.parse_args()
    try:
        result = execute_query(args.database, args.query, args.log)
    except Exception as exc:
        parser.error(str(exc))
    print(result.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
