"""Variance, price-volume-mix-style decomposition, and spend outliers."""

from __future__ import annotations

import numpy as np
import pandas as pd


def pvm_bridge(invoices: pd.DataFrame) -> pd.DataFrame:
    data = invoices.copy()
    data["month"] = pd.to_datetime(data["invoice_date"]).dt.to_period("M").dt.to_timestamp()
    grouped = data.groupby(["month", "plan", "segment"], as_index=False).agg(
        revenue_inr=("amount_inr", "sum"), volume=("customer_id", "nunique"))
    grouped["price_inr"] = grouped["revenue_inr"] / grouped["volume"].replace(0, np.nan)
    grouped = grouped.sort_values("month")
    grouped[["prior_revenue_inr", "prior_volume", "prior_price_inr"]] = grouped.groupby(["plan", "segment"])[
        ["revenue_inr", "volume", "price_inr"]].shift(1).fillna(0)
    grouped["price_effect_inr"] = (grouped["price_inr"] - grouped["prior_price_inr"]) * grouped["prior_volume"]
    grouped["volume_effect_inr"] = (grouped["volume"] - grouped["prior_volume"]) * grouped["prior_price_inr"]
    grouped["mix_effect_inr"] = grouped["revenue_inr"] - grouped["prior_revenue_inr"] - grouped["price_effect_inr"] - grouped["volume_effect_inr"]
    return grouped[["month", "plan", "segment", "revenue_inr", "prior_revenue_inr", "price_effect_inr", "volume_effect_inr", "mix_effect_inr"]]


def spend_anomalies(gl: pd.DataFrame, z_threshold: float = 2.0) -> pd.DataFrame:
    data = gl[gl["account"].ne("Revenue")].copy()
    data["month"] = pd.to_datetime(data["posting_date"]).dt.to_period("M").dt.to_timestamp()
    monthly = data.groupby(["month", "cost_center"], as_index=False).agg(spend_inr=("amount_inr", lambda s: -s.sum()))
    rows = []
    for center, group in monthly.groupby("cost_center"):
        group = group.sort_values("month").copy()
        prior = group["spend_inr"].shift(1)
        rolling_mean = prior.rolling(12, min_periods=6).mean()
        rolling_std = prior.rolling(12, min_periods=6).std(ddof=0).replace(0, np.nan)
        group["baseline_inr"] = rolling_mean
        group["z_score"] = (group["spend_inr"] - rolling_mean) / rolling_std
        group["is_anomaly"] = group["z_score"].abs().ge(z_threshold).fillna(False)
        group["cost_center"] = center
        rows.append(group)
    if not rows:
        return pd.DataFrame(columns=["month", "cost_center", "spend_inr", "baseline_inr", "z_score", "is_anomaly"])
    result = pd.concat(rows, ignore_index=True)
    return result[["month", "cost_center", "spend_inr", "baseline_inr", "z_score", "is_anomaly"]]


def retention_bridge(invoices: pd.DataFrame) -> pd.DataFrame:
    """Customer invoice-based MRR bridge; explicitly a proxy for contract retention."""
    data = invoices.drop_duplicates("invoice_id", keep="first").copy()
    data["month"] = pd.to_datetime(data["invoice_date"]).dt.to_period("M").dt.to_timestamp()
    monthly = data.groupby(["month", "customer_id"], as_index=False)["amount_inr"].sum()
    months = sorted(monthly["month"].unique())
    if len(months) < 2:
        return pd.DataFrame(columns=[
            "month", "starting_mrr_proxy_inr", "new_mrr_proxy_inr", "expansion_inr",
            "contraction_inr", "churned_mrr_inr", "ending_mrr_proxy_inr",
            "nrr_proxy_pct", "grr_proxy_pct",
        ])
    values = monthly.pivot(index="month", columns="customer_id", values="amount_inr").fillna(0)
    rows = []
    for prior_month, month in zip(months[:-1], months[1:]):
        prior = values.loc[prior_month]
        current = values.loc[month]
        prior_active = prior.gt(0)
        current_active = current.gt(0)
        continuing = prior_active & current_active
        starting = float(prior[prior_active].sum())
        new_mrr = float(current[current_active & ~prior_active].sum())
        expansion = float((current[continuing] - prior[continuing]).clip(lower=0).sum())
        contraction = float((prior[continuing] - current[continuing]).clip(lower=0).sum())
        churned = float(prior[prior_active & ~current_active].sum())
        ending = float(current[current_active].sum())
        rows.append({
            "month": month,
            "starting_mrr_proxy_inr": starting,
            "new_mrr_proxy_inr": new_mrr,
            "expansion_inr": expansion,
            "contraction_inr": contraction,
            "churned_mrr_inr": churned,
            "ending_mrr_proxy_inr": ending,
            "nrr_proxy_pct": 100 * (starting + expansion - contraction - churned) / starting if starting else np.nan,
            "grr_proxy_pct": 100 * (starting - contraction - churned) / starting if starting else np.nan,
        })
    return pd.DataFrame(rows)


def revenue_forecast(kpis: pd.DataFrame, horizon: int = 6) -> tuple[pd.DataFrame, dict]:
    """Select a simple model by rolling one-step MAPE, then forecast six months."""
    ordered = kpis.sort_values("month")
    series = ordered["revenue_inr"].astype(float).to_numpy()
    months = pd.to_datetime(ordered["month"])
    if len(series) < 6:
        raise ValueError("At least six monthly KPI observations are required")

    trend_errors, naive_errors = [], []
    first_holdout = max(5, len(series) - 6)
    for idx in range(first_holdout, len(series)):
        train = series[:idx]
        slope, intercept = np.polyfit(np.arange(len(train), dtype=float), train, 1)
        trend_errors.append(abs(float(intercept + slope * idx) - series[idx]))
        naive_errors.append(abs(float(train[-1]) - series[idx]))
    actuals = np.maximum(series[first_holdout:], 1)
    trend_mape = float(np.mean(np.asarray(trend_errors) / actuals) * 100)
    naive_mape = float(np.mean(np.asarray(naive_errors) / actuals) * 100)
    selected_model = "linear_trend" if trend_mape < naive_mape else "naive_last_month"

    last_month = months.iloc[-1]
    future_months = pd.date_range(last_month + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    if selected_model == "linear_trend":
        slope, intercept = np.polyfit(np.arange(len(series), dtype=float), series, 1)
        forecast_x = np.arange(len(series), len(series) + horizon, dtype=float)
        prediction = np.maximum(intercept + slope * forecast_x, 0)
        residual_std = float(np.std(series - (intercept + slope * np.arange(len(series))), ddof=1))
        interval_width = 1.96 * residual_std * np.sqrt(1 + np.arange(1, horizon + 1) / len(series))
    else:
        prediction = np.full(horizon, max(float(series[-1]), 0))
        residual_std = float(np.std(np.diff(series), ddof=1)) if len(series) > 2 else 0.0
        interval_width = 1.96 * residual_std * np.sqrt(np.arange(1, horizon + 1))
    result = pd.DataFrame({
        "month": future_months, "forecast_revenue_inr": prediction,
        "lower_95_inr": np.maximum(prediction - interval_width, 0),
        "upper_95_inr": prediction + interval_width,
        "naive_flat_inr": series[-1],
        "selected_model": selected_model,
    })
    metrics = {
        "selected_model": selected_model,
        "selected_backtest_mape_pct": min(trend_mape, naive_mape),
        "linear_trend_backtest_mape_pct": trend_mape,
        "naive_backtest_mape_pct": naive_mape,
        "holdout_months": len(trend_errors),
        "interval": "Approximate 95% error band; not a calibrated prediction interval.",
        "warning": "Planning indicator only. Validate on the company's own history before operational use.",
    }
    return result, metrics
