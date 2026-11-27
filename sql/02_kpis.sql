WITH calendar AS (
  SELECT DISTINCT date_trunc('month', month)::DATE AS month
  FROM budgets
), revenue AS (
  SELECT date_trunc('month', posting_date)::DATE AS month,
         SUM(amount_inr) AS revenue_inr
  FROM general_ledger
  WHERE account = 'Revenue'
  GROUP BY 1
), expense AS (
  SELECT date_trunc('month', posting_date)::DATE AS month,
         SUM(-amount_inr) AS expense_inr,
         SUM(CASE WHEN account = 'Cost of Revenue' THEN -amount_inr ELSE 0 END) AS cogs_inr
  FROM general_ledger
  WHERE account <> 'Revenue'
  GROUP BY 1
), invoice_metrics AS (
  SELECT date_trunc('month', invoice_date)::DATE AS month,
         COUNT(DISTINCT customer_id) AS active_customers,
         SUM(amount_inr) / NULLIF(COUNT(DISTINCT customer_id), 0) AS arpa_inr
  FROM invoices
  GROUP BY 1
), monthly AS (
  SELECT c.month,
         COALESCE(r.revenue_inr, 0) AS revenue_inr,
         COALESCE(e.expense_inr, 0) AS expense_inr,
         COALESCE(e.cogs_inr, 0) AS cogs_inr,
         COALESCE(i.active_customers, 0) AS active_customers,
         i.arpa_inr
  FROM calendar c
  LEFT JOIN revenue r USING (month)
  LEFT JOIN expense e USING (month)
  LEFT JOIN invoice_metrics i USING (month)
)
SELECT month, revenue_inr,
       revenue_inr * 12 AS arr_proxy_inr,
       active_customers, arpa_inr,
       revenue_inr - cogs_inr AS gross_profit_inr,
       100 * (revenue_inr - cogs_inr) / NULLIF(revenue_inr, 0) AS gross_margin_pct,
       revenue_inr - expense_inr AS ebitda_proxy_inr,
       revenue_inr - LAG(revenue_inr) OVER (ORDER BY month) AS revenue_mom_change_inr,
       100 * (revenue_inr / NULLIF(LAG(revenue_inr) OVER (ORDER BY month), 0) - 1) AS revenue_mom_pct
FROM monthly
ORDER BY month;
