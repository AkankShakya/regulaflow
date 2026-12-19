"""Generate synthetic bank files, optionally with known defects.

The bank's true ledger is simulated first, so balances and control totals are
correct by construction. Defects are then applied only to the files we "receive",
and each one is written to defects.csv. That file is the answer key used later
to measure whether the data quality checks really find what is wrong.

Amounts are integers in paise. Floats cannot represent 0.10 exactly, and tiny
errors would show up as false reconciliation breaks.
"""

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

CUSTOMER_COLS = ["customer_id", "full_name", "segment", "kyc_status", "onboarded_on"]
ACCOUNT_COLS = ["account_id", "customer_id", "account_type", "currency", "opened_on"]
TXN_COLS = ["txn_id", "account_id", "txn_date", "direction", "amount", "currency", "channel"]
BALANCE_COLS = ["account_id", "balance_date", "opening_balance", "closing_balance"]
CONTROL_COLS = ["business_date", "txn_count", "total_debits", "total_credits"]
DEFECT_COLS = ["defect_type", "business_date", "record_id", "detail"]

TXN_DEFECTS = ["DUPLICATE", "UNKNOWN_ACCOUNT", "INVALID_AMOUNT", "INVALID_DATE", "MISSING"]

FIRST = ["Aarav", "Diya", "Kabir", "Meera", "Rohan", "Sana", "Vikram", "Ananya", "Farhan", "Isha"]
LAST = ["Sharma", "Iyer", "Khan", "Patel", "Das", "Reddy", "Gill", "Nair", "Joshi", "Bose"]

# channel: (smallest, largest) amount in rupees
CHANNELS = {
    "UPI": (10, 5_000),
    "CARD": (100, 20_000),
    "ATM": (500, 10_000),
    "NEFT": (1_000, 200_000),
    "BRANCH": (1_000, 100_000),
}


def rupees(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    return f"{sign}{abs(paise) // 100}.{abs(paise) % 100:02d}"


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def make_reference_data(rng: random.Random, n_customers: int, start: date):
    customers, accounts = [], []
    for i in range(1, n_customers + 1):
        onboarded = start - timedelta(days=rng.randint(30, 2_000))
        customer_id = f"CUST{i:06d}"
        customers.append({
            "customer_id": customer_id,
            "full_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "segment": rng.choices(["RETAIL", "SME", "CORPORATE"], [85, 12, 3])[0],
            "kyc_status": rng.choices(["VERIFIED", "PENDING"], [97, 3])[0],
            "onboarded_on": onboarded.isoformat(),
        })
        for _ in range(rng.choices([1, 2], [70, 30])[0]):
            accounts.append({
                "account_id": f"ACC{len(accounts) + 1:07d}",
                "customer_id": customer_id,
                "account_type": rng.choices(["SAVINGS", "CURRENT"], [80, 20])[0],
                "currency": "INR",
                "opened_on": onboarded.isoformat(),
            })
    return customers, accounts


def make_transactions(rng: random.Random, day: date, n: int, balances: dict[str, int]):
    """Return the day's true transactions and update balances in place."""
    account_ids = list(balances)
    txns = []
    for i in range(1, n + 1):
        account_id = rng.choice(account_ids)
        channel = rng.choice(list(CHANNELS))
        low, high = CHANNELS[channel]
        amount = rng.randint(low * 100, high * 100)
        # No overdrafts: a debit the account cannot cover becomes a credit.
        is_debit = rng.random() < 0.55 and amount <= balances[account_id]
        balances[account_id] += -amount if is_debit else amount
        txns.append({
            "txn_id": f"TXN{day:%Y%m%d}{i:07d}",
            "account_id": account_id,
            "txn_date": day.isoformat(),
            "direction": "D" if is_debit else "C",
            "amount": rupees(amount),
            "currency": "INR",
            "channel": channel,
            "_paise": amount,
        })
    return txns


def inject_defects(rng: random.Random, day: date, txns: list[dict], balance_rows: list[dict],
                   rate: float):
    """Return (received transactions, received balances, defect log entries)."""
    log = []

    def record(kind: str, record_id: str, detail: str) -> None:
        log.append({"defect_type": kind, "business_date": day.isoformat(),
                    "record_id": record_id, "detail": detail})

    # Each chosen transaction gets exactly one defect, so the answer key is unambiguous.
    chosen = set(rng.sample(range(len(txns)), round(len(txns) * rate)))
    received = []
    for i, original in enumerate(txns):
        txn = dict(original)
        if i not in chosen:
            received.append(txn)
            continue
        kind = rng.choice(TXN_DEFECTS)
        if kind == "MISSING":
            record(kind, txn["txn_id"], f"dropped {txn['direction']} {txn['amount']}")
            continue
        if kind == "DUPLICATE":
            received.append(dict(txn))
            record(kind, txn["txn_id"], "row sent twice")
        elif kind == "UNKNOWN_ACCOUNT":
            bad = f"ACC9{rng.randint(0, 999_999):06d}"
            record(kind, txn["txn_id"], f"{txn['account_id']} -> {bad}")
            txn["account_id"] = bad
        elif kind == "INVALID_AMOUNT":
            bad = rng.choice(["-" + txn["amount"], "0.00", "", "N/A"])
            record(kind, txn["txn_id"], f"{txn['amount']} -> {bad!r}")
            txn["amount"] = bad
        elif kind == "INVALID_DATE":
            bad = rng.choice(["", "2026-13-45", "31/02/2026"])
            record(kind, txn["txn_id"], f"{txn['txn_date']} -> {bad!r}")
            txn["txn_date"] = bad
        received.append(txn)

    received_balances = [dict(row) for row in balance_rows]
    for row in rng.sample(received_balances, round(len(received_balances) * rate / 5)):
        off_by = rng.choice([-1, 1]) * rng.randint(1, 5_000_000)
        wrong = rupees(row["_closing_paise"] + off_by)
        record("BALANCE_MISMATCH", row["account_id"], f"{row['closing_balance']} -> {wrong}")
        row["closing_balance"] = wrong
    return received, received_balances, log


def strip_private(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in row.items() if not k.startswith("_")} for row in rows]


def generate(out: Path, start: date, days: int, n_customers: int, txns_per_day: int,
             defect_rate: float, seed: int) -> dict[str, int]:
    if days < 1 or n_customers < 1 or txns_per_day < 1:
        raise ValueError("days, customers and txns-per-day must be at least 1")
    if not 0 <= defect_rate <= 1:
        raise ValueError("defect-rate must be between 0 and 1")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; choose a new folder or delete it first")
    out.mkdir(parents=True, exist_ok=True)

    # Separate streams: the true ledger is identical whatever the defect rate is.
    ledger_rng, defect_rng = random.Random(seed), random.Random(f"defects-{seed}")

    customers, accounts = make_reference_data(ledger_rng, n_customers, start)
    write_csv(out / "customers.csv", CUSTOMER_COLS, customers)
    write_csv(out / "accounts.csv", ACCOUNT_COLS, accounts)
    balances = {a["account_id"]: ledger_rng.randint(100_000, 20_000_000) for a in accounts}

    all_defects, sent = [], 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        opening = dict(balances)
        txns = make_transactions(ledger_rng, day, txns_per_day, balances)
        balance_rows = [{
            "account_id": a, "balance_date": day.isoformat(),
            "opening_balance": rupees(opening[a]), "closing_balance": rupees(balances[a]),
            "_closing_paise": balances[a],
        } for a in balances]
        control = {
            "business_date": day.isoformat(),
            "txn_count": len(txns),
            "total_debits": rupees(sum(t["_paise"] for t in txns if t["direction"] == "D")),
            "total_credits": rupees(sum(t["_paise"] for t in txns if t["direction"] == "C")),
        }
        received, received_balances, log = inject_defects(
            defect_rng, day, txns, balance_rows, defect_rate)
        all_defects += log
        sent += len(received)

        write_csv(out / f"transactions_{day}.csv", TXN_COLS, strip_private(received))
        write_csv(out / f"balances_{day}.csv", BALANCE_COLS, strip_private(received_balances))
        write_csv(out / f"control_{day}.csv", CONTROL_COLS, [control])

    write_csv(out / "defects.csv", DEFECT_COLS, all_defects)
    return {"customers": len(customers), "accounts": len(accounts),
            "transactions": sent, "defects": len(all_defects)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--start", type=date.fromisoformat, default=date(2026, 10, 1))
    p.add_argument("--days", type=int, default=61)
    p.add_argument("--customers", type=int, default=500)
    p.add_argument("--txns-per-day", type=int, default=2_000)
    p.add_argument("--defect-rate", type=float, default=0.0)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    try:
        counts = generate(a.out, a.start, a.days, a.customers, a.txns_per_day,
                          a.defect_rate, a.seed)
    except (ValueError, FileExistsError) as e:
        p.error(str(e))
    print(f"Wrote {a.out}: " + ", ".join(f"{v:,} {k}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
