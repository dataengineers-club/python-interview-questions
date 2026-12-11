"""Orders API plus customers CSV into SQLite, three answers."""
import argparse
import csv
import json
import shutil
import sqlite3
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

COMPANION = Path(__file__).resolve().parents[3]
CENT = Decimal("0.01")

CREATE_CUSTOMERS = """CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY, name TEXT,
    country TEXT, signup_date TEXT)"""
CREATE_ORDERS = """CREATE TABLE orders (
    id INTEGER PRIMARY KEY, customer_id TEXT, status TEXT,
    amount TEXT, updated_at TEXT)"""
INSERT_CUSTOMER = """INSERT INTO customers VALUES
    (:customer_id, :name, :country, :signup_date)"""
INSERT_ORDER = """INSERT INTO orders VALUES
    (:id, :customer_id, :status, :amount, :updated_at)"""
PAID = """SELECT o.customer_id, c.country, o.amount
    FROM orders AS o
    LEFT JOIN customers AS c ON c.customer_id = o.customer_id
    WHERE o.status = 'paid'"""
BY_STATUS = """SELECT status, COUNT(*) FROM orders
    GROUP BY status ORDER BY status"""


def extract(api, customers_csv, raw_dir, limit=100,
            max_pages=1000) -> dict:
    """Save both sources exactly as received."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    records = []
    params = {"limit": limit}
    for _ in range(max_pages):
        resp = api.get("/orders", params)
        if resp.status != 200:
            raise RuntimeError(f"orders API status {resp.status}")
        body = resp.json()
        records.extend(body["items"])
        if body["next_cursor"] is None:
            break
        params = {"limit": limit, "cursor": body["next_cursor"]}
    else:  # the cursor never ended (Q24)
        raise RuntimeError(f"no last page after {max_pages}")
    orders_path = raw_dir / "orders.jsonl"
    with open(orders_path, "w", encoding="utf-8") as out:
        for record in records:
            out.write(json.dumps(record) + "\n")
    customers_path = raw_dir / "customers.csv"
    shutil.copyfile(customers_csv, customers_path)
    size = customers_path.stat().st_size
    return {"orders": len(records), "customers_bytes": size}


def clean_orders(records) -> list[dict]:
    """Last record per id wins; tidy status; exact amounts."""
    latest = {}
    for record in records:
        order = dict(record)
        order["status"] = order["status"].strip().lower()
        order["amount"] = Decimal(order["amount"])
        if not order["amount"].is_finite():  # NaN, Infinity
            raise ValueError(f"order {order['id']}: bad amount")
        latest[order["id"]] = order
    return [latest[key] for key in sorted(latest)]


def clean_customers(rows) -> list[dict]:
    """Strip fields, upper-case country; first row per id wins."""
    first = {}
    for row in rows:
        # a short row gets None for its missing fields; a long
        # row's extras sit in a list under the key None: dropped
        customer = {k: (v or "").strip() for k, v in row.items()
                    if k is not None}
        country = customer["country"].upper()
        if country == "":
            country = None
        customer["country"] = country
        if customer["customer_id"] not in first:
            first[customer["customer_id"]] = customer
    return [first[key] for key in sorted(first)]


def load(db_path, orders, customers) -> None:
    """Replace both tables inside one transaction."""
    rows = []
    for order in orders:
        rows.append({**order, "amount": str(order["amount"])})
    conn = sqlite3.connect(db_path, autocommit=False)
    try:
        with conn:
            conn.execute("DROP TABLE IF EXISTS customers")
            conn.execute("DROP TABLE IF EXISTS orders")
            conn.execute(CREATE_CUSTOMERS)
            conn.execute(CREATE_ORDERS)
            conn.executemany(INSERT_CUSTOMER, customers)
            conn.executemany(INSERT_ORDER, rows)
    finally:
        conn.close()


def ranked(totals) -> list[tuple]:
    """Largest total first, ties by key, money as 2-place text."""
    items = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(key, str(total.quantize(CENT)))
            for key, total in items]


def answers(db_path) -> dict:
    """SQL picks the rows; Decimal adds up the money."""
    conn = sqlite3.connect(db_path)
    try:
        paid = conn.execute(PAID).fetchall()
        by_status = conn.execute(BY_STATUS).fetchall()
    finally:
        conn.close()
    by_country = defaultdict(Decimal)
    by_customer = defaultdict(Decimal)
    for customer_id, country, amount in paid:
        if country is None:
            country = "unknown"
        by_country[country] += Decimal(amount)
        by_customer[customer_id] += Decimal(amount)
    return {
        "revenue_by_country": ranked(by_country),
        "top_customers": ranked(by_customer)[:3],
        "orders_by_status": by_status,
    }


def run(api, customers_csv, workdir, limit=100) -> dict:
    """Extract to raw/, clean from raw/, load, answer."""
    workdir = Path(workdir)
    raw_dir = workdir / "raw"
    extract(api, customers_csv, raw_dir, limit=limit)
    with open(raw_dir / "orders.jsonl", encoding="utf-8") as f:
        records = [json.loads(line) for line in f]
    raw_csv = raw_dir / "customers.csv"
    with open(raw_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    db_path = workdir / "warehouse.db"
    load(db_path, clean_orders(records), clean_customers(rows))
    return answers(db_path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(COMPANION))
    from mock_api import FakeOrdersAPI

    data = COMPANION / "data"
    sample = data / "q31_orders.json"
    records = json.loads(sample.read_text(encoding="utf-8"))
    api = FakeOrdersAPI(records)
    # limit=5: the dozen sample orders arrive over three pages
    result = run(api, data / "q31_customers.csv", args.workdir,
                 limit=5)
    for name, pairs in result.items():
        print(f"{name}:")
        for key, value in pairs:
            print(f"  {key} {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
