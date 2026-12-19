-- CORE: typed, constrained data that reports are allowed to use.
CREATE SCHEMA core;

CREATE TABLE core.customers (
    customer_id  text PRIMARY KEY,
    full_name    text NOT NULL,
    segment      text NOT NULL CHECK (segment IN ('RETAIL', 'SME', 'CORPORATE')),
    kyc_status   text NOT NULL CHECK (kyc_status IN ('VERIFIED', 'PENDING')),
    onboarded_on date NOT NULL
);

CREATE TABLE core.accounts (
    account_id   text PRIMARY KEY,
    customer_id  text NOT NULL REFERENCES core.customers,
    account_type text NOT NULL CHECK (account_type IN ('SAVINGS', 'CURRENT')),
    currency     char(3) NOT NULL CHECK (currency = 'INR'),
    opened_on    date NOT NULL
);
-- Postgres does not index foreign key columns for you.
CREATE INDEX accounts_customer_idx ON core.accounts (customer_id);

-- Amounts are always positive; direction carries the sign.
-- The primary key must include txn_date because Postgres only enforces
-- uniqueness inside a partition. The same txn_id on two dates is therefore
-- NOT blocked here: the data quality checks have to catch it.
CREATE TABLE core.transactions (
    txn_id     text NOT NULL,
    account_id text NOT NULL REFERENCES core.accounts,
    txn_date   date NOT NULL,
    direction  char(1) NOT NULL CHECK (direction IN ('D', 'C')),
    amount     numeric(18,2) NOT NULL CHECK (amount > 0),
    currency   char(3) NOT NULL CHECK (currency = 'INR'),
    channel    text NOT NULL CHECK (channel IN ('UPI', 'NEFT', 'CARD', 'ATM', 'BRANCH')),
    PRIMARY KEY (txn_id, txn_date)
) PARTITION BY RANGE (txn_date);

CREATE INDEX transactions_account_date_idx ON core.transactions (account_id, txn_date);

CREATE TABLE core.daily_balances (
    account_id      text NOT NULL REFERENCES core.accounts,
    balance_date    date NOT NULL,
    opening_balance numeric(18,2) NOT NULL,
    closing_balance numeric(18,2) NOT NULL,
    PRIMARY KEY (account_id, balance_date)
);

-- Create any missing monthly partitions covering [p_from, p_to].
-- Safe to call repeatedly. Returns how many partitions it created.
CREATE FUNCTION core.ensure_month_partitions(p_from date, p_to date)
RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_month   date := date_trunc('month', p_from)::date;
    v_name    text;
    v_created integer := 0;
BEGIN
    IF p_from IS NULL OR p_to IS NULL OR p_from > p_to THEN
        RAISE EXCEPTION 'invalid date range: % to %', p_from, p_to;
    END IF;

    WHILE v_month <= p_to LOOP
        v_name := 'transactions_' || to_char(v_month, 'YYYY_MM');
        IF to_regclass('core.' || v_name) IS NULL THEN
            EXECUTE format(
                'CREATE TABLE core.%I PARTITION OF core.transactions FOR VALUES FROM (%L) TO (%L)',
                v_name, v_month, (v_month + interval '1 month')::date);
            v_created := v_created + 1;
        END IF;
        v_month := (v_month + interval '1 month')::date;
    END LOOP;
    RETURN v_created;
END $$;
