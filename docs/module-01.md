# Module 1: schema and synthetic data

Read the files in this order: `sql/postgres/01_raw.sql`, `02_core.sql`,
`03_audit.sql` (under `src/regulaflow/`), then `generate.py`, then `db.py`.

## The ideas

**Raw and core are separate.** Raw stores what the file said, as text, with the
file name and row number. Core stores only typed, valid rows. If raw had
constraints, one bad row would be refused and you would lose the evidence.

**Money is never a float.** `0.1 + 0.2` is not `0.3` in floating point. The
database uses `numeric(18,2)`; the generator counts whole paise as integers.

**Transactions are partitioned by month.** A November report reads only the
November partition. The cost: Postgres can only enforce uniqueness inside a
partition, so the key is `(txn_id, txn_date)` and the same ID on two dates gets
through. `test_same_txn_id_on_another_date_is_not_blocked` records that gap.
Oracle can keep `txn_id` unique with a global index, but dropping a partition
then means maintaining that index.

**Posted transactions are append-only.** Mistakes are fixed with a reversing
entry. A trigger blocks updates and deletes, and other triggers log changes to
customers and accounts. A table owner can still disable triggers, so a real bank
also restricts who owns the tables.

**The defects have an answer key.** `defects.csv` lists every injected error, so
in module 3 you can measure what share your checks catch.

## Constraints are not enough

Generate a dirty set and try to load it:

```bash
python -m regulaflow.generate --out data/dirty --defect-rate 0.01
python -m regulaflow.db seed-demo data/dirty
```

It fails on the first bad row and loads nothing. Before reading on, decide which
of the six defect types in `defects.csv` a database constraint can catch.

<details><summary>Answer</summary>

Caught: duplicates on the same date, unknown accounts, invalid amounts, invalid
dates. Not caught: **missing transactions** and **wrong balances**. Every row
present is valid on its own. You only see the problem by comparing rows with the
control totals, or balances with transactions. That comparison is reconciliation.

</details>

## Exercises

1. Do the six queries in `exercises/module_01.sql`, then compare with the solutions.
2. Post a reversal for one transaction. Which columns change, and what is missing
   from the table if you want to link it to the original?
3. Update a customer's `kyc_status`, then find the change in `audit.change_log`.
4. Add a `LOAN` account type. Which files change? Add a test for it.

## Questions an interviewer may ask

- Why land everything as text first?
- Why does the primary key include `txn_date`, and what does that fail to prevent?
- Why did wrapping `txn_date` in `to_char()` read more partitions?
- `ROWS` or `RANGE` in a running balance: when do they give different results?
- Your balances reconcile. Does that prove no transaction is missing?
- Why a trigger for the audit log, and what can it not protect against?
