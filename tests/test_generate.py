import csv
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

import pytest

from regulaflow.generate import TXN_DEFECTS, generate

START = date(2026, 10, 30)  # crosses a month end


def build(path, rate=0.0, seed=1):
    generate(path, START, days=4, n_customers=40, txns_per_day=500, defect_rate=rate, seed=seed)
    return path


def rows(folder, pattern):
    out = []
    for path in sorted(folder.glob(pattern)):
        with path.open(newline="", encoding="utf-8") as f:
            out += list(csv.DictReader(f))
    return out


def test_clean_ledger_reconciles(tmp_path):
    data = build(tmp_path / "d")
    net = defaultdict(Decimal)
    for t in rows(data, "transactions_*.csv"):
        net[t["account_id"], t["txn_date"]] += Decimal(t["amount"]) * (1 if t["direction"] == "C" else -1)

    previous_close = {}
    for b in rows(data, "balances_*.csv"):
        acct, opening, closing = b["account_id"], Decimal(b["opening_balance"]), Decimal(b["closing_balance"])
        assert opening + net[acct, b["balance_date"]] == closing
        assert previous_close.get(acct, opening) == opening
        assert closing >= 0
        previous_close[acct] = closing


def test_clean_files_match_control_totals(tmp_path):
    data = build(tmp_path / "d")
    txns = rows(data, "transactions_*.csv")
    for c in rows(data, "control_*.csv"):
        day = [t for t in txns if t["txn_date"] == c["business_date"]]
        assert len(day) == int(c["txn_count"])
        for direction, column in (("D", "total_debits"), ("C", "total_credits")):
            assert sum(Decimal(t["amount"]) for t in day if t["direction"] == direction) == Decimal(c[column])


def test_same_seed_gives_identical_files(tmp_path):
    a, b = build(tmp_path / "a", 0.05), build(tmp_path / "b", 0.05)
    assert {p.name: p.read_bytes() for p in a.iterdir()} == {p.name: p.read_bytes() for p in b.iterdir()}


def test_defect_log_explains_every_difference_from_truth(tmp_path):
    clean, dirty = build(tmp_path / "c"), build(tmp_path / "d", 0.2)
    log = defaultdict(set)
    for d in rows(dirty, "defects.csv"):
        log[d["defect_type"]].add(d["record_id"] if d["defect_type"] != "BALANCE_MISMATCH"
                                  else (d["record_id"], d["business_date"]))
    assert set(log) == {*TXN_DEFECTS, "BALANCE_MISMATCH"}

    truth = {t["txn_id"]: t for t in rows(clean, "transactions_*.csv")}
    received = rows(dirty, "transactions_*.csv")
    counts = Counter(t["txn_id"] for t in received)

    def changed(column):
        return {t["txn_id"] for t in received if t[column] != truth[t["txn_id"]][column]}

    assert {i for i, n in counts.items() if n > 1} == log["DUPLICATE"]
    assert truth.keys() - counts.keys() == log["MISSING"]
    assert changed("account_id") == log["UNKNOWN_ACCOUNT"]
    assert changed("amount") == log["INVALID_AMOUNT"]
    assert changed("txn_date") == log["INVALID_DATE"]

    true_close = {(b["account_id"], b["balance_date"]): b["closing_balance"] for b in rows(clean, "balances_*.csv")}
    wrong = {(b["account_id"], b["balance_date"]) for b in rows(dirty, "balances_*.csv")
             if b["closing_balance"] != true_close[b["account_id"], b["balance_date"]]}
    assert wrong == log["BALANCE_MISMATCH"]


def test_refuses_to_overwrite(tmp_path):
    build(tmp_path / "d")
    with pytest.raises(FileExistsError):
        build(tmp_path / "d")
