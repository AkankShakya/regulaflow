-- RAW: an exact copy of what each source file said.
-- Every business column is TEXT and nothing is constrained, so a bad row can
-- still land and be inspected. Rejecting it is a later, recorded decision.
CREATE SCHEMA raw;

CREATE TABLE raw.customers (
    customer_id text, full_name text, segment text, kyc_status text, onboarded_on text,
    source_file text NOT NULL,
    source_row  integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE raw.accounts (
    account_id text, customer_id text, account_type text, currency text, opened_on text,
    source_file text NOT NULL,
    source_row  integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE raw.transactions (
    txn_id text, account_id text, txn_date text, direction text, amount text,
    currency text, channel text,
    source_file text NOT NULL,
    source_row  integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE raw.daily_balances (
    account_id text, balance_date text, opening_balance text, closing_balance text,
    source_file text NOT NULL,
    source_row  integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

-- One row per day from the source system: what it says it sent us.
CREATE TABLE raw.control_totals (
    business_date text, txn_count text, total_debits text, total_credits text,
    source_file text NOT NULL,
    source_row  integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);
