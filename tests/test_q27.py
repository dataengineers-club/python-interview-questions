import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load
from mock_api import FakeOrdersAPI

mod = load("chapters/08-apis/q27_incremental.py")

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "chapters" / "08-apis" / "q27_incremental.py"
EXPECTED = ROOT / "tests" / "expected" / "q27.txt"


def orders(n=3):
    return [{"id": i, "status": "paid", "amount": "10.00",
             "updated_at": f"2026-03-01T10:0{i}:00Z"}
            for i in range(1, n + 1)]


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "orders.db")


def rows(db, sql):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def mark(db):
    return rows(db, "SELECT value FROM state "
                    "WHERE key = 'orders_hwm'")


# Rule 1: transaction commits, rolls back, always closes
def test_rule1_commit_on_success(db):
    with mod.transaction(db) as conn:
        conn.execute("CREATE TABLE t (x INTEGER)")
        conn.execute("INSERT INTO t VALUES (1)")
    assert rows(db, "SELECT x FROM t") == [(1,)]


def test_rule1_rollback_and_reraise(db):
    with mod.transaction(db) as conn:
        conn.execute("CREATE TABLE t (x INTEGER)")
    with pytest.raises(ValueError):
        with mod.transaction(db) as conn:
            conn.execute("INSERT INTO t VALUES (1)")
            raise ValueError("boom")
    assert rows(db, "SELECT x FROM t") == []


def test_rule1_connection_closed(db):
    with mod.transaction(db) as conn:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    with pytest.raises(KeyError):
        with mod.transaction(db) as conn:
            raise KeyError("x")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


# Rule 2: tables and the mark row
def test_rule2_schema_and_mark_key(db):
    mod.incremental_load(FakeOrdersAPI(orders()), db)
    cols = rows(db, "PRAGMA table_info(orders)")
    assert [(c[1], c[2], c[3], c[5]) for c in cols] == [
        ("id", "INTEGER", 0, 1), ("status", "TEXT", 0, 0),
        ("amount", "TEXT", 0, 0), ("updated_at", "TEXT", 1, 0)]
    cols = rows(db, "PRAGMA table_info(state)")
    assert [(c[1], c[2], c[3], c[5]) for c in cols] == [
        ("key", "TEXT", 0, 1), ("value", "TEXT", 1, 0)]
    assert mark(db) == [("2026-03-01T10:03:00Z",)]


# Rule 3: request params and status check
def test_rule3_params_first_run_and_later(db):
    api = FakeOrdersAPI(orders(5))
    mod.incremental_load(api, db, limit=2)
    assert [p for _, p in api.calls] == [
        {"limit": 2}, {"limit": 2, "cursor": "c2"},
        {"limit": 2, "cursor": "c4"}]
    api = FakeOrdersAPI(orders(5))
    mod.incremental_load(api, db, limit=3)
    assert api.calls[0][1] == {
        "limit": 3, "updated_since": "2026-03-01T10:05:00Z"}


def test_rule3_non_200_raises(db):
    api = FakeOrdersAPI(orders(), script={1: "503"})
    with pytest.raises(RuntimeError):
        mod.incremental_load(api, db)


# Rule 4: upsert by id, NULLs, amount as text, parameters
def test_rule4_upsert_updates_existing_row(db):
    mod.incremental_load(FakeOrdersAPI(orders()), db)
    data = orders()
    data[0]["status"] = "refunded"
    data[0]["updated_at"] = "2026-03-01T12:00:00Z"
    mod.incremental_load(FakeOrdersAPI(data), db)
    got = rows(db, "SELECT id, status, updated_at FROM orders "
                   "ORDER BY id")
    assert len(got) == 3
    assert got[0] == (1, "refunded", "2026-03-01T12:00:00Z")


def test_rule4_missing_fields_are_null(db):
    data = [{"id": 7, "updated_at": "2026-03-01T10:00:00Z"}]
    mod.incremental_load(FakeOrdersAPI(data), db)
    got = rows(db, "SELECT status, amount FROM orders")
    assert got == [(None, None)]


def test_rule4_amount_stored_as_text(db):
    data = [{"id": 1, "status": "paid", "amount": 12.5,
             "updated_at": "2026-03-01T10:00:00Z"}]
    mod.incremental_load(FakeOrdersAPI(data), db)
    got = rows(db, "SELECT amount, typeof(amount) FROM orders")
    assert got == [("12.5", "text")]


def test_rule4_quotes_are_safe(db):
    data = [{"id": 1, "status": "it's'); DROP TABLE orders;--",
             "amount": "1", "updated_at": "2026-03-01T10:00:00Z"}]
    mod.incremental_load(FakeOrdersAPI(data), db)
    got = rows(db, "SELECT status FROM orders")
    assert got == [("it's'); DROP TABLE orders;--",)]


def test_g34_older_version_never_overwrites_a_newer_row(db):
    """Regression (G34): the upsert overwrote unconditionally."""
    newer = [{"id": 1, "status": "refunded", "amount": "1",
              "updated_at": "2026-03-01T11:00:00Z"}]
    older = [{"id": 1, "status": "paid", "amount": "1",
              "updated_at": "2026-03-01T10:00:00Z"}]
    mod.incremental_load(FakeOrdersAPI(newer), db)
    with mod.transaction(db) as conn:  # a late, out-of-order delivery
        mod._upsert_order(conn, older[0])
    got = rows(db, "SELECT status, updated_at FROM orders")
    assert got == [("refunded", "2026-03-01T11:00:00Z")]


def test_g34_same_timestamp_reread_still_updates(db):
    first = [{"id": 1, "status": "paid", "amount": "1",
              "updated_at": "2026-03-01T10:00:00Z"}]
    mod.incremental_load(FakeOrdersAPI(first), db)
    with mod.transaction(db) as conn:
        mod._upsert_order(conn, dict(first[0], amount="2"))
    assert rows(db, "SELECT amount FROM orders") == [("2",)]


# Rule 5: mark is the max seen, saved atomically with the data
def test_rule5_mark_is_max_seen(db):
    data = orders()
    data[0]["updated_at"] = "2026-03-02T00:00:00Z"
    result = mod.incremental_load(FakeOrdersAPI(data), db)
    assert result["hwm"] == "2026-03-02T00:00:00Z"
    assert mark(db) == [("2026-03-02T00:00:00Z",)]


def test_rule5_crash_mid_run_saves_nothing(db):
    api = FakeOrdersAPI(orders(5), script={2: "500"})
    with pytest.raises(RuntimeError):
        mod.incremental_load(api, db)
    assert rows(db, "SELECT * FROM orders") == []
    assert mark(db) == []


def test_rule5_crash_keeps_previous_mark(db):
    mod.incremental_load(FakeOrdersAPI(orders(2)), db)
    api = FakeOrdersAPI(orders(5), script={2: "500"})
    with pytest.raises(RuntimeError):
        mod.incremental_load(api, db)
    assert mark(db) == [("2026-03-01T10:02:00Z",)]
    assert len(rows(db, "SELECT id FROM orders")) == 2
    result = mod.incremental_load(FakeOrdersAPI(orders(5)), db)
    assert result == {"fetched": 3,
                      "hwm": "2026-03-01T10:05:00Z"}


def test_rule5_empty_first_run_keeps_none(db):
    result = mod.incremental_load(FakeOrdersAPI([]), db)
    assert result == {"fetched": 0, "hwm": None}
    assert mark(db) == []


# Rule 6: return shape
def test_rule6_return_value(db):
    result = mod.incremental_load(FakeOrdersAPI(orders()), db)
    assert result == {"fetched": 3,
                      "hwm": "2026-03-01T10:03:00Z"}


# Rule 7: second run fetches nothing; strict > boundary
def test_rule7_second_run_fetches_nothing(db):
    api = FakeOrdersAPI(orders())
    mod.incremental_load(api, db)
    result = mod.incremental_load(api, db)
    assert result == {"fetched": 0,
                      "hwm": "2026-03-01T10:03:00Z"}


def test_rule7_strict_boundary_misses_late_twin(db):
    data = orders(2)
    mod.incremental_load(FakeOrdersAPI(data), db)
    late = {"id": 9, "status": "paid", "amount": "1.00",
            "updated_at": "2026-03-01T10:02:00Z"}
    api = FakeOrdersAPI(data + [late])
    assert mod.incremental_load(api, db)["fetched"] == 0
    assert (9,) not in rows(db, "SELECT id FROM orders")


def test_c7_late_commit_with_earlier_timestamp_is_lost_without_lag(db):
    """C7: >= mark would not help either; the row sorts before it."""
    data = orders(2)
    mod.incremental_load(FakeOrdersAPI(data), db)
    late = {"id": 9, "status": "paid", "amount": "1.00",
            "updated_at": "2026-03-01T10:01:30Z"}
    api = FakeOrdersAPI(data + [late])
    assert mod.incremental_load(api, db)["fetched"] == 0
    assert (9,) not in rows(db, "SELECT id FROM orders")


def test_c7_lookback_lag_rescues_late_rows_without_duplicates(db):
    from datetime import timedelta

    lag = timedelta(minutes=5)
    data = orders(2)
    mod.incremental_load(FakeOrdersAPI(data), db, lookback=lag)
    late = [{"id": 8, "status": "paid", "amount": "1.00",
             "updated_at": "2026-03-01T10:02:00Z"},
            {"id": 9, "status": "paid", "amount": "1.00",
             "updated_at": "2026-03-01T10:01:30Z"}]
    api = FakeOrdersAPI(data + late)
    result = mod.incremental_load(api, db, lookback=lag)
    assert api.calls[0][1]["updated_since"] == "2026-03-01T09:57:00Z"
    assert result["hwm"] == "2026-03-01T10:02:00Z"
    assert rows(db, "SELECT id FROM orders ORDER BY id") == [
        (1,), (2,), (8,), (9,)]


def test_c7_zero_lookback_sends_the_mark_unchanged(db):
    mod.incremental_load(FakeOrdersAPI(orders()), db)
    api = FakeOrdersAPI(orders())
    mod.incremental_load(api, db)
    assert api.calls[0][1]["updated_since"] == "2026-03-01T10:03:00Z"


# Edge cases
def test_edge_repeated_page_no_duplicates(db):
    api = FakeOrdersAPI(orders(4), repeat_page=1)
    result = mod.incremental_load(api, db)
    assert result["fetched"] == 6
    assert rows(db, "SELECT COUNT(*) FROM orders") == [(4,)]


def test_edge_existing_db_with_tables(db):
    with mod.transaction(db) as conn:
        conn.executescript(mod.SCHEMA)
    result = mod.incremental_load(FakeOrdersAPI(orders()), db)
    assert result["fetched"] == 3


def test_demo_output_matches_expected():
    out = subprocess.run([sys.executable, str(SCRIPT)],
                         capture_output=True, text=True,
                         check=True).stdout
    assert out == EXPECTED.read_text(encoding="utf-8")
