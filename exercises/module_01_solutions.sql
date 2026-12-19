-- 1. COUNT(DISTINCT ...) undoes the repetition. Alternatively aggregate
--    transactions per account in a CTE before joining.
SELECT c.segment,
       count(DISTINCT c.customer_id) AS customers,
       count(DISTINCT a.account_id)  AS accounts,
       coalesce(sum(t.amount) FILTER (WHERE t.direction = 'D'), 0) AS total_debits,
       coalesce(sum(t.amount) FILTER (WHERE t.direction = 'C'), 0) AS total_credits
FROM core.customers c
JOIN core.accounts a USING (customer_id)
LEFT JOIN core.transactions t
       ON t.account_id = a.account_id
      AND t.txn_date >= DATE '2026-10-01' AND t.txn_date < DATE '2026-11-01'
GROUP BY c.segment
ORDER BY c.segment;

-- 2. LEFT JOIN keeps quiet accounts; coalesce turns their missing total into 0.
WITH movement AS (
    SELECT account_id, txn_date,
           sum(CASE direction WHEN 'C' THEN amount ELSE -amount END) AS net
    FROM core.transactions
    GROUP BY account_id, txn_date
)
SELECT b.account_id, b.balance_date, b.opening_balance, coalesce(m.net, 0) AS net,
       b.closing_balance,
       b.closing_balance - (b.opening_balance + coalesce(m.net, 0)) AS difference
FROM core.daily_balances b
LEFT JOIN movement m ON m.account_id = b.account_id AND m.txn_date = b.balance_date
WHERE b.opening_balance + coalesce(m.net, 0) <> b.closing_balance;

-- 3. ROWS makes the frame explicit: everything up to and including this row.
WITH first_day AS (
    SELECT opening_balance FROM core.daily_balances
    WHERE account_id = 'ACC0000001' ORDER BY balance_date LIMIT 1
)
SELECT t.txn_date, t.txn_id, t.direction, t.amount,
       f.opening_balance
         + sum(CASE t.direction WHEN 'C' THEN t.amount ELSE -t.amount END)
           OVER (ORDER BY t.txn_date, t.txn_id ROWS UNBOUNDED PRECEDING) AS balance_after
FROM core.transactions t CROSS JOIN first_day f
WHERE t.account_id = 'ACC0000001'
ORDER BY t.txn_date, t.txn_id;

-- 4. A window function cannot appear in WHERE, hence the CTE.
WITH x AS (
    SELECT account_id, balance_date, opening_balance,
           lag(closing_balance) OVER (PARTITION BY account_id ORDER BY balance_date) AS previous_close
    FROM core.daily_balances
)
SELECT * FROM x WHERE opening_balance <> previous_close;

-- 5. txn_id breaks ties so the answer is the same on every run.
WITH ranked AS (
    SELECT t.*, row_number() OVER (PARTITION BY channel ORDER BY amount DESC, txn_id) AS rn
    FROM core.transactions t
    WHERE txn_date >= DATE '2026-11-01' AND txn_date < DATE '2026-12-01'
)
SELECT channel, rn, txn_id, amount FROM ranked WHERE rn <= 3 ORDER BY channel, rn;

-- 6. The date range lets the planner skip the October partition entirely.
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM core.transactions
WHERE account_id = 'ACC0000001'
  AND txn_date >= DATE '2026-11-01' AND txn_date < DATE '2026-12-01';

--    Wrapped in a function, the column can no longer be compared with the
--    partition bounds, so both partitions are read.
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM core.transactions
WHERE account_id = 'ACC0000001' AND to_char(txn_date, 'YYYY-MM') = '2026-11';
