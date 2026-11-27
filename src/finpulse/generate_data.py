"""Create reproducible synthetic finance extracts with known control breaks."""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import numpy as np
import pandas as pd


SEGMENTS = ["SMB", "Mid-Market", "Enterprise"]
REGIONS = ["North", "South", "East", "West"]
PLANS = ["Starter", "Growth", "Scale"]
BASE_PRICE = {"Starter": 9000.0, "Growth": 26000.0, "Scale": 72000.0}


def generate(output_dir: Path, seed: int = 42, customers: int = 2000,
             start: str = "2023-01-01", months: int = 36) -> dict[str, Path]:
    if customers < 20:
        raise ValueError("customers must be at least 20")
    if months < 12:
        raise ValueError("months must be at least 12")
    output_dir.mkdir(parents=True, exist_ok=True)
    random.seed(seed)
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start, periods=months, freq="MS")

    customer_rows = []
    for i in range(1, customers + 1):
        segment = rng.choice(SEGMENTS, p=[0.58, 0.30, 0.12])
        plan = rng.choice(PLANS, p=[0.48, 0.37, 0.15])
        customer_rows.append({
            "customer_id": f"C{i:05d}", "customer_name": f"Nimbus Client {i:04d}",
            "segment": segment, "region": random.choice(REGIONS), "plan": plan,
            "start_date": (dates[0] - pd.DateOffset(months=int(rng.integers(0, 9)))).date(),
        })
    customer_df = pd.DataFrame(customer_rows)

    invoice_rows = []
    for period_index, month in enumerate(dates):
        for customer in customer_rows:
            # Customer attrition accelerates modestly after the Q3 2024 pricing change.
            elapsed = period_index
            churn_probability = 0.0038 + (0.002 if month >= pd.Timestamp("2024-07-01") else 0)
            if elapsed > 2 and rng.random() < churn_probability:
                continue
            price = BASE_PRICE[customer["plan"]]
            if month >= pd.Timestamp("2024-07-01"):
                price *= 1.08
            if customer["segment"] == "Enterprise":
                price *= 1.15
            seats_factor = float(rng.lognormal(mean=0, sigma=0.08))
            amount = round(price * seats_factor, 2)
            invoice_rows.append({
                "invoice_id": f"INV-{month:%Y%m}-{customer['customer_id']}",
                "customer_id": customer["customer_id"], "invoice_date": month.date(),
                "due_date": (month + pd.Timedelta(days=30)).date(),
                "amount_inr": amount, "currency": "INR", "status": "paid" if rng.random() > 0.08 else "open",
                "segment": customer["segment"], "plan": customer["plan"],
            })
    invoices = pd.DataFrame(invoice_rows)
    if invoices.empty:
        raise ValueError("generator produced no invoice rows")

    # Plant two visible control examples: duplicate invoice and one omitted revenue posting.
    invoices = pd.concat([invoices, invoices.iloc[[min(10, len(invoices) - 1)]]], ignore_index=True)
    gl_rows = []
    revenue_invoice_id = str(invoices.iloc[-2]["invoice_id"])
    for row in invoices.iloc[:-1].itertuples(index=False):  # omit the injected duplicate from GL
        # One real invoice is intentionally missing from the GL revenue subledger.
        if row.invoice_id != revenue_invoice_id:
            gl_rows.append({
                "journal_id": f"J-REV-{row.invoice_id}", "posting_date": row.invoice_date,
                "account": "Revenue", "cost_center": "All",
                "customer_id": row.customer_id, "invoice_id": row.invoice_id,
                "amount_inr": float(row.amount_inr), "currency": "INR",
            })
        cogs = float(row.amount_inr) * 0.24 * float(rng.normal(1.0, 0.035))
        gl_rows.append({
            "journal_id": f"J-COGS-{row.invoice_id}", "posting_date": row.invoice_date,
            "account": "Cost of Revenue", "cost_center": "Engineering",
            "customer_id": row.customer_id, "invoice_id": row.invoice_id,
            "amount_inr": -round(cogs, 2), "currency": "INR",
        })

    budget_rows = []
    for month in dates:
        current_invoices = invoices[pd.to_datetime(invoices["invoice_date"]).dt.to_period("M") == month.to_period("M")]
        revenue = float(current_invoices["amount_inr"].sum())
        budget_rows.append({
            "month": month.date(), "account": "Revenue", "cost_center": "All",
            "budget_inr": round(revenue * 0.98, 2), "currency": "INR",
        })
        # Expenses grow with revenue, with a planted one-month marketing overspend.
        expense_rates = {"Cost of Revenue": 0.24, "Research & Development": 0.19,
                         "Sales & Marketing": 0.23, "General & Admin": 0.12}
        for account, rate in expense_rates.items():
            budget = revenue * rate
            if account == "Sales & Marketing" and month == dates[min(22, len(dates)-1)]:
                budget *= 0.72
            budget_rows.append({
                "month": month.date(), "account": account,
                "cost_center": "Engineering" if account in ("Cost of Revenue", "Research & Development")
                    else ("Sales & Marketing" if account == "Sales & Marketing" else "General & Admin"),
                "budget_inr": round(budget, 2), "currency": "INR",
            })
            if account == "Cost of Revenue":
                # COGS is already posted at invoice grain above.
                continue
            actual = budget * float(rng.normal(1.015, 0.055))
            if account == "Sales & Marketing" and month == dates[min(22, len(dates)-1)]:
                actual = budget * 1.85
            gl_rows.append({
                "journal_id": f"J-EXP-{month:%Y%m}-{account[:3].upper()}",
                "posting_date": month.date(), "account": account,
                "cost_center": "Engineering" if account in ("Cost of Revenue", "Research & Development")
                    else ("Sales & Marketing" if account == "Sales & Marketing" else "General & Admin"),
                "customer_id": None, "invoice_id": None,
                "amount_inr": round(-actual, 2), "currency": "INR",
            })

    frames = {
        "customers.csv": customer_df,
        "invoices.csv": invoices,
        "gl.csv": pd.DataFrame(gl_rows),
        "budget.csv": pd.DataFrame(budget_rows),
    }
    paths = {}
    for name, frame in frames.items():
        path = output_dir / name
        frame.to_csv(path, index=False)
        paths[name.removesuffix(".csv")] = path
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/raw"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--customers", type=int, default=2000)
    parser.add_argument("--months", type=int, default=36)
    args = parser.parse_args()
    generate(args.output, args.seed, args.customers, months=args.months)
    print(f"Synthetic finance extracts written to {args.output}")


if __name__ == "__main__":
    main()
