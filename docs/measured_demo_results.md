# Measured demo results and interpretation

This page records the values in the saved FinPulse run output and scenario artifacts. The company and all records are **synthetic**. These figures show what the project produced on its demo inputs; they do not describe an actual company, audited close, or realized business outcome.

## Dataset used

The saved main run uses generated data for **Nimbus Cloud Pvt Ltd (synthetic)** over **January 2023 through December 2025** (36 monthly periods).

| Source file / business entity | Rows used | Row meaning |
|---|---:|---|
| `customers.csv` | 2,000 | Customer master records |
| `invoices.csv` | 71,684 | Customer invoices, including the intentionally planted duplicate |
| `gl.csv` | 143,473 | Revenue, cost-of-revenue, and operating ledger postings |
| `budget.csv` | 180 | Monthly budget entries by account/cost center |
| **Total source rows** | **217,337** | Sum of all four input files; rows have different grains, so this is not a count of unique business transactions |

The generator creates recurring monthly invoice activity and ledger entries using a fixed seed. The demo deliberately includes a duplicate invoice, a missing revenue ledger posting, and an overspend condition. These planted exceptions make it possible to see whether the controls and management reports expose issues. The generated CSV data are local and ignored by Git; they are not published in the repository.

## Headline result from the saved run

| Metric | Recorded result | How to interpret it |
|---|---:|---|
| Period revenue, Jan 2023–Dec 2025 | ₹1,874,090,838.98 | Sum of monthly invoice-based revenue in the run |
| Latest month | December 2025 | Last month in the saved source period |
| Latest-month revenue | ₹53,594,922.65 | Invoice revenue for December 2025 |
| Latest ARR proxy | ₹643,139,071.80 | Monthly revenue annualized by the project; not contract ARR |
| Latest gross margin | 76.03% | Gross-profit proxy divided by revenue, based on ledger cost of revenue |
| Latest EBITDA proxy | ₹10,347,208.57 | Modeled operating result using the project’s ledger expense mapping; not audited EBITDA |
| Latest new MRR proxy | ₹195,530.18 | New invoice-activity proxy in the latest retention bridge period |
| Latest NRR proxy | 98.63% | Invoice-activity retention proxy, not contract-based NRR |
| Latest GRR proxy | 94.30% | Invoice-activity retention proxy, not contract-based GRR |
| Open accounts receivable | ₹143,378,569.88 | Open invoice amount under the demo’s invoice status and due-date rules |
| DSO proxy | 80.26 days | Project proxy; no actual payment dates are present in the inputs |

The term **proxy** is intentional. The four source files do not provide subscription contract events, payment receipts, or a complete cash ledger, so measures that require those facts cannot be calculated as authoritative company KPIs.

## Control and exception results

| Control measure | Recorded result |
|---|---:|
| Run status | `REVIEW` |
| Data-quality rules | 22 evaluated; 1 failed |
| Data-quality score | 95.5% |
| Critical failed rules | 1 |
| Reconciliation months with breaks | 2 |
| Invoice-level reconciliation detail | 71,681 `PASS`; 1 `DUPLICATE_INVOICE`; 1 `MISSING_GL` |
| Spend anomaly flags | 8 of 108 monthly cost-center observations |

`REVIEW` is the expected safe status for the seeded demo because known exceptions are intentionally present. The output points an analyst to the relevant schedules instead of silently treating those records as clean. A score of 95.5% is a count-based rule score, not a statement that 95.5% of the underlying finance data is correct.

The detailed reconciliation CSV contains 71,683 rows: it has one row per source invoice row except that the duplicate behavior and matching logic determine exception classification. It should be used to inspect the invoice-level evidence, not interpreted as a unique-invoice count.

## Forecast evaluation: what “accuracy” means here

FinPulse compares a last-month-naive model with a linear-trend model. It evaluates both using rolling one-step holdout errors across the final **six historical months**, then chooses the model with the lower Mean Absolute Percentage Error (MAPE).

| Forecast model | Six-month holdout MAPE |
|---|---:|
| Last-month-naive model (selected) | **0.4754%** |
| Linear-trend model | **1.4516%** |

MAPE is calculated as the average absolute forecast error divided by the actual value, expressed as a percentage. A lower number means smaller average percentage error on this specific six-month historical holdout. In this run the naive model won because the demo revenue series was easier to predict by carrying forward the last month than by extrapolating its trend.

This is **not a general accuracy rate**. It does not establish expected performance on another time period, another dataset, or a real company. Six observations are a small evaluation window, the generator’s pattern is controlled, and the models are intentionally simple. The six-month forecast in `forecast.csv` should be treated as a planning indicator and reviewed against company history before use. Its approximate error band is not a calibrated prediction interval.

## Output schedule sizes

These are data rows in the saved output CSVs, excluding header rows:

| Output file | Data rows | What the rows represent |
|---|---:|---|
| `monthly_kpis.csv` | 36 | One monthly KPI row per source month |
| `budget_variance.csv` | 180 | Actual-versus-budget dimensions in the saved run |
| `data_quality.csv` | 22 | One row per evaluated quality rule |
| `reconciliation.csv` | 36 | One monthly invoice-to-ledger reconciliation row |
| `reconciliation_detail.csv` | 71,683 | Invoice-level reconciliation evidence |
| `mrr_bridge.csv` | 35 | Monthly activity bridge rows after the initial comparison period |
| `ar_aging.csv` | 6 | Receivable aging schedule rows |
| `forecast.csv` | 6 | One row per forecast month |
| `anomalies.csv` | 108 | Monthly cost-center spending observations evaluated for outliers |
| `pvm_bridge.csv` | 324 | Price/volume/mix decomposition rows for the dimensions in the saved run |

The Excel workbook presents the same kinds of summary and analysis schedules for management review. CSVs are useful for further analysis; `run_summary.json` is the compact machine-readable run result; DuckDB holds the local analytical tables.

## Scenario changes and observed outputs

The saved scenario lab includes runs against a matched synthetic baseline. These examples demonstrate that changing inputs changes the associated result. They are not measurements of actual business impact.

### Individual scenario examples

| Scenario run | Latest revenue | Latest gross margin | Latest EBITDA proxy | Other observed effect |
|---|---:|---:|---:|---|
| Baseline | ₹53,594,922.65 | 76.03% | ₹10,347,208.57 | 2 broken reconciliation months |
| Duplicate invoice | ₹53,594,922.65 | 76.03% | ₹10,347,208.57 | Broken reconciliation months increased to 3 |
| Missing revenue posting | ₹53,594,922.65 | 76.03% | ₹10,347,208.57 | Broken reconciliation months increased to 3 |
| Price uplift | ₹58,954,415.37 | 78.21% | ₹15,706,701.29 | Revenue and modeled margin increased in this scenario |
| Marketing overspend | ₹53,594,922.65 | 76.03% | ₹3,629,776.10 | Modeled EBITDA decreased as expense increased |
| Large-customer churn | ₹52,621,454.17 | 76.03% | ₹9,607,415.29 | Revenue and modeled EBITDA decreased |

These scenario runs are not all the same assumption package as the combined what-if below. They are separate examples saved in the local scenario lab.

### Combined what-if comparison

A separate what-if run applied a 10% price uplift to the recent six months, a 20% increase in latest-month marketing spend, and churn of three top-revenue matched customers. Compared with that run’s same-seed baseline:

| Metric | Baseline | Adjusted scenario | Change |
|---|---:|---:|---:|
| Latest revenue | ₹53,594,922.65 | ₹58,618,767.54 | **+₹5,023,844.89** |
| Gross margin | 76.03% | 78.20% | **+2.17 percentage points** |
| Modeled EBITDA | ₹10,347,208.57 | ₹12,754,752.77 | **+₹2,407,544.20** |

These are outputs of synthetic assumptions and the project’s modeled relationships. They are **not** realized savings, causal findings, or a prediction that a real price change would produce that result. A real business decision would need its own pricing, churn, cost, and customer evidence.

## Where the results are generated

- `src/finpulse/generate_data.py` creates the synthetic input records.
- `src/finpulse/pipeline.py` coordinates validation, loading, controls, calculations, and exports.
- `sql/02_kpis.sql` calculates monthly KPIs; `sql/03_variance.sql` calculates actual-versus-budget results.
- `src/finpulse/controls.py` produces data-quality and reconciliation results.
- `src/finpulse/analytics.py` creates the forecast, retention bridge, anomaly analysis, and PVM bridge.
- `src/finpulse/what_if.py` applies demo-only price, marketing, and churn assumptions.
- `src/finpulse/reporting.py` writes the summary and report schedules.

The report files live under `output/`, which is deliberately excluded from Git along with all finance input CSVs and the DuckDB database. The repository therefore documents how to reproduce the demo without publishing its generated records or reports.
