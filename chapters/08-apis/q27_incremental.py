"""Incremental extract with a high-water mark into SQLite."""

import contextlib
import os
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    status TEXT,
    amount TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

UPSERT_ORDER = """
INSERT INTO orders (id, status, amount, updated_at)
VALUES (?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
    status = excluded.status,
    amount = excluded.amount,
    updated_at = excluded.updated_at
WHERE excluded.updated_at >= orders.updated_at
"""

SAVE_MARK = """
INSERT INTO state (key, value) VALUES (?, ?)
ON CONFLICT(key) DO UPDATE SET value = excluded.value
"""

MARK_KEY = "orders_hwm"


@contextlib.contextmanager
def transaction(db_path):
    """Commit if the block finishes, roll back if it raises."""
    conn = sqlite3.connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _upsert_order(conn, record) -> None:
    amount = record.get("amount")
    if amount is not None:
        amount = str(amount)
    row = (record["id"], record.get("status"), amount,
           record["updated_at"])
    conn.execute(UPSERT_ORDER, row)


def _since(mark, lookback) -> str:
    """The mark minus a safety lag; upserts absorb the overlap."""
    if not lookback:
        return mark
    when = datetime.fromisoformat(mark) - lookback
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def incremental_load(api, db_path, limit=2,
                     lookback=timedelta(0)) -> dict:
    """Upsert everything changed since the saved mark."""
    with transaction(db_path) as conn:
        conn.executescript(SCHEMA)
        row = conn.execute(
            "SELECT value FROM state WHERE key = ?", (MARK_KEY,)
        ).fetchone()
        mark = None
        if row is not None:
            mark = row[0]
        new_mark = mark
        fetched = 0
        cursor = None
        while True:
            params = {"limit": limit}
            if mark is not None:
                params["updated_since"] = _since(mark, lookback)
            if cursor is not None:
                params["cursor"] = cursor
            response = api.get("/orders", params)
            if response.status != 200:
                raise RuntimeError(f"status {response.status}")
            page = response.json()
            for record in page["items"]:
                _upsert_order(conn, record)
                fetched += 1
                seen = record["updated_at"]
                if new_mark is None or seen > new_mark:
                    new_mark = seen
            cursor = page["next_cursor"]
            if cursor is None:
                break
        if new_mark is not None:
            conn.execute(SAVE_MARK, (MARK_KEY, new_mark))
    return {"fetched": fetched, "hwm": new_mark}


COMPANION = Path(__file__).resolve().parents[2]


if __name__ == "__main__":
    sys.path.insert(0, str(COMPANION))
    from mock_api import FakeOrdersAPI

    orders = []
    for i in range(1, 4):
        orders.append({"id": i, "status": "paid",
                       "amount": "10.00",
                       "updated_at": f"2026-03-01T10:0{i}:00Z"})
    with tempfile.TemporaryDirectory() as folder:
        db_path = os.path.join(folder, "orders.db")
        api = FakeOrdersAPI(orders)
        print(incremental_load(api, db_path))
        print(incremental_load(api, db_path))
        orders[1]["status"] = "refunded"
        orders[1]["updated_at"] = "2026-03-01T11:00:00Z"
        orders.append({"id": 4, "status": "paid",
                       "amount": "10.00",
                       "updated_at": "2026-03-01T11:05:00Z"})
        api = FakeOrdersAPI(orders)
        print(incremental_load(api, db_path))
        with transaction(db_path) as conn:
            rows = conn.execute(
                "SELECT id, status FROM orders ORDER BY id"
            ).fetchall()
    for order_id, status in rows:
        print(order_id, status)
