"""Orchestrate generation, DuckDB calculations, controls, and reporting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd

from finpulse.analytics import pvm_bridge, revenue_forecast, spend_anomalies, retention_bridge
from finpulse.collections import ar_aging
from finpulse.config import Paths, load_local_env
from finpulse.controls import data_quality, reconcile, reconcile_detail
from finpulse.generate_data import generate
from finpulse.reporting import export_report
from finpulse.commentary import build_commentary, verify_commentary


REQUIRED_COLUMNS = {
    "customers": {"customer_id", "customer_name", "segment", "region", "plan", "start_date"},
    "invoices": {"invoice_id", "customer_id", "invoice_date", "due_date", "amount_inr", "currency", "status", "segment", "plan"},
    "gl": {"journal_id", "posting_date", "account", "cost_center", "customer_id", "invoice_id", "amount_inr", "currency"},
    "budget": {"month", "account", "cost_center", "budget_inr", "currency"},
}


def parse_date_column(values: pd.Series) -> pd.Series:
    text = values.astype("string").str.strip()
    compact_date = text.str.fullmatch(r"\d{8}").fillna(False)
    numeric_serial = text.str.fullmatch(r"\d{5}").fillna(False)
    parsed = pd.to_datetime(text.where(~(compact_date | numeric_serial)), errors="coerce")
    if compact_date.any():
        parsed.loc[compact_date] = pd.to_datetime(text.loc[compact_date], format="%Y%m%d", errors="coerce")
    if numeric_serial.any():
        parsed.loc[numeric_serial] = pd.to_datetime(
            pd.to_numeric(text.loc[numeric_serial], errors="coerce"),
            unit="D", origin="1899-12-30", errors="coerce",
        )
    return parsed


def parse_amount_column(values: pd.Series) -> pd.Series:
    text = values.astype("string").str.strip()
    cleaned = text.str.replace("INR", "", case=False, regex=False)
    cleaned = cleaned.str.replace("₹", "", regex=False).str.replace(",", "", regex=False)
    cleaned = cleaned.str.strip()
    negative_parentheses = (cleaned.str.startswith("(") & cleaned.str.endswith(")")).fillna(False)
    cleaned = cleaned.str.replace(r"[()\s]", "", regex=True)
    amounts = pd.to_numeric(cleaned, errors="coerce")
    amounts.loc[negative_parentheses] = -amounts.loc[negative_parentheses].abs()
    return amounts


def run(paths: Paths, seed: int = 42, customers: int = 2000, months: int = 36,
        skip_generate: bool = False, strict: bool = False,
        input_dir: Path | None = None) -> dict:
    paths.raw.mkdir(parents=True, exist_ok=True)
    paths.output.mkdir(parents=True, exist_ok=True)
    if not skip_generate and input_dir is None:
        generate(paths.raw, seed=seed, customers=customers, months=months)
    source_dir = input_dir or paths.raw
    missing = [name for name in ("customers", "invoices", "gl", "budget") if not (source_dir / f"{name}.csv").is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required input CSVs in {source_dir}: {', '.join(missing)}")
    source = {name: pd.read_csv(source_dir / f"{name}.csv") for name in REQUIRED_COLUMNS}
    schema_issues = []
    empty_inputs = []
    for name, frame in source.items():
        missing_columns = sorted(REQUIRED_COLUMNS[name] - set(frame.columns))
        if missing_columns:
            schema_issues.append(f"{name}.csv missing columns: {', '.join(missing_columns)}")
        if frame.empty:
            empty_inputs.append(f"{name}.csv")
    if schema_issues:
        raise ValueError("Input schema is invalid. " + "; ".join(schema_issues))
    if empty_inputs:
        raise ValueError(
            "These CSVs contain headers but no data rows: " + ", ".join(empty_inputs)
            + ". Add your finance rows, or leave --input-dir unset to regenerate the synthetic demo."
        )
    for name, columns in {
        "customers": ["start_date"], "invoices": ["invoice_date", "due_date"],
        "gl": ["posting_date"], "budget": ["month"],
    }.items():
        for column in columns:
            parsed = parse_date_column(source[name][column])
            if column in {"invoice_date", "posting_date", "month"} and parsed.notna().sum() == 0:
                raise ValueError(f"{name}.csv column {column} must contain parseable dates (for example 2025-01-31).")
            source[name][column] = parsed.dt.date
    for table, column in (("invoices", "amount_inr"), ("gl", "amount_inr"), ("budget", "budget_inr")):
        source[table][column] = parse_amount_column(source[table][column])
    for table in ("invoices", "gl", "budget"):
        source[table]["currency"] = source[table]["currency"].astype("string").str.strip().str.upper()
    distinct_invoice_months = pd.to_datetime(source["invoices"]["invoice_date"], errors="coerce").dt.to_period("M").nunique()
    if distinct_invoice_months < 6:
        raise ValueError(f"invoices.csv needs at least six distinct months; found {distinct_invoice_months}.")
    con = duckdb.connect(str(paths.database))
    try:
        con.execute((paths.sql / "01_schema.sql").read_text(encoding="utf-8"))
        for table, frame in source.items():
            target = {"gl": "general_ledger", "budget": "budgets"}.get(table, table)
            con.register("source_frame", frame)
            con.execute(f"CREATE OR REPLACE TABLE {target} AS SELECT * FROM source_frame")
            con.unregister("source_frame")
        kpis = con.execute((paths.sql / "02_kpis.sql").read_text(encoding="utf-8")).df()
        variance = con.execute((paths.sql / "03_variance.sql").read_text(encoding="utf-8")).df()
    finally:
        con.close()

    dq = data_quality(source["customers"], source["invoices"], source["gl"], source["budget"])
    recon = reconcile(source["invoices"], source["gl"])
    recon_detail = reconcile_detail(source["invoices"], source["gl"])
    pvm = pvm_bridge(source["invoices"])
    anomalies = spend_anomalies(source["gl"])
    forecast, forecast_metrics = revenue_forecast(kpis)
    critical_failures = int(((dq["severity"] == "CRITICAL") & (dq["status"] == "FAIL")).sum())
    recon_breaks = int(recon["status"].eq("BREAK").sum())
    failed_rules = int(dq["status"].eq("FAIL").sum())
    latest = kpis.iloc[-1]
    retention = retention_bridge(source["invoices"])
    aging, ar_summary = ar_aging(source["invoices"], float(latest["revenue_inr"]))
    summary = {
        "company": "Nimbus Cloud Pvt Ltd (synthetic)",
        "period_start": str(pd.to_datetime(kpis["month"]).min().date()),
        "period_end": str(pd.to_datetime(kpis["month"]).max().date()),
        "source_row_counts": {name: int(len(frame)) for name, frame in source.items()},
        "period_revenue_inr": round(float(kpis["revenue_inr"].sum()), 2),
        "latest_month": str(pd.to_datetime(latest["month"]).date()),
        "latest_revenue_inr": round(float(latest["revenue_inr"]), 2),
        "latest_arr_proxy_inr": round(float(latest["arr_proxy_inr"]), 2),
        "latest_gross_margin_pct": round(float(latest["gross_margin_pct"]), 2),
        "latest_ebitda_proxy_inr": round(float(latest["ebitda_proxy_inr"]), 2),
        "latest_nrr_proxy_pct": round(float(retention.iloc[-1]["nrr_proxy_pct"]), 2) if not retention.empty else None,
        "latest_grr_proxy_pct": round(float(retention.iloc[-1]["grr_proxy_pct"]), 2) if not retention.empty else None,
        "latest_new_mrr_proxy_inr": round(float(retention.iloc[-1]["new_mrr_proxy_inr"]), 2) if not retention.empty else None,
        "dq_rules_failed": int(dq["status"].eq("FAIL").sum()),
        "dq_issue_count": int(dq["issue_count"].sum()),
        "dq_score_pct": round(100 * (len(dq) - failed_rules) / max(len(dq), 1), 1),
        "critical_dq_failures": critical_failures,
        "reconciliation_months_broken": recon_breaks,
        "spend_anomaly_flags": int(anomalies["is_anomaly"].sum()),
        "forecast_metrics": forecast_metrics,
        "run_status": "REVIEW" if failed_rules or recon_breaks else "PASS",
    }
    summary.update(ar_summary)
    tables = {
        "monthly_kpis": kpis, "budget_variance": variance,
        "data_quality": dq, "reconciliation": recon, "reconciliation_detail": recon_detail,
        "pvm_bridge": pvm, "anomalies": anomalies, "forecast": forecast,
        "mrr_bridge": retention, "ar_aging": aging,
    }
    summary["commentary"] = build_commentary(summary)
    summary["commentary_verified"] = verify_commentary(summary["commentary"], summary)
    summary["commentary_source"] = "deterministic"
    export_report(paths.output, tables, summary)
    if strict and summary["run_status"] == "REVIEW":
        raise RuntimeError("Critical data quality or reconciliation findings; see output report")
    return summary


def main() -> int:
    load_local_env()
    parser = argparse.ArgumentParser(description="Run the FinPulse finance analytics pipeline")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--customers", type=int, default=2000)
    parser.add_argument("--months", type=int, default=36)
    parser.add_argument("--skip-generate", action="store_true", help="Use existing data/raw CSVs")
    parser.add_argument("--input-dir", type=Path, help="Read the four source CSVs from this directory; do not regenerate them")
    parser.add_argument("--strict", action="store_true", help="Return non-zero after writing reports if any DQ or reconciliation check fails")
    parser.add_argument("--database", type=Path, help="Override the DuckDB file path")
    parser.add_argument("--output-dir", type=Path, help="Write reports and the default database under this directory")
    args = parser.parse_args()
    paths = Paths(database_override=args.database, output_override=args.output_dir)
    try:
        summary = run(paths, args.seed, args.customers, args.months, args.skip_generate,
                      args.strict, args.input_dir)
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 2
    print(json.dumps(summary, indent=2))
    print(f"\nReports: {paths.output}")
    return 0
