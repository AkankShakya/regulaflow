-- Oracle version of module 1 (core and audit tables). Written for Oracle 23ai Free.
-- Run as the regulaflow user. Run it once: it does not drop existing objects.
--
-- Differences from Postgres worth knowing:
--   * An Oracle schema is a user, so prefixes replace the core/audit schemas.
--   * INTERVAL partitioning creates monthly partitions by itself.
--   * Unique indexes can be global, so txn_id alone can be the primary key.
--   * Oracle stores '' as NULL in VARCHAR2 columns.
WHENEVER SQLERROR EXIT FAILURE

CREATE TABLE core_customers (
    customer_id  VARCHAR2(20)  PRIMARY KEY,
    full_name    VARCHAR2(200) NOT NULL,
    segment      VARCHAR2(20)  NOT NULL CHECK (segment IN ('RETAIL', 'SME', 'CORPORATE')),
    kyc_status   VARCHAR2(20)  NOT NULL CHECK (kyc_status IN ('VERIFIED', 'PENDING')),
    onboarded_on DATE          NOT NULL
);

CREATE TABLE core_accounts (
    account_id   VARCHAR2(20) PRIMARY KEY,
    customer_id  VARCHAR2(20) NOT NULL REFERENCES core_customers,
    account_type VARCHAR2(20) NOT NULL CHECK (account_type IN ('SAVINGS', 'CURRENT')),
    currency     CHAR(3)      NOT NULL CHECK (currency = 'INR'),
    opened_on    DATE         NOT NULL
);
CREATE INDEX accounts_customer_idx ON core_accounts (customer_id);

CREATE TABLE core_transactions (
    txn_id     VARCHAR2(30) PRIMARY KEY,
    account_id VARCHAR2(20) NOT NULL REFERENCES core_accounts,
    txn_date   DATE         NOT NULL CHECK (txn_date = TRUNC(txn_date)),
    direction  CHAR(1)      NOT NULL CHECK (direction IN ('D', 'C')),
    amount     NUMBER(18,2) NOT NULL CHECK (amount > 0),
    currency   CHAR(3)      NOT NULL CHECK (currency = 'INR'),
    channel    VARCHAR2(10) NOT NULL CHECK (channel IN ('UPI', 'NEFT', 'CARD', 'ATM', 'BRANCH'))
)
PARTITION BY RANGE (txn_date) INTERVAL (NUMTOYMINTERVAL(1, 'MONTH'))
(PARTITION p_initial VALUES LESS THAN (DATE '2026-01-01'));

CREATE INDEX transactions_account_date_idx ON core_transactions (account_id, txn_date) LOCAL;

CREATE TABLE core_daily_balances (
    account_id      VARCHAR2(20) NOT NULL REFERENCES core_accounts,
    balance_date    DATE         NOT NULL,
    opening_balance NUMBER(18,2) NOT NULL,
    closing_balance NUMBER(18,2) NOT NULL,
    PRIMARY KEY (account_id, balance_date)
);

CREATE TABLE audit_change_log (
    change_id  NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name VARCHAR2(128) NOT NULL,
    operation  VARCHAR2(10)  NOT NULL,
    old_row    CLOB CHECK (old_row IS JSON),
    new_row    CLOB CHECK (new_row IS JSON),
    changed_by VARCHAR2(128) DEFAULT SYS_CONTEXT('USERENV', 'SESSION_USER') NOT NULL,
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL
);

-- PL/SQL has no to_jsonb(OLD): each audited table lists its own columns.
CREATE OR REPLACE TRIGGER accounts_audit
AFTER UPDATE OR DELETE ON core_accounts
FOR EACH ROW
BEGIN
    IF UPDATING THEN
        INSERT INTO audit_change_log (table_name, operation, old_row, new_row)
        VALUES ('core_accounts', 'UPDATE',
            JSON_OBJECT('account_id' VALUE :OLD.account_id, 'customer_id' VALUE :OLD.customer_id,
                        'account_type' VALUE :OLD.account_type, 'currency' VALUE :OLD.currency,
                        'opened_on' VALUE :OLD.opened_on),
            JSON_OBJECT('account_id' VALUE :NEW.account_id, 'customer_id' VALUE :NEW.customer_id,
                        'account_type' VALUE :NEW.account_type, 'currency' VALUE :NEW.currency,
                        'opened_on' VALUE :NEW.opened_on));
    ELSE
        INSERT INTO audit_change_log (table_name, operation, old_row)
        VALUES ('core_accounts', 'DELETE',
            JSON_OBJECT('account_id' VALUE :OLD.account_id, 'customer_id' VALUE :OLD.customer_id,
                        'account_type' VALUE :OLD.account_type, 'currency' VALUE :OLD.currency,
                        'opened_on' VALUE :OLD.opened_on));
    END IF;
END;
/
SHOW ERRORS

CREATE OR REPLACE TRIGGER customers_audit
AFTER UPDATE OR DELETE ON core_customers
FOR EACH ROW
BEGIN
    IF UPDATING THEN
        INSERT INTO audit_change_log (table_name, operation, old_row, new_row)
        VALUES ('core_customers', 'UPDATE',
            JSON_OBJECT('customer_id' VALUE :OLD.customer_id, 'full_name' VALUE :OLD.full_name,
                        'segment' VALUE :OLD.segment, 'kyc_status' VALUE :OLD.kyc_status,
                        'onboarded_on' VALUE :OLD.onboarded_on),
            JSON_OBJECT('customer_id' VALUE :NEW.customer_id, 'full_name' VALUE :NEW.full_name,
                        'segment' VALUE :NEW.segment, 'kyc_status' VALUE :NEW.kyc_status,
                        'onboarded_on' VALUE :NEW.onboarded_on));
    ELSE
        INSERT INTO audit_change_log (table_name, operation, old_row)
        VALUES ('core_customers', 'DELETE',
            JSON_OBJECT('customer_id' VALUE :OLD.customer_id, 'full_name' VALUE :OLD.full_name,
                        'segment' VALUE :OLD.segment, 'kyc_status' VALUE :OLD.kyc_status,
                        'onboarded_on' VALUE :OLD.onboarded_on));
    END IF;
END;
/
SHOW ERRORS

CREATE OR REPLACE TRIGGER transactions_append_only
BEFORE UPDATE OR DELETE ON core_transactions
BEGIN
    RAISE_APPLICATION_ERROR(-20001, 'core_transactions is append-only');
END;
/
SHOW ERRORS

CREATE OR REPLACE TRIGGER change_log_append_only
BEFORE UPDATE OR DELETE ON audit_change_log
BEGIN
    RAISE_APPLICATION_ERROR(-20001, 'audit_change_log is append-only');
END;
/
SHOW ERRORS
