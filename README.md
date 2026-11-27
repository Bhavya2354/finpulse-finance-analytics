# FinPulse

**A finance analytics and close-control workbench** built with Python, SQL, DuckDB, and Streamlit. It turns four monthly finance extracts into a reviewable management pack: operating KPIs, budget variance, invoice-to-ledger controls, receivables, anomaly flags, a cautious revenue forecast, and a browser dashboard.

> **Portfolio demo notice:** The bundled/default dataset is fictional and generated locally. Results below are reproducible synthetic-demo measurements, not claims about a real company, audited statements, or realized savings. FinPulse is a local analytics application; it does not connect to a live ERP or stream data continuously.

## Start here

**Author:** Bhavya

### Browser dashboard

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e ".[dashboard]"
streamlit run dashboards/app.py
```

Open the local URL Streamlit prints (normally `http://localhost:8501`). Choose **Synthetic demo** to change the seed/scale and run what-if assumptions, **Upload CSVs** to analyze four extracts in the browser, or **Local input folder** to use a folder on your computer. Click **Run full pipeline**. Changing an input or assumption marks the previous view stale until rerun. Computation is on-demand; it is not live ERP integration.

### Command line

```powershell
python -m pip install -e .
python -m finpulse
```

This generates the default seeded demo and runs the whole pipeline. To analyze your own files:

```powershell
python -m finpulse --input-dir data/incoming/monthly_close
```

Put exactly these files in that folder: `customers.csv`, `invoices.csv`, `gl.csv`, and `budget.csv`. Column names, grain, signs, and definitions are in [docs/data_dictionary.md](docs/data_dictionary.md). Use at least six distinct invoice months for forecast evaluation. A run writes a fresh report pack under `output/`. `--strict` exits non-zero after producing the pack if quality or reconciliation checks fail. `--skip-generate` reuses the standard `data/raw/` extracts; it does not select a custom input folder.

Optional read-only SQL helper:

```powershell
python -m pip install -e ".[sql]"
python -m finpulse.ask "SELECT account, SUM(amount_inr) FROM general_ledger GROUP BY account"
```

Management commentary is generated deterministically from the calculated summary and checked against its numeric source values. The analytics pipeline does not require an external AI service or secret. Never commit `.env` or customer financial data.

## What users provide and what changes

| Input | Expected content | What it affects |
|---|---|---|
| `customers.csv` | One row per customer, segment/region/plan and start date | Customer dimensions and cohort/retention proxy slices |
| `invoices.csv` | Invoice/customer IDs, invoice and due dates, amount, status, currency, segment and plan | Revenue, MRR/ARR proxies, customer activity, receivables and forecast history |
| `gl.csv` | Posting/journal ID, posting date, account, cost center, optional invoice/customer IDs and signed amount | Revenue and cost of revenue, EBITDA proxy, monthly reconciliation and spend analysis |
| `budget.csv` | Month, account, cost center and budget amount | Actual-vs-budget variance by month/account/cost center |

Use the documented schema, ISO dates, INR and sign conventions. Invoices and revenue ledger amounts are positive; expense postings are negative; budgets are positive. The pipeline validates required files and columns, dates and financial logic, then replaces the local analytics tables and report outputs for that run. It reports missing/invalid extracts instead of quietly calling them real results. Do not upload identifiable or confidential finance data to a public repo; the dashboard processes uploads locally, but output exception reports can contain invoice/customer IDs.

In the synthetic dashboard, users can change seed, customer scale, price uplift, latest-month marketing spend, and churn assumptions. The what-if model edits demo invoices/GL and compares the changed run with a same-seed baseline. These controls do not alter uploaded files. Same seed plus same inputs/settings reproduces the same generated dataset; changing a seed changes generated records, while changing source values changes dependent measures and controls.

## Outputs

The CLI and dashboard use the same pipeline. The generated files live in the ignored `output/` folder:

| Output | Business use |
|---|---|
| `management_report.xlsx` | Workbook for management review, with summary and analysis schedules |
| `run_summary.json` | Machine-readable run status, headline KPIs, quality/reconciliation counts and forecast evaluation |
| `monthly_kpis.csv` | Monthly revenue, gross margin, ARR proxy, EBITDA proxy and related KPIs |
| `budget_variance.csv` | Actual spend vs budget, favorable/unfavorable amounts and cost-center drivers |
| `reconciliation.csv` | Monthly invoice revenue vs revenue GL tie-out |
| `reconciliation_detail.csv` | Invoice-level pass/duplicate/missing-ledger evidence; may contain IDs |
| `data_quality.csv` | Rule-level findings, severity and scorecard |
| `mrr_bridge.csv` | Invoice-activity retention bridge and NRR/GRR proxies |
| `ar_aging.csv` | Open invoice balance by aging bucket and DSO proxy |
| `forecast.csv` | Six-month revenue estimate and residual interval |
| `anomalies.csv` | Statistical spend outlier flags for review |
| `pvm_bridge.csv` | Illustrative price/volume/mix driver decomposition |
| `finpulse.duckdb` | Local DuckDB analytics tables for inspection |

Forecasts are simple comparison models (naive last month and linear trend), selected using rolling one-step holdout MAPE. The residual interval is not a calibrated statistical guarantee. ARR, MRR, EBITDA, retention and DSO are explicitly proxies where the source extracts lack contracts, payment dates, or full cash/personnel detail. Definitions and limits: [docs/kpi_definitions.md](docs/kpi_definitions.md).

## Reproducible demo run: measured outcome

See [measured demo results](docs/measured_demo_results.md) for source row counts, schedule row counts, control findings, forecast evaluation, and scenario comparisons with interpretation.

The documented run used the seeded, generated dataset and the full pipeline. It completed with status **REVIEW** because the generator deliberately injects control exceptions for demonstration:

| Dataset / measure | Observed value |
|---|---:|
| Customers | 2,000 |
| Invoices | 71,684 |
| GL postings | 143,473 |
| Budget rows | 180 |
| Covered period | Jan 2023–Dec 2025 (36 months) |
| Revenue across the period | ₹1,874,090,838.98 |
| Latest month revenue (Dec 2025) | ₹53,594,922.65 |
| Latest ARR proxy | ₹643,139,071.80 |
| Latest gross margin | 76.03% |
| Latest EBITDA proxy | ₹10,347,208.57 |
| DQ score / failed rules | 95.5% / 1 (including 1 critical finding) |
| Reconciliation months with breaks | 2 |
| Spend anomaly flags | 8 |
| Forecast holdout MAPE: selected naive / trend | 0.4754% / 1.4516% |

The reconciliation detail contained 71,681 passing invoice rows, one duplicate invoice, and one invoice missing its revenue posting. The low holdout MAPE describes this particular synthetic series and evaluation window only; it is **not** a general accuracy rate, guarantee, or proof of performance on business data. The seeded exceptions should remain visible until investigated; `REVIEW` is the expected safe outcome for that demo.

A recorded what-if run changed demo assumptions to a 10% price uplift for six months, 20% higher latest-month marketing spend, and churn of three top-revenue matched customers. Compared with its same-seed baseline, latest revenue moved from ₹53,594,922.65 to ₹58,618,767.54 (**+₹5,023,844.89**); gross margin from 76.03% to 78.20% (**+2.17 percentage points**); and modeled EBITDA from ₹10,347,208.57 to ₹12,754,752.77 (**+₹2,407,544.20**). These are modelled scenario deltas in synthetic data—not realized or forecastable company benefits. They demonstrate how pricing, marketing spend, and churn assumptions flow through the report.

## Project map: file-by-file responsibilities

- `src/finpulse/__main__.py` — package entry point for `python -m finpulse`.
- `src/finpulse/pipeline.py` — orchestration: choose inputs, load DuckDB, invoke SQL/controls/analytics, and assemble run summary.
- `src/finpulse/config.py` — project paths and local configuration, including `.env` loading.
- `src/finpulse/generate_data.py` — reproducible synthetic customer, invoice, GL and budget inputs; seeded teaching exceptions.
- `src/finpulse/controls.py` — input checks, quality rules and invoice-to-revenue-ledger reconciliation.
- `src/finpulse/analytics.py` — retention bridge, AR aging, spend anomaly analysis, forecast comparison and PVM bridge.
- `src/finpulse/what_if.py` — synthetic-only scenario adjustments for pricing, marketing and churn.
- `src/finpulse/collections.py` — receivables and collection-oriented calculations.
- `src/finpulse/commentary.py` — deterministic commentary and numeric consistency checks.
- `src/finpulse/reporting.py` — CSV, Excel and JSON report generation.
- `src/finpulse/ask.py` — optional read-only, constrained SQL runner for analyst-authored queries.
- `dashboards/app.py` — Streamlit interface for uploads, local/demo runs, what-if comparisons, KPIs and exceptions.
- `sql/01_schema.sql` — DuckDB table definitions.
- `sql/02_kpis.sql` — monthly financial KPI query layer.
- `sql/03_variance.sql` — budget variance calculations.
- `docs/data_dictionary.md` — source file schema, grain and conventions.
- `docs/kpi_definitions.md` — metric formulas and caveats.
- `docs/architecture.md` — component and data-flow notes.
- `.env.example` — names/placeholders for optional local secrets; copy it to ignored `.env` and fill values there.
- `.gitignore` — excludes secrets, uploaded/generated finance inputs, reports, local databases, virtualenvs, caches and test artifacts.
- `.github/workflows/monthly_close.yml` — manually triggered **synthetic demo** report build; it is not connected to a real monthly close source.
- `pyproject.toml` / `requirements.txt` — install metadata and runtime dependencies.
- `LICENSE` — MIT license.

## Architecture

```mermaid
flowchart LR
  A[Seeded demo or four user CSVs] --> B[Input validation and controls]
  B --> C[DuckDB local warehouse]
  C --> D[SQL KPIs and budget variance]
  C --> E[Reconciliation and quality scorecard]
  D --> F[Forecast, retention, AR, PVM and anomaly analysis]
  E --> G[Run status and exception schedules]
  F --> H[CSV, Excel, JSON and Streamlit views]
  G --> H
```

## Public repository and privacy

The repo is designed to contain source code and documentation only. `.env`, `.env.*` (except the safe example template), raw/incoming CSV files, generated outputs, DuckDB files, logs, caches, test files and temporary scenario data are ignored. Verify before staging with `git status --ignored --short`; verify a sensitive candidate with `git check-ignore -v path`. Do not force-add ignored data or secrets. Keep real finance extracts private and use an organization-approved storage and access process.

## Further work for production use

A real close process needs a governed ERP/billing source connection, access control, encrypted storage, company-specific chart-of-accounts mapping, explicit contract and payment events, accounting policy decisions, monitoring, and review sign-off. Add those only against an authorized data source. In particular, true ARR/NRR/GRR, paid-date DSO, cash runway, and causal forecast accuracy require source facts not present in this demo.

## License

MIT; see [LICENSE](LICENSE).
