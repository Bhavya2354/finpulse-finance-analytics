# KPI definitions

Amounts are INR. SQL source is in `sql/02_kpis.sql` and `sql/03_variance.sql`.

| KPI | Formula | Source / caveat |
|---|---|---|
| Revenue | Sum of positive GL postings where account is Revenue, by posting month | `general_ledger`; one planted posting is missing |
| MRR proxy | Revenue recognized in the month | Invoices are monthly recurring-like; this is not contract MRR |
| ARR proxy | Monthly revenue × 12 | Annualized invoice proxy; not a contracted ARR bridge |
| NRR / GRR proxy | Compare current invoices for prior-month customers; separate expansion, contraction, and missing-customer churn | Invoice behavior proxy; not contract-cohort retention |
| ARPA proxy | Invoice amount / distinct invoiced customers for month | Duplicate invoice contributes to amount, not distinct customer count |
| Gross profit | Revenue − Cost of Revenue expense | Expense sign is reversed from GL before aggregation |
| Gross margin % | Gross profit / revenue × 100 | Null when revenue is zero |
| EBITDA proxy | Revenue − all modeled expenses | No tax, interest, depreciation, or amortization accounts exist |
| MoM change | Current monthly revenue − prior monthly revenue | SQL `LAG`; first month has no prior comparison |
| Budget variance | Actual − budget | Revenue: positive is favourable; expense: negative is favourable |
| Invoice-to-GL difference | Invoice amount − revenue GL amount by month | Expected zero within INR 1 tolerance; duplicate/missing posting are seeded |
| AR aging | Sum open/overdue invoice amounts by due-date aging bucket at latest invoice-month end | Uses invoice status; no cash receipt ledger |
| DSO proxy | Open AR / latest monthly GL revenue × 30 | Directional proxy only; paid dates and credit-sales terms are absent |
| Price/volume/mix bridge | Prior-period rate/volume decomposition by plan and segment | Illustrative attribution; customer count used as volume |
| Spend anomaly | Current monthly spend vs prior rolling 12-month mean/std dev | Flags absolute z-score ≥2 after at least six prior observations |
| Revenue forecast | Select lower-error linear trend or flat-last-month forecast using rolling one-step MAPE; show approximate 95% error band | Planning indicator only; interval is not calibrated and must be re-evaluated on company data |

NRR, GRR, CAC, payback, DSO, AR aging, burn/runway, and contract ARR are intentionally not reported because the source model does not contain sufficient contract, acquisition, payment, or cash data.
