-- AUDIT: who changed reference data, when, and from what to what.
CREATE SCHEMA audit;

CREATE TABLE audit.change_log (
    change_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name text NOT NULL,
    operation  text NOT NULL,
    old_row    jsonb,
    new_row    jsonb,
    changed_by text NOT NULL DEFAULT session_user,
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE FUNCTION audit.log_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit.change_log (table_name, operation, old_row, new_row)
    VALUES (
        TG_TABLE_SCHEMA || '.' || TG_TABLE_NAME,
        TG_OP,
        to_jsonb(OLD),
        CASE WHEN TG_OP = 'UPDATE' THEN to_jsonb(NEW) END
    );
    RETURN NULL;  -- the return value of an AFTER trigger is ignored
END $$;

-- Inserts are not logged: the row itself is the evidence.
CREATE TRIGGER customers_audit AFTER UPDATE OR DELETE ON core.customers
    FOR EACH ROW EXECUTE FUNCTION audit.log_change();
CREATE TRIGGER accounts_audit AFTER UPDATE OR DELETE ON core.accounts
    FOR EACH ROW EXECUTE FUNCTION audit.log_change();

-- A posted transaction is corrected by posting a reversal, never by editing it.
-- This stops accidents. It does not stop a table owner, who can disable it.
CREATE FUNCTION audit.block_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '%.% is append-only: % is not allowed',
        TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP;
END $$;

CREATE TRIGGER transactions_append_only BEFORE UPDATE OR DELETE ON core.transactions
    FOR EACH ROW EXECUTE FUNCTION audit.block_change();
CREATE TRIGGER change_log_append_only BEFORE UPDATE OR DELETE ON audit.change_log
    FOR EACH ROW EXECUTE FUNCTION audit.block_change();
