WITH actuals AS (
  SELECT date_trunc('month', posting_date)::DATE AS month, account, cost_center,
         SUM(CASE WHEN account = 'Revenue' THEN amount_inr ELSE -amount_inr END) AS actual_inr
  FROM general_ledger GROUP BY 1, 2, 3
)
SELECT b.month, b.account, b.cost_center, b.budget_inr,
       COALESCE(a.actual_inr, 0) AS actual_inr,
       COALESCE(a.actual_inr, 0) - b.budget_inr AS variance_inr,
       100 * (COALESCE(a.actual_inr, 0) - b.budget_inr) / NULLIF(b.budget_inr, 0) AS variance_pct,
       CASE WHEN b.account = 'Revenue'
            THEN CASE WHEN COALESCE(a.actual_inr, 0) >= b.budget_inr THEN 'Favourable' ELSE 'Unfavourable' END
            ELSE CASE WHEN COALESCE(a.actual_inr, 0) <= b.budget_inr THEN 'Favourable' ELSE 'Unfavourable' END
       END AS status
FROM budgets b LEFT JOIN actuals a
  ON a.month = b.month AND a.account = b.account AND a.cost_center = b.cost_center
ORDER BY b.month, b.account;
