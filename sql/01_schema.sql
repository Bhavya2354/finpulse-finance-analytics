CREATE TABLE IF NOT EXISTS customers (
  customer_id VARCHAR PRIMARY KEY, customer_name VARCHAR, segment VARCHAR,
  region VARCHAR, plan VARCHAR, start_date DATE
);
CREATE TABLE IF NOT EXISTS invoices (
  invoice_id VARCHAR, customer_id VARCHAR, invoice_date DATE, due_date DATE,
  amount_inr DOUBLE, currency VARCHAR, status VARCHAR, segment VARCHAR, plan VARCHAR
);
CREATE TABLE IF NOT EXISTS general_ledger (
  journal_id VARCHAR, posting_date DATE, account VARCHAR, cost_center VARCHAR,
  customer_id VARCHAR, invoice_id VARCHAR, amount_inr DOUBLE, currency VARCHAR
);
CREATE TABLE IF NOT EXISTS budgets (
  month DATE, account VARCHAR, cost_center VARCHAR, budget_inr DOUBLE, currency VARCHAR
);
