"""Deterministic management commentary with a numeric-source guardrail."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation


NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?%?")


def build_commentary(summary: dict) -> str:
    revenue = float(summary["latest_revenue_inr"])
    margin = float(summary["latest_gross_margin_pct"])
    ebitda = float(summary["latest_ebitda_proxy_inr"])
    dq = int(summary["dq_rules_failed"])
    breaks = int(summary["reconciliation_months_broken"])
    return (
        f"Latest monthly revenue was ₹{revenue:,.0f}, gross margin was {margin:.1f}%, "
        f"and modeled EBITDA was ₹{ebitda:,.0f}. The control review found {dq} failed "
        f"data-quality rules and {breaks} reconciliation months with breaks. "
        "Review the exception schedules before using this synthetic management report."
    )


def _canonical(value: str) -> Decimal | None:
    cleaned = value.rstrip("%").replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def verify_commentary(text: str, summary: dict, additional_numbers=()) -> bool:
    """Require every numeric token to equal a rounded source number."""
    source = [summary.get(key) for key in (
        "latest_revenue_inr", "latest_gross_margin_pct", "latest_ebitda_proxy_inr",
        "dq_rules_failed", "reconciliation_months_broken",
    )]
    allowed: set[Decimal] = set()
    for value in [*source, *additional_numbers]:
        if value is None:
            continue
        number = float(value)
        for precision in (0, 1, 2):
            allowed.add(Decimal(f"{number:.{precision}f}"))
    tokens = [_canonical(match) for match in NUMBER_PATTERN.findall(text)]
    return bool(tokens) and all(token is not None and token in allowed for token in tokens)
