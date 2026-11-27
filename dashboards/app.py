"""Interactive local finance close runner and results dashboard."""

from __future__ import annotations

import json
import hashlib
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from finpulse.config import Paths, load_local_env
from finpulse.generate_data import generate
from finpulse.pipeline import run
from finpulse.what_if import apply_demo_scenario


load_local_env()
PATHS = Paths()
OUTPUT = PATHS.output
st.set_page_config(page_title="FinPulse | Nimbus Cloud", layout="wide")
st.title("FinPulse | Nimbus Cloud finance pulse")
st.caption("Local, on-demand finance analytics · INR · Synthetic demo or your own CSVs")


def read_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_external_input(input_dir: Path) -> dict:
    """Use a temporary warehouse for supplied inputs; keep aggregate reports only."""
    with tempfile.TemporaryDirectory(prefix="finpulse-input-") as temp_dir:
        isolated_paths = Paths(
            root=PATHS.root,
            database_override=Path(temp_dir) / "finpulse.duckdb",
            output_override=OUTPUT,
        )
        return run(isolated_paths, input_dir=input_dir)


def run_demo_scenario(seed: int, customers: int, price_pct: float,
                      marketing_pct: float, churn_count: int) -> tuple[dict, dict]:
    """Run a matched baseline and adjusted synthetic scenario for comparison."""
    with tempfile.TemporaryDirectory(prefix="finpulse-demo-") as temp_dir:
        temp_root = Path(temp_dir)
        base_inputs = temp_root / "baseline_inputs"
        generate(base_inputs, seed=seed, customers=customers, months=36)

        baseline_output = OUTPUT / "baseline"
        baseline_paths = Paths(
            root=PATHS.root,
            database_override=baseline_output / "finpulse.duckdb",
            output_override=baseline_output,
        )
        baseline = run(baseline_paths, input_dir=base_inputs)

        scenario_inputs = temp_root / "scenario_inputs"
        assumptions = apply_demo_scenario(
            base_inputs,
            scenario_inputs,
            price_uplift_pct=price_pct,
            marketing_spend_uplift_pct=marketing_pct,
            churn_top_customers=churn_count,
            lookback_months=6,
        )
        current = run_external_input(scenario_inputs)
        (OUTPUT / "scenario_assumptions.json").write_text(
            json.dumps(assumptions, indent=2), encoding="utf-8"
        )
        return baseline, current


def validate_input_dir(folder: Path) -> str | None:
    required = ("customers.csv", "invoices.csv", "gl.csv", "budget.csv")
    missing = [name for name in required if not (folder / name).is_file()]
    if missing:
        return f"Missing CSV files: {', '.join(missing)}"
    try:
        empty = [name for name in required if pd.read_csv(folder / name).empty]
        if empty:
            return f"These files have headers but no rows: {', '.join(empty)}"
        invoice_dates = pd.to_datetime(pd.read_csv(folder / "invoices.csv")["invoice_date"], errors="coerce")
    except (ValueError, KeyError, OSError) as exc:
        return f"Could not read the input CSVs: {exc}"
    if invoice_dates.dt.to_period("M").nunique() < 6:
        return "The invoices file needs at least six distinct months for the forecast."
    return None


def input_signature(uploaded, folder_text: str, demo_settings: tuple) -> str:
    digest = hashlib.sha256()
    if uploaded:
        for file in sorted(uploaded, key=lambda item: item.name.lower()):
            digest.update(file.name.lower().encode("utf-8"))
            digest.update(hashlib.sha256(file.getvalue()).digest())
        return digest.hexdigest()
    if folder_text.strip():
        folder = Path(folder_text.strip())
        if not folder.is_absolute():
            folder = PATHS.root / folder
        for name in ("customers.csv", "invoices.csv", "gl.csv", "budget.csv"):
            path = folder / name
            digest.update(name.encode("utf-8"))
            if path.is_file():
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
        return digest.hexdigest()
    return hashlib.sha256(json.dumps(demo_settings, sort_keys=True).encode("utf-8")).hexdigest()


st.subheader("Choose your input")
uploaded_files = st.file_uploader(
    "Upload customers.csv, invoices.csv, gl.csv, and budget.csv",
    type=["csv"], accept_multiple_files=True,
    help="All four files are required. Uploaded source files and the temporary database are removed after the run; the Excel/CSV outputs remain, including invoice IDs in reconciliation exceptions.",
)
with st.expander("Use files already in a local folder"):
    input_folder = st.text_input(
        "Input folder path", placeholder="data/incoming/monthly_close",
        help="Enter only the folder path, not a command. It must contain the four CSVs.",
    )

demo_mode = not uploaded_files and not input_folder.strip()
if demo_mode:
    st.subheader("Demo business assumptions")
    st.caption("These controls adjust only the generated demo. Uploaded or folder-based finance data is analyzed as supplied.")
    with st.expander("Adjust the business scenario", expanded=True):
        controls = st.columns(4)
        with controls[0]:
            seed = st.number_input("Repeatable seed", min_value=1, max_value=999999, value=42, step=1)
        with controls[1]:
            customers = st.slider("Customers", min_value=500, max_value=5000, value=2000, step=500)
        with controls[2]:
            price_pct = st.slider("Price uplift · recent 6 months", min_value=0, max_value=25, value=0, step=1)
        with controls[3]:
            marketing_pct = st.slider("Marketing spend increase · latest month", min_value=0, max_value=100, value=0, step=5)
        churn_count = st.slider("Churn largest customers · recent 6 months", min_value=0, max_value=20, value=0, step=1)
else:
    seed, customers, price_pct, marketing_pct, churn_count = 42, 2000, 0, 0, 0

run_clicked = st.button("Run full pipeline", type="primary", width="stretch")

current_signature = input_signature(
    uploaded_files,
    input_folder,
    (int(seed), int(customers), float(price_pct), float(marketing_pct), int(churn_count)) if demo_mode else (),
)

if run_clicked:
    previous = read_json(OUTPUT / "run_summary.json")
    st.session_state.pop("current_baseline", None)
    st.session_state.pop("current_scenario", None)
    st.session_state.pop("prior_run", None)
    try:
        with st.spinner("Running the complete finance close..."):
            if uploaded_files and input_folder.strip():
                raise ValueError("Choose CSV uploads or a local folder, not both.")
            if uploaded_files:
                by_name = {Path(file.name).name.lower(): file for file in uploaded_files}
                names = ("customers.csv", "invoices.csv", "gl.csv", "budget.csv")
                missing = [name for name in names if name not in by_name]
                if missing:
                    raise ValueError(f"Upload all four CSVs. Missing: {', '.join(missing)}")
                with tempfile.TemporaryDirectory(prefix="finpulse-upload-") as temp_dir:
                    upload_dir = Path(temp_dir)
                    for name in names:
                        (upload_dir / name).write_bytes(by_name[name].getvalue())
                    issue = validate_input_dir(upload_dir)
                    if issue:
                        raise ValueError(issue)
                    current = run_external_input(upload_dir)
                st.session_state["input_mode"] = "Uploaded CSVs"
            elif input_folder.strip():
                selected = Path(input_folder.strip())
                if not selected.is_absolute():
                    selected = PATHS.root / selected
                issue = validate_input_dir(selected)
                if issue:
                    raise ValueError(issue)
                current = run_external_input(selected)
                st.session_state["input_mode"] = "Local CSV folder"
            else:
                baseline, current = run_demo_scenario(
                    int(seed), int(customers), float(price_pct), float(marketing_pct),
                    int(churn_count),
                )
                st.session_state["current_baseline"] = baseline
                st.session_state["input_mode"] = "Synthetic demo what-if"
            st.session_state["prior_run"] = previous
            st.session_state["current_scenario"] = current
            st.session_state["applied_input_signature"] = current_signature
    except Exception as exc:
        st.error(f"Pipeline failed: {exc}")
    else:
        st.success(f"Pipeline finished: {current['run_status']}")
        st.rerun()


summary = read_json(OUTPUT / "run_summary.json")
required_outputs = ["monthly_kpis.csv", "budget_variance.csv", "data_quality.csv", "reconciliation.csv", "anomalies.csv"]
missing_outputs = [name for name in required_outputs if not (OUTPUT / name).is_file()]
if summary is None or missing_outputs:
    st.info("Choose demo settings or your four CSVs, then click **Run full pipeline**.")
    st.stop()

if st.session_state.get("applied_input_signature") and current_signature != st.session_state["applied_input_signature"]:
    st.warning("Your input files or demo assumptions changed. Click **Run full pipeline** to refresh these results.")

kpis = pd.read_csv(OUTPUT / "monthly_kpis.csv", parse_dates=["month"])
variance = pd.read_csv(OUTPUT / "budget_variance.csv", parse_dates=["month"])
dq = pd.read_csv(OUTPUT / "data_quality.csv")
recon = pd.read_csv(OUTPUT / "reconciliation.csv", parse_dates=["month"])
anomalies = pd.read_csv(OUTPUT / "anomalies.csv", parse_dates=["month"])
reconciliation_detail_path = OUTPUT / "reconciliation_detail.csv"
reconciliation_detail = pd.read_csv(reconciliation_detail_path) if reconciliation_detail_path.exists() else pd.DataFrame()
forecast_path = OUTPUT / "forecast.csv"
pvm_path = OUTPUT / "pvm_bridge.csv"
mrr_bridge_path = OUTPUT / "mrr_bridge.csv"
ar_aging_path = OUTPUT / "ar_aging.csv"
forecast = pd.read_csv(forecast_path, parse_dates=["month"]) if forecast_path.exists() else pd.DataFrame()
pvm = pd.read_csv(pvm_path, parse_dates=["month"]) if pvm_path.exists() else pd.DataFrame()
mrr_bridge = pd.read_csv(mrr_bridge_path, parse_dates=["month"]) if mrr_bridge_path.exists() else pd.DataFrame()
ar_aging = pd.read_csv(ar_aging_path) if ar_aging_path.exists() else pd.DataFrame()
latest = kpis.iloc[-1]

st.caption(f"Input: {st.session_state.get('input_mode', 'Latest completed run')} · {summary['period_start']} to {summary['period_end']}")
st.subheader(f"Close status: {summary['run_status']}")
if summary.get("commentary"):
    st.info(summary["commentary"])
st.caption(f"Commentary source: {summary.get('commentary_source', 'deterministic')} · Numeric verification: {'passed' if summary.get('commentary_verified') else 'not verified'}")

columns = st.columns(4)
columns[0].metric("Latest revenue", f"₹{latest.revenue_inr:,.0f}", f"{latest.revenue_mom_pct:.1f}% MoM" if pd.notna(latest.revenue_mom_pct) else None)
columns[1].metric("ARR proxy", f"₹{latest.arr_proxy_inr:,.0f}")
columns[2].metric("Gross margin", f"{latest.gross_margin_pct:.1f}%")
columns[3].metric("EBITDA proxy", f"₹{latest.ebitda_proxy_inr:,.0f}")

retention_cols = st.columns(4)
retention_cols[0].metric("NRR proxy", f"{summary['latest_nrr_proxy_pct']:.1f}%" if summary.get("latest_nrr_proxy_pct") is not None else "—")
retention_cols[1].metric("GRR proxy", f"{summary['latest_grr_proxy_pct']:.1f}%" if summary.get("latest_grr_proxy_pct") is not None else "—")
retention_cols[2].metric("Open receivables", f"₹{summary.get('open_ar_inr', 0):,.0f}")
retention_cols[3].metric("DSO proxy", f"{summary['dso_proxy_days']:.1f} days" if summary.get("dso_proxy_days") is not None else "—")
st.caption("Retention uses invoice behavior as an MRR proxy; AR aging uses invoice status and due dates. DSO is a proxy because payment dates are not supplied.")

counts = summary.get("source_row_counts", {})
if counts:
    st.caption("Rows loaded · " + " · ".join(f"{name}: {count:,}" for name, count in counts.items()))

baseline = st.session_state.get("current_baseline")
if baseline:
    st.subheader("What changed vs. baseline")
    deltas = st.columns(4)
    deltas[0].metric("Revenue", f"₹{summary['latest_revenue_inr']:,.0f}", f"₹{summary['latest_revenue_inr'] - baseline['latest_revenue_inr']:+,.0f}")
    deltas[1].metric("ARR proxy", f"₹{summary['latest_arr_proxy_inr']:,.0f}", f"₹{summary['latest_arr_proxy_inr'] - baseline['latest_arr_proxy_inr']:+,.0f}")
    deltas[2].metric("Gross margin", f"{summary['latest_gross_margin_pct']:.2f}%", f"{summary['latest_gross_margin_pct'] - baseline['latest_gross_margin_pct']:+.2f} pp")
    deltas[3].metric("EBITDA proxy", f"₹{summary['latest_ebitda_proxy_inr']:,.0f}", f"₹{summary['latest_ebitda_proxy_inr'] - baseline['latest_ebitda_proxy_inr']:+,.0f}")
    control_deltas = st.columns(3)
    control_deltas[0].metric("DQ issues", summary["dq_issue_count"], summary["dq_issue_count"] - baseline["dq_issue_count"], delta_color="inverse")
    control_deltas[1].metric("Broken reconciliation months", summary["reconciliation_months_broken"], summary["reconciliation_months_broken"] - baseline["reconciliation_months_broken"], delta_color="inverse")
    control_deltas[2].metric("Spend anomaly flags", summary["spend_anomaly_flags"], summary["spend_anomaly_flags"] - baseline["spend_anomaly_flags"], delta_color="inverse")
    assumptions = read_json(OUTPUT / "scenario_assumptions.json") or {}
    st.caption(f"Assumptions applied to the latest six months: {assumptions.get('price_uplift_pct', 0):g}% price uplift, {assumptions.get('marketing_spend_uplift_pct', 0):g}% latest-month marketing increase, churn of {assumptions.get('churn_top_customers', 0)} large customers.")

prior = st.session_state.get("prior_run")
if prior and not baseline:
    st.subheader("Change vs. previous run")
    deltas = st.columns(4)
    deltas[0].metric("Revenue", f"₹{summary['latest_revenue_inr']:,.0f}", f"₹{summary['latest_revenue_inr'] - prior['latest_revenue_inr']:+,.0f}")
    deltas[1].metric("ARR proxy", f"₹{summary['latest_arr_proxy_inr']:,.0f}", f"₹{summary['latest_arr_proxy_inr'] - prior['latest_arr_proxy_inr']:+,.0f}")
    deltas[2].metric("Gross margin", f"{summary['latest_gross_margin_pct']:.2f}%", f"{summary['latest_gross_margin_pct'] - prior['latest_gross_margin_pct']:+.2f} pp")
    deltas[3].metric("EBITDA proxy", f"₹{summary['latest_ebitda_proxy_inr']:,.0f}", f"₹{summary['latest_ebitda_proxy_inr'] - prior['latest_ebitda_proxy_inr']:+,.0f}")
    control_deltas = st.columns(3)
    control_deltas[0].metric("DQ issues", summary["dq_issue_count"], summary["dq_issue_count"] - prior["dq_issue_count"], delta_color="inverse")
    control_deltas[1].metric("Broken reconciliation months", summary["reconciliation_months_broken"], summary["reconciliation_months_broken"] - prior["reconciliation_months_broken"], delta_color="inverse")
    control_deltas[2].metric("Spend anomaly flags", summary["spend_anomaly_flags"], summary["spend_anomaly_flags"] - prior["spend_anomaly_flags"], delta_color="inverse")

variance_months = sorted(variance["month"].dropna().unique())
selected_variance_month = st.selectbox(
    "Budget variance month", variance_months,
    index=len(variance_months) - 1,
    format_func=lambda value: pd.Timestamp(value).strftime("%b %Y"),
) if variance_months else None
selected_variance = variance[variance["month"] == selected_variance_month] if selected_variance_month is not None else variance

left, right = st.columns(2)
with left:
    st.subheader("Revenue and EBITDA trend")
    st.line_chart(kpis.set_index("month")[["revenue_inr", "ebitda_proxy_inr"]])
with right:
    st.subheader("Selected-month budget variance")
    st.bar_chart(selected_variance.set_index("account")["variance_inr"].sort_values())
st.dataframe(
    selected_variance[["account", "cost_center", "budget_inr", "actual_inr", "variance_inr", "variance_pct", "status"]],
    width="stretch", hide_index=True,
)

if not forecast.empty:
    st.subheader("Revenue outlook")
    history = kpis[["month", "revenue_inr"]].rename(columns={"revenue_inr": "historical_revenue_inr"}).set_index("month")
    future = forecast[["month", "forecast_revenue_inr"]].set_index("month")
    st.line_chart(history.join(future, how="outer"))
    forecast_metrics = summary.get("forecast_metrics", {})
    st.caption(
        f"Selected {forecast_metrics.get('selected_model', 'forecast model')} using the lower rolling holdout MAPE "
        f"({forecast_metrics.get('selected_backtest_mape_pct', float('nan')):.2f}%). "
        "Planning indicator only; interval is approximate, not calibrated."
    )

with st.expander("Price, volume, and mix bridge"):
    if not pvm.empty:
        latest_pvm = pvm[pvm["month"] == pvm["month"].max()]
        st.dataframe(latest_pvm, width="stretch", hide_index=True)

with st.expander("Customer MRR retention bridge (proxy)"):
    if not mrr_bridge.empty:
        st.dataframe(mrr_bridge.tail(12), width="stretch", hide_index=True)

st.subheader("Open receivables aging")
if not ar_aging.empty:
    st.dataframe(ar_aging, width="stretch", hide_index=True)

st.subheader("Data quality scorecard")
st.metric("DQ rule pass rate", f"{summary.get('dq_score_pct', 0):.1f}%", f"{summary.get('dq_issue_count', 0)} issue(s)", delta_color="inverse")
st.dataframe(dq, width="stretch", hide_index=True)
st.subheader("Invoice-to-GL reconciliation breaks")
st.dataframe(recon[recon.status == "BREAK"], width="stretch", hide_index=True)
if not reconciliation_detail.empty:
    with st.expander("Invoice-level reconciliation exceptions"):
        st.dataframe(reconciliation_detail[reconciliation_detail.status != "PASS"], width="stretch", hide_index=True)
st.subheader("Spend anomaly review")
st.dataframe(anomalies[anomalies.is_anomaly == True], width="stretch", hide_index=True)

report_path = OUTPUT / "management_report.xlsx"
if report_path.exists():
    st.download_button("Download Excel management report", report_path.read_bytes(),
                       file_name="finpulse_management_report.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       width="stretch")
