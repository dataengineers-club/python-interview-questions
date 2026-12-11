import csv
import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
COMPANION = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(COMPANION))

import pipeline  # noqa: E402
from mock_api import FakeOrdersAPI  # noqa: E402

DATA = COMPANION / "data"
ORDERS_JSON = DATA / "q31_orders.json"
CUSTOMERS_CSV = DATA / "q31_customers.csv"


def sample_records():
    return json.loads(ORDERS_JSON.read_text(encoding="utf-8"))


def order(id_, customer="c1", status="paid", amount="1.00"):
    return {"id": id_, "customer_id": customer, "status": status,
            "amount": amount,
            "updated_at": f"2026-03-01T{id_:06d}Z"}


def customer(cid, country="DE", name="N"):
    return {"customer_id": cid, "name": name, "country": country,
            "signup_date": "2026-01-01"}


# Rule 1: extract keeps raw data


def test_extract_pages_and_keeps_raw(tmp_path):
    records = [order(i) for i in range(1, 251)]
    api = FakeOrdersAPI(records, page_size=5)
    raw = tmp_path / "raw"
    result = pipeline.extract(api, CUSTOMERS_CSV, raw)
    size = CUSTOMERS_CSV.stat().st_size
    assert result == {"orders": 250, "customers_bytes": size}
    assert len(api.calls) == 3
    assert all(p["limit"] == 100 for _, p in api.calls)
    lines = (raw / "orders.jsonl").read_text().splitlines()
    assert lines[0] == json.dumps(records[0])
    assert [json.loads(x) for x in lines] == records
    raw_csv = (raw / "customers.csv").read_bytes()
    assert raw_csv == CUSTOMERS_CSV.read_bytes()


def test_extract_raises_on_bad_status(tmp_path):
    api = FakeOrdersAPI(sample_records(), script={1: "500"})
    with pytest.raises(RuntimeError):
        pipeline.extract(api, CUSTOMERS_CSV, tmp_path / "raw")


# Rule 2: clean_orders


def test_clean_orders_last_wins_status_and_decimal():
    records = [order(2, status=" PAID "), order(1),
               order(2, status="Refunded", amount="9.90")]
    cleaned = pipeline.clean_orders(records)
    assert [o["id"] for o in cleaned] == [1, 2]
    assert cleaned[1]["status"] == "refunded"
    assert cleaned[1]["amount"] == Decimal("9.90")
    assert isinstance(cleaned[0]["amount"], Decimal)
    assert records[0]["status"] == " PAID "


# Rule 3: clean_customers


def test_clean_customers_strip_upper_first_wins():
    rows = [customer("c2", " de ", " Ben "), customer("c1", "br"),
            customer("c2", "AT"), customer("c3", "  ")]
    cleaned = pipeline.clean_customers(rows)
    assert [c["customer_id"] for c in cleaned] == ["c1", "c2", "c3"]
    assert cleaned[1]["country"] == "DE"
    assert cleaned[1]["name"] == "Ben"
    assert cleaned[2]["country"] is None


def test_clean_customers_from_sample_file():
    with open(CUSTOMERS_CSV, newline="", encoding="utf-8") as f:
        cleaned = pipeline.clean_customers(csv.DictReader(f))
    countries = {c["customer_id"]: c["country"] for c in cleaned}
    assert countries["c2"] == "DE"
    assert countries["c4"] is None


# Rule 4: load


def test_load_replaces_tables_and_keeps_exact_amounts(tmp_path):
    db = tmp_path / "w.db"
    orders = pipeline.clean_orders([order(1, amount="0.10")])
    pipeline.load(db, orders, [customer("c1")])
    pipeline.load(db, orders, [customer("c1")])
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT id, amount FROM orders").fetchall()
    count = conn.execute("SELECT COUNT(*) FROM customers")
    n_customers = count.fetchone()[0]
    conn.close()
    assert rows == [(1, "0.10")]
    assert n_customers == 1


def test_load_rolls_back_on_error(tmp_path):
    db = tmp_path / "w.db"
    pipeline.load(db, pipeline.clean_orders([order(1)]),
                  [customer("c1")])
    duplicate = [customer("c7"), customer("c7")]
    with pytest.raises(sqlite3.IntegrityError):
        pipeline.load(db, [], duplicate)
    conn = sqlite3.connect(db)
    ids = conn.execute("SELECT id FROM orders").fetchall()
    conn.close()
    assert ids == [(1,)]


def test_load_is_safe_with_quotes(tmp_path):
    db = tmp_path / "w.db"
    name = "O'Brien'); DROP TABLE orders; --"
    pipeline.load(db, [], [customer("c1", name=name)])
    conn = sqlite3.connect(db)
    got = conn.execute("SELECT name FROM customers").fetchone()
    conn.close()
    assert got == (name,)


# Rule 5: answers


def load_small(tmp_path):
    db = tmp_path / "w.db"
    orders = pipeline.clean_orders([
        order(1, "c1", amount="10.005"),
        order(2, "c2", amount="5.00"),
        order(3, "c9", amount="7.00"),
        order(4, "c3", amount="5.00"),
        order(5, "c1", status="new", amount="99.00"),
    ])
    customers = [customer("c1", "DE"), customer("c2", "BR"),
                 customer("c3", "")]
    pipeline.load(db, orders, pipeline.clean_customers(customers))
    return pipeline.answers(db)


def test_revenue_by_country_unknown_bucket_and_order(tmp_path):
    result = load_small(tmp_path)
    assert result["revenue_by_country"] == [
        ("unknown", "12.00"), ("DE", "10.00"), ("BR", "5.00")]


def test_top_customers_ties_by_id(tmp_path):
    result = load_small(tmp_path)
    assert result["top_customers"] == [
        ("c1", "10.00"), ("c9", "7.00"), ("c2", "5.00")]


def test_orders_by_status(tmp_path):
    result = load_small(tmp_path)
    assert result["orders_by_status"] == [("new", 1), ("paid", 4)]


# Rule 6: run end to end, and main


def test_run_end_to_end(tmp_path):
    api = FakeOrdersAPI(sample_records(), page_size=5)
    result = pipeline.run(api, CUSTOMERS_CSV, tmp_path)
    assert (tmp_path / "raw" / "orders.jsonl").exists()
    assert (tmp_path / "warehouse.db").exists()
    assert result["revenue_by_country"] == [
        ("unknown", "250.00"), ("BR", "130.00"),
        ("DE", "100.00"), ("MX", "80.00"), ("FR", "12.00")]
    assert result["top_customers"] == [
        ("c4", "200.00"), ("c1", "130.00"), ("c2", "100.00")]
    assert result["orders_by_status"] == [
        ("cancelled", 1), ("new", 1), ("paid", 9), ("refunded", 1)]


def test_main_prints_expected(tmp_path, capsys):
    assert pipeline.main(["--workdir", str(tmp_path)]) == 0
    expected = COMPANION / "tests" / "expected" / "q31.txt"
    out = capsys.readouterr().out
    assert out == expected.read_text(encoding="utf-8")


def test_main_requires_workdir():
    with pytest.raises(SystemExit):
        pipeline.main([])


# Style: lines fit the printed page


def test_lines_fit_66_chars():
    text = (HERE / "pipeline.py").read_text(encoding="utf-8")
    assert max(len(line) for line in text.splitlines()) <= 66
