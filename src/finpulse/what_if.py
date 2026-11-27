"""Apply transparent demo-only commercial assumptions to source CSVs."""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd


def apply_demo_scenario(
    source_dir: Path,
    target_dir: Path,
    *,
    price_uplift_pct: float = 0.0,
    marketing_spend_uplift_pct: float = 0.0,
    churn_top_customers: int = 0,
    lookback_months: int = 6,
) -> dict:
    """Copy baseline inputs, adjust requested assumptions, and return an audit summary."""
    if not 0 <= price_uplift_pct <= 50:
        raise ValueError("price_uplift_pct must be between 0 and 50")
    if not 0 <= marketing_spend_uplift_pct <= 300:
        raise ValueError("marketing_spend_uplift_pct must be between 0 and 300")
    if not 0 <= churn_top_customers <= 100:
        raise ValueError("churn_top_customers must be between 0 and 100")
    if lookback_months < 1:
        raise ValueError("lookback_months must be positive")

    target_dir.mkdir(parents=True, exist_ok=True)
    for name in ("customers.csv", "invoices.csv", "gl.csv", "budget.csv"):
        shutil.copy2(source_dir / name, target_dir / name)
    invoices = pd.read_csv(target_dir / "invoices.csv")
    gl = pd.read_csv(target_dir / "gl.csv")
    invoice_dates = pd.to_datetime(invoices["invoice_date"])
    gl_dates = pd.to_datetime(gl["posting_date"])
    last_month = invoice_dates.max().to_period("M").to_timestamp()
    period_start = last_month - pd.DateOffset(months=lookback_months - 1)
    changed = {"price_invoices": 0, "marketing_postings": 0, "churn_customers": 0}

    if price_uplift_pct:
        factor = 1 + price_uplift_pct / 100
        invoice_mask = invoice_dates.ge(period_start)
        invoices.loc[invoice_mask, "amount_inr"] = (invoices.loc[invoice_mask, "amount_inr"] * factor).round(2)
        revenue_mask = gl_dates.ge(period_start) & gl["account"].eq("Revenue")
        gl.loc[revenue_mask, "amount_inr"] = (gl.loc[revenue_mask, "amount_inr"] * factor).round(2)
        changed["price_invoices"] = int(invoice_mask.sum())

    if marketing_spend_uplift_pct:
        latest_month_mask = gl_dates.dt.to_period("M").eq(last_month.to_period("M"))
        marketing_mask = latest_month_mask & gl["account"].eq("Sales & Marketing")
        factor = 1 + marketing_spend_uplift_pct / 100
        gl.loc[marketing_mask, "amount_inr"] = (gl.loc[marketing_mask, "amount_inr"] * factor).round(2)
        changed["marketing_postings"] = int(marketing_mask.sum())

    if churn_top_customers:
        latest_month_mask = invoice_dates.dt.to_period("M").eq(last_month.to_period("M"))
        latest_gl_mask = gl["account"].eq("Revenue") & gl_dates.dt.to_period("M").eq(last_month.to_period("M"))
        posted_invoice_ids = set(gl.loc[latest_gl_mask, "invoice_id"].dropna())
        candidates = invoices.loc[latest_month_mask & invoices["invoice_id"].isin(posted_invoice_ids)]
        churn_ids = set(candidates.nlargest(churn_top_customers, "amount_inr")["customer_id"])
        recent_invoice_mask = invoices["customer_id"].isin(churn_ids) & invoice_dates.ge(period_start)
        recent_gl_mask = (
            gl["customer_id"].isin(churn_ids)
            & gl_dates.ge(period_start)
            & gl["account"].isin(["Revenue", "Cost of Revenue"])
        )
        invoices = invoices.loc[~recent_invoice_mask].reset_index(drop=True)
        gl = gl.loc[~recent_gl_mask].reset_index(drop=True)
        changed["churn_customers"] = len(churn_ids)

    invoices.to_csv(target_dir / "invoices.csv", index=False)
    gl.to_csv(target_dir / "gl.csv", index=False)
    return {
        "period_start": str(period_start.date()),
        "period_end": str(last_month.date()),
        "price_uplift_pct": float(price_uplift_pct),
        "marketing_spend_uplift_pct": float(marketing_spend_uplift_pct),
        "churn_top_customers": int(churn_top_customers),
        "changed_rows": changed,
    }
