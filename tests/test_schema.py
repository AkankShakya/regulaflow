from datetime import date

import psycopg
import pytest
from psycopg import errors

from regulaflow import db
from regulaflow.generate import generate

INSERT = """INSERT INTO core.transactions VALUES
            (%(id)s, %(acct)s, %(day)s, %(dir)s, %(amt)s, 'INR', 'UPI')"""
GOOD = {"id": "T1", "acct": "A1", "day": "2026-10-05", "dir": "D", "amt": "10.00"}


@pytest.fixture
def one_account(conn):
    conn.execute("INSERT INTO core.customers VALUES ('C1', 'Test', 'RETAIL', 'PENDING', '2020-01-01')")
    conn.execute("INSERT INTO core.accounts VALUES ('A1', 'C1', 'SAVINGS', 'INR', '2020-01-01')")
    conn.execute("SELECT core.ensure_month_partitions('2026-10-01', '2026-11-30')")
    conn.execute(INSERT, GOOD)
    return conn


@pytest.mark.parametrize("change, error", [
    ({}, errors.UniqueViolation),
    ({"id": "T2", "acct": "NOPE"}, errors.ForeignKeyViolation),
    ({"id": "T2", "amt": "0"}, errors.CheckViolation),
    ({"id": "T2", "amt": "-5"}, errors.CheckViolation),
    ({"id": "T2", "dir": "X"}, errors.CheckViolation),
    ({"id": "T2", "day": "2027-01-01"}, errors.CheckViolation),  # no partition for that month
])
def test_bad_transactions_are_rejected(one_account, change, error):
    with pytest.raises(error):
        one_account.execute(INSERT, GOOD | change)


def test_same_txn_id_on_another_date_is_not_blocked(one_account):
    """Documents a known limit of partitioned primary keys. Module 3 must check for this."""
    one_account.execute(INSERT, GOOD | {"day": "2026-11-05"})
    assert one_account.execute("SELECT count(*) FROM core.transactions").fetchone()[0] == 2


def test_partition_function_is_repeatable_and_handles_year_end(conn):
    call = "SELECT core.ensure_month_partitions('2026-11-15', '2027-01-01')"
    assert conn.execute(call).fetchone()[0] == 3
    assert conn.execute(call).fetchone()[0] == 0


@pytest.mark.parametrize("sql", [
    "UPDATE core.transactions SET amount = 1",
    "DELETE FROM core.transactions",
])
def test_transactions_are_append_only(one_account, sql):
    with pytest.raises(errors.RaiseException, match="append-only"):
        one_account.execute(sql)


def test_reference_changes_are_audited(one_account):
    one_account.execute("UPDATE core.customers SET kyc_status = 'VERIFIED'")
    row = one_account.execute(
        "SELECT table_name, operation, old_row->>'kyc_status', new_row->>'kyc_status' FROM audit.change_log"
    ).fetchall()
    assert row == [("core.customers", "UPDATE", "PENDING", "VERIFIED")]


def test_seed_demo_loads_clean_data_twice(conn, tmp_path):
    generate(tmp_path / "d", date(2026, 10, 30), 4, 20, 100, 0.0, 1)
    for _ in range(2):
        db.seed_demo(conn, tmp_path / "d")
        assert conn.execute("SELECT count(*) FROM core.transactions").fetchone()[0] == 400


def test_seed_demo_with_dirty_data_changes_nothing(conn, tmp_path):
    generate(tmp_path / "clean", date(2026, 10, 1), 2, 20, 100, 0.0, 1)
    generate(tmp_path / "dirty", date(2026, 10, 1), 2, 20, 100, 0.2, 1)
    db.seed_demo(conn, tmp_path / "clean")
    with pytest.raises(psycopg.Error):
        db.seed_demo(conn, tmp_path / "dirty")
    assert conn.execute("SELECT count(*) FROM core.transactions").fetchone()[0] == 200
