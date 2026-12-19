"""Create the database objects, and load a clean dataset to practise on."""

import argparse
import os
import sys
from importlib.resources import files
from pathlib import Path

import psycopg

DEFAULT_DSN = "postgresql://regulaflow:regulaflow@localhost:5432/regulaflow"


def connect(dsn: str | None = None) -> psycopg.Connection:
    return psycopg.connect(dsn or os.environ.get("REGULAFLOW_DSN", DEFAULT_DSN))


def reset(conn: psycopg.Connection) -> None:
    """Drop and recreate every RegulaFlow schema. All data in them is lost."""
    scripts = sorted((files("regulaflow") / "sql" / "postgres").iterdir(), key=lambda p: p.name)
    with conn.transaction():
        conn.execute("DROP SCHEMA IF EXISTS raw, core, audit CASCADE")
        for script in scripts:
            if script.name.endswith(".sql"):
                conn.execute(script.read_text(encoding="utf-8"))


def copy_file(conn: psycopg.Connection, table: str, path: Path) -> None:
    with path.open("rb") as f, conn.cursor() as cur:
        columns = f.readline().decode("utf-8").strip()
        with cur.copy(f"COPY {table} ({columns}) FROM STDIN (FORMAT csv)") as copy:
            while chunk := f.read(1 << 20):
                copy.write(chunk)


def seed_demo(conn: psycopg.Connection, data: Path) -> None:
    """Load files straight into core, skipping raw. For practice only.

    Everything is one transaction: if any row breaks a constraint, nothing loads.
    """
    txn_files = sorted(data.glob("transactions_*.csv"))
    if not txn_files:
        raise FileNotFoundError(f"no transactions_*.csv files in {data}")
    first, last = (p.stem.removeprefix("transactions_") for p in (txn_files[0], txn_files[-1]))
    with conn.transaction():
        conn.execute("TRUNCATE core.customers, core.accounts, core.transactions, core.daily_balances")
        conn.execute("SELECT core.ensure_month_partitions(%s::date, %s::date)", (first, last))
        copy_file(conn, "core.customers", data / "customers.csv")
        copy_file(conn, "core.accounts", data / "accounts.csv")
        for path in txn_files:
            copy_file(conn, "core.transactions", path)
        for path in sorted(data.glob("balances_*.csv")):
            copy_file(conn, "core.daily_balances", path)
    conn.execute("ANALYZE core.transactions")
    conn.execute("ANALYZE core.daily_balances")
    conn.commit()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("reset", help="drop and recreate all RegulaFlow schemas (deletes their data)")
    s = sub.add_parser("seed-demo", help="replace core data with a clean generated dataset")
    s.add_argument("data", type=Path)
    a = p.parse_args()
    try:
        with connect() as conn:
            if a.command == "reset":
                reset(conn)
                print("Created schemas: raw, core, audit")
            else:
                seed_demo(conn, a.data)
                n = conn.execute("SELECT count(*) FROM core.transactions").fetchone()[0]
                print(f"Loaded {n:,} transactions into core")
    except (psycopg.Error, FileNotFoundError) as e:
        sys.exit(f"Failed, nothing was changed: {e}")


if __name__ == "__main__":
    main()
