# Data dictionary

All data is generated locally by `src/finpulse/generate_data.py`; it is fictional and denominated in INR. The default scale is 2,000 customers over January 2023 through December 2025, producing more than 100,000 ledger postings. Re-run with the same seed and settings to reproduce the same extracts. For supplied data, use ISO dates (`YYYY-MM-DD`) and numeric amounts; the loader also accepts comma-separated INR amounts and parenthesized negatives.

| File/table | Grain | Main fields |
|---|---|---|
| `customers.csv` / `customers` | One row per customer | `customer_id`, segment, region, plan, start date |
| `invoices.csv` / `invoices` | One invoice per active customer-month, plus injected duplicate | `invoice_id`, customer, invoice and due dates, amount, currency, status, segment, plan |
| `gl.csv` / `general_ledger` | One journal posting; revenue and cost of revenue at invoice grain, other expenses monthly/account | journal, posting date, account, cost center, optional customer/invoice, signed amount |
| `budget.csv` / `budgets` | One account/cost center/month | month, account, cost center, budget amount |

## Sign and story conventions

- Invoice `amount_inr` is positive. Ledger revenue is positive; expense postings, including invoice-grain cost of revenue, are negative. Budget values are positive.
- INR is the only supported currency in this demonstration.
- A modest price uplift begins July 2024; churn probability increases at the same point.
- A duplicate invoice is intentionally appended, one revenue invoice is intentionally omitted from the GL, and one month of Sales & Marketing actual spend is intentionally elevated against a reduced budget.
- Customer activity is simulated through monthly invoice presence. There is no explicit contract event, payment history, employee roster, or cash ledger.

The planted findings are teaching fixtures, not accidental data defects. They demonstrate that control rules can find seeded issues in a repeatable run. The dashboard's what-if controls adjust only the generated demo input: price uplift changes invoices and revenue GL together for the latest six months, marketing uplift raises latest-month expense postings without changing budget, and churn removes the highest-revenue matched customers' invoices/revenue/cost postings for the latest six months.
