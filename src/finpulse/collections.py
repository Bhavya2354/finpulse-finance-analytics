"""Open receivables aging based on invoice status and due dates."""

from __future__ import annotations

import numpy as np
import pandas as pd


AGING_BUCKETS = ["Not due", "1–30 days", "31–60 days", "61–90 days", "90+ days", "Unknown due date"]


def ar_aging(invoices: pd.DataFrame, latest_monthly_revenue: float) -> tuple[pd.DataFrame, dict]:
    data = invoices.drop_duplicates("invoice_id", keep="first").copy()
    status = data["status"].astype("string").str.strip().str.lower()
    data = data.loc[status.isin(["open", "overdue", "partially paid", "partially_paid"])].copy()
    due_dates = pd.to_datetime(data["due_date"], errors="coerce")
    as_of = pd.to_datetime(invoices["invoice_date"], errors="coerce").max() + pd.offsets.MonthEnd(0)
    data["due_date"] = due_dates
    data["open_amount_inr"] = pd.to_numeric(data["amount_inr"], errors="coerce").fillna(0)
    data["days_overdue"] = (as_of - due_dates).dt.days
    conditions = [
        data["due_date"].isna(),
        data["days_overdue"].le(0),
        data["days_overdue"].between(1, 30),
        data["days_overdue"].between(31, 60),
        data["days_overdue"].between(61, 90),
        data["days_overdue"].gt(90),
    ]
    data["aging_bucket"] = np.select(
        conditions, ["Unknown due date", "Not due", "1–30 days", "31–60 days", "61–90 days", "90+ days"],
        default="Unknown due date",
    )
    grouped = data.groupby("aging_bucket", as_index=False).agg(
        invoice_count=("invoice_id", "nunique"), open_ar_inr=("open_amount_inr", "sum"),
    )
    all_buckets = pd.DataFrame({"aging_bucket": AGING_BUCKETS})
    grouped = all_buckets.merge(grouped, on="aging_bucket", how="left").fillna({"invoice_count": 0, "open_ar_inr": 0})
    grouped["invoice_count"] = grouped["invoice_count"].astype(int)
    open_ar = float(grouped["open_ar_inr"].sum())
    grouped["pct_open_ar"] = np.where(open_ar > 0, grouped["open_ar_inr"] / open_ar * 100, 0)
    summary = {
        "as_of_date": str(as_of.date()) if pd.notna(as_of) else None,
        "open_ar_inr": round(open_ar, 2),
        "dso_proxy_days": round(open_ar / latest_monthly_revenue * 30, 2) if latest_monthly_revenue > 0 else None,
        "dso_proxy_caveat": "Open AR divided by latest-month revenue × 30; not a paid-date DSO calculation.",
    }
    return grouped, summary
