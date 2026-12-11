import os
import subprocess
import sys
import time
from decimal import Decimal
from pathlib import Path

from conftest import load

mod = load("chapters/03-core-python/q04_group_by.py")


def order(category, ts, amount, status="paid"):
    return {
        "category": category,
        "ts": ts,
        "amount": amount,
        "status": status,
    }


def test_rule1_accepts_any_iterable_of_order_dicts():
    orders = (
        order(cat, "2026-01-10T10:00:00Z", amount)
        for cat, amount in [("games", "4.00"), ("books", "3.00")]
    )
    rows = mod.revenue_by_category_month(orders)
    assert type(rows) is list
    assert type(rows[0]) is tuple
    assert rows == [
        ("2026-01", "games", Decimal("4.00")),
        ("2026-01", "books", Decimal("3.00")),
    ]


def test_rule2_only_orders_with_status_exactly_paid_count():
    orders = [
        order("books", "2026-01-01T00:00:00Z", "10.00"),
        order("books", "2026-01-02T00:00:00Z", "90.00", "refunded"),
        order("books", "2026-01-03T00:00:00Z", "5.00", "pending"),
        order("books", "2026-01-04T00:00:00Z", "5.00", "Paid"),
    ]
    rows = mod.revenue_by_category_month(orders)
    assert rows == [("2026-01", "books", Decimal("10.00"))]


def test_rule2_amounts_are_decimal_never_float():
    rows = mod.revenue_by_category_month(
        [order("books", "2026-01-01T00:00:00Z", "19.90")]
    )
    assert type(rows[0][2]) is Decimal


def test_rule3_month_is_the_utc_instant():
    orders = [
        order("toys", "2026-03-01T00:30:00+05:00", "7.00"),
        order("books", "2026-03-10T10:00:00Z", "10.00"),
    ]
    rows = mod.revenue_by_category_month(orders)
    assert rows == [
        ("2026-02", "toys", Decimal("7.00")),
        ("2026-03", "books", Decimal("10.00")),
    ]


def test_rule3_timestamp_without_offset_is_utc():
    saved = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    try:
        orders = [order("toys", "2026-01-31T23:30:00", "4.00")]
        rows = mod.revenue_by_category_month(orders)
    finally:
        if saved is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = saved
        time.tzset()
    assert rows == [("2026-01", "toys", Decimal("4.00"))]


def test_rule4_one_row_per_month_and_category():
    orders = [
        order("books", "2026-01-10T10:00:00Z", "10.00"),
        order("books", "2026-01-20T10:00:00Z", "5.50"),
        order("books", "2026-02-01T10:00:00Z", "1.00"),
    ]
    rows = mod.revenue_by_category_month(orders)
    assert rows == [
        ("2026-01", "books", Decimal("15.50")),
        ("2026-02", "books", Decimal("1.00")),
    ]


def test_rule4_groups_need_at_least_one_paid_order():
    refunded = [
        order("toys", "2026-01-20T10:00:00Z", "99.00", "refunded"),
        order("games", "2026-02-01T10:00:00Z", "1.00", "refunded"),
    ]
    assert mod.revenue_by_category_month(refunded) == []
    assert mod.revenue_by_category_month([]) == []


def test_rule5_sorts_month_up_revenue_down_category_up():
    orders = [
        order("toys", "2026-02-01T09:00:00Z", "1.00"),
        order("toys", "2026-02-06T09:00:00Z", "8.00"),
        order("games", "2026-02-05T10:00:00Z", "9.00"),
        order("zeta", "2026-02-07T10:00:00Z", "100.00"),
        order("games", "2026-01-11T10:00:00Z", "20.00"),
        order("books", "2026-01-10T10:00:00Z", "20.00"),
    ]
    assert mod.revenue_by_category_month(orders) == [
        ("2026-01", "books", Decimal("20.00")),
        ("2026-01", "games", Decimal("20.00")),
        ("2026-02", "zeta", Decimal("100.00")),
        ("2026-02", "games", Decimal("9.00")),
        ("2026-02", "toys", Decimal("9.00")),
    ]


def test_rule5_rows_do_not_depend_on_input_order():
    orders = [
        order("toys", "2026-02-01T09:00:00Z", "9.00"),
        order("books", "2026-01-10T10:00:00Z", "2.00"),
        order("games", "2026-01-11T10:00:00Z", "2.00"),
    ]
    expected = [
        ("2026-01", "books", Decimal("2.00")),
        ("2026-01", "games", Decimal("2.00")),
        ("2026-02", "toys", Decimal("9.00")),
    ]
    assert mod.revenue_by_category_month(orders) == expected
    assert mod.revenue_by_category_month(orders[::-1]) == expected


def test_edge_offset_at_month_end_lands_in_next_month():
    orders = [order("books", "2026-01-31T23:30:00-01:00", "10.00")]
    rows = mod.revenue_by_category_month(orders)
    assert rows == [("2026-02", "books", Decimal("10.00"))]


def test_edge_tied_revenue_breaks_by_category():
    orders = [
        order("toys", "2026-01-02T00:00:00Z", "7.00"),
        order("games", "2026-01-01T00:00:00Z", "7.00"),
    ]
    rows = mod.revenue_by_category_month(orders)
    assert [(row[0], row[1]) for row in rows] == [
        ("2026-01", "games"),
        ("2026-01", "toys"),
    ]


def test_edge_decimal_sums_stay_exact():
    orders = [
        order("books", "2026-01-01T00:00:00Z", "0.10"),
        order("books", "2026-01-02T00:00:00Z", "0.20"),
    ]
    rows = mod.revenue_by_category_month(orders)
    assert rows == [("2026-01", "books", Decimal("0.30"))]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/03-core-python/q04_group_by.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q04.txt").read_bytes()
    assert done.stdout == expected
