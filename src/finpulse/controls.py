"""Data quality scorecard and invoice-to-ledger reconciliation."""

from __future__ import annotations

import pandas as pd
import numpy as np


SUPPORTED_ACCOUNTS = {
    "Revenue", "Cost of Revenue", "Research & Development",
    "Sales & Marketing", "General & Admin",
}


def _finding(rule: str, severity: str, count: int, detail: str) -> dict:
    return {"rule": rule, "severity": severity, "status": "PASS" if count == 0 else "FAIL",
            "issue_count": int(count), "detail": detail}


def data_quality(customers: pd.DataFrame, invoices: pd.DataFrame,
                 gl: pd.DataFrame, budgets: pd.DataFrame) -> pd.DataFrame:
    future = pd.Timestamp.today().normalize().date()
    invoice_dates = pd.to_datetime(invoices["invoice_date"], errors="coerce")
    gl_dates = pd.to_datetime(gl["posting_date"], errors="coerce")
    due_dates = pd.to_datetime(invoices["due_date"], errors="coerce")
    invoice_amounts = pd.to_numeric(invoices["amount_inr"], errors="coerce")
    gl_amounts = pd.to_numeric(gl["amount_inr"], errors="coerce")
    budget_amounts = pd.to_numeric(budgets["budget_inr"], errors="coerce")
    expense_rows = gl["account"].ne("Revenue")
    checks = [
        _finding("customer_id_not_null", "CRITICAL", int(customers["customer_id"].isna().sum()), "Customer key must be present."),
        _finding("customer_id_unique", "CRITICAL", int(customers["customer_id"].duplicated(keep="first").sum()), "Customer identifiers must be unique."),
        _finding("invoice_id_not_null", "CRITICAL", int(invoices["invoice_id"].isna().sum()), "Invoice key must be present."),
        _finding("invoice_id_unique", "CRITICAL", int(invoices["invoice_id"].duplicated(keep="first").sum()), "Duplicate invoice identifiers."),
        _finding("invoice_status_supported", "HIGH", int((~invoices["status"].astype("string").str.strip().str.lower().isin(["paid", "open", "overdue", "partially paid", "partially_paid"])).sum()), "Map payment status to paid, open, overdue, or partially paid."),
        _finding("invoice_customer_exists", "CRITICAL", int((~invoices["customer_id"].isin(customers["customer_id"])).sum()), "Invoice customer must exist in customer dimension."),
        _finding("invoice_currency_inr", "HIGH", int((invoices["currency"] != "INR").sum()), "Demo supports INR only."),
        _finding("invoice_amount_positive", "CRITICAL", int((invoice_amounts.isna() | ~np.isfinite(invoice_amounts) | invoice_amounts.le(0)).sum()), "Invoice values must be finite and positive."),
        _finding("invoice_date_valid", "HIGH", int(invoice_dates.isna().sum() + (invoice_dates.dt.date > future).sum()), "Invoice date must parse and cannot be in the future."),
        _finding("invoice_due_date_valid", "HIGH", int(due_dates.isna().sum() + (due_dates < invoice_dates).sum()), "Due dates must parse and be on or after the invoice date."),
        _finding("gl_journal_id_not_null", "CRITICAL", int(gl["journal_id"].isna().sum()), "Journal key must be present."),
        _finding("gl_journal_id_unique", "CRITICAL", int(gl["journal_id"].duplicated(keep="first").sum()), "Journal identifiers must be unique."),
        _finding("gl_amount_valid", "CRITICAL", int((gl_amounts.isna() | ~np.isfinite(gl_amounts) | gl_amounts.eq(0)).sum()), "GL amounts must be finite and non-zero."),
        _finding("gl_sign_matches_account", "CRITICAL", int((gl["account"].eq("Revenue") & gl_amounts.le(0) | expense_rows & gl_amounts.ge(0)).fillna(True).sum()), "Revenue must be positive; modeled expenses must be negative."),
        _finding("gl_account_supported", "HIGH", int((~gl["account"].isin(SUPPORTED_ACCOUNTS)).sum()), "Map source chart-of-account values to the supported demo accounts."),
        _finding("gl_revenue_invoice_link", "HIGH", int((gl["account"].eq("Revenue") & ~gl["invoice_id"].isin(invoices["invoice_id"])).sum()), "Each revenue posting must reference an invoice for reconciliation."),
        _finding("gl_currency_inr", "HIGH", int((gl["currency"] != "INR").sum()), "Demo supports INR only."),
        _finding("gl_date_valid", "HIGH", int(gl_dates.isna().sum() + (gl_dates.dt.date > future).sum()), "Posting date must parse and cannot be in the future."),
        _finding("budget_amount_nonnegative", "HIGH", int((budget_amounts.isna() | ~np.isfinite(budget_amounts) | budget_amounts.lt(0)).sum()), "Budget values must be finite and non-negative."),
        _finding("budget_key_unique", "HIGH", int(budgets.duplicated(["month", "account", "cost_center"], keep="first").sum()), "Only one budget row is allowed per month/account/cost center."),
        _finding("budget_account_supported", "HIGH", int((~budgets["account"].isin(SUPPORTED_ACCOUNTS)).sum()), "Budget accounts must map to the supported chart of accounts."),
        _finding("budget_currency_inr", "HIGH", int((budgets["currency"] != "INR").sum()), "Demo supports INR only."),
    ]
    return pd.DataFrame(checks)


def reconcile(invoices: pd.DataFrame, gl: pd.DataFrame, tolerance: float = 1.0) -> pd.DataFrame:
    inv = invoices.copy()
    led = gl[gl["account"].eq("Revenue")].copy()
    inv["month"] = pd.to_datetime(inv["invoice_date"]).dt.to_period("M").dt.to_timestamp()
    led["month"] = pd.to_datetime(led["posting_date"]).dt.to_period("M").dt.to_timestamp()
    inv_month = inv.groupby("month", as_index=False).agg(invoice_amount_inr=("amount_inr", "sum"), invoice_count=("invoice_id", "size"))
    gl_month = led.groupby("month", as_index=False).agg(gl_revenue_inr=("amount_inr", "sum"), gl_invoice_count=("invoice_id", "nunique"))
    result = inv_month.merge(gl_month, on="month", how="outer").fillna(0)
    result["difference_inr"] = result["invoice_amount_inr"] - result["gl_revenue_inr"]
    result["status"] = result["difference_inr"].abs().le(tolerance).map({True: "PASS", False: "BREAK"})
    return result.sort_values("month").reset_index(drop=True)


def reconcile_detail(invoices: pd.DataFrame, gl: pd.DataFrame, tolerance: float = 1.0) -> pd.DataFrame:
    """Tie invoice IDs to revenue postings and identify the exact break type."""
    invoice_rows = invoices.copy()
    revenue_rows = gl.loc[gl["account"].eq("Revenue")].copy()
    invoice_rows["invoice_id"] = invoice_rows["invoice_id"].astype("string")
    revenue_rows["invoice_id"] = revenue_rows["invoice_id"].astype("string")
    invoice_rows["invoice_amount_inr"] = pd.to_numeric(invoice_rows["amount_inr"], errors="coerce")
    revenue_rows["gl_revenue_inr"] = pd.to_numeric(revenue_rows["amount_inr"], errors="coerce")
    invoice_rollup = invoice_rows.groupby("invoice_id", dropna=False, as_index=False).agg(
        invoice_amount_inr=("invoice_amount_inr", "sum"), invoice_row_count=("invoice_id", "size"),
        customer_id=("customer_id", "first"), invoice_month=("invoice_date", "first"),
    )
    gl_rollup = revenue_rows.groupby("invoice_id", dropna=False, as_index=False).agg(
        gl_revenue_inr=("gl_revenue_inr", "sum"), gl_posting_count=("invoice_id", "size"),
    )
    detail = invoice_rollup.merge(gl_rollup, on="invoice_id", how="outer")
    detail["invoice_row_count"] = detail["invoice_row_count"].fillna(0).astype(int)
    detail["gl_posting_count"] = detail["gl_posting_count"].fillna(0).astype(int)
    detail[["invoice_amount_inr", "gl_revenue_inr"]] = detail[["invoice_amount_inr", "gl_revenue_inr"]].fillna(0)
    detail["difference_inr"] = detail["invoice_amount_inr"] - detail["gl_revenue_inr"]
    has_invoice = detail["invoice_row_count"].gt(0)
    has_gl = detail["gl_posting_count"].gt(0)
    detail["status"] = np.select(
        [detail["invoice_id"].isna(), detail["invoice_row_count"].gt(1), ~has_gl, ~has_invoice,
         detail["difference_inr"].abs().gt(tolerance)],
        ["MISSING_INVOICE_ID", "DUPLICATE_INVOICE", "MISSING_GL", "ORPHAN_GL", "AMOUNT_MISMATCH"],
        default="PASS",
    )
    return detail.sort_values(["status", "invoice_month"], na_position="last").reset_index(drop=True)
