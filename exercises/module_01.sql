-- Module 1 exercises. Load the clean dataset first (see the README).
-- Write each query yourself before opening module_01_solutions.sql.

-- 1. JOIN + GROUP BY
--    Per customer segment: number of customers, number of accounts, total debits
--    and total credits for October 2026. Watch out: joining customers to
--    transactions repeats each customer many times.

-- 2. CTE + LEFT JOIN: reconciliation
--    For every account and day, check opening + credits - debits = closing.
--    Return only the rows that do not match. On clean data: zero rows.
--    Accounts with no transactions that day must still be checked.

-- 3. WINDOW FUNCTION: running balance
--    For ACC0000001, list its transactions in order with the balance after each.
--    Start from the opening balance on its first day. Order by txn_date, txn_id.

-- 4. LAG: continuity
--    Find any account whose opening balance differs from the previous day's
--    closing balance. On clean data: zero rows.

-- 5. ROW_NUMBER: top N per group
--    The 3 largest transactions in each channel for November 2026.

-- 6. EXPLAIN
--    Run EXPLAIN (ANALYZE, BUFFERS) on: all November transactions for ACC0000001.
--    Which partitions are read? Which index is used? Then filter with
--    to_char(txn_date, 'YYYY-MM') = '2026-11' instead. What changed, and why?
