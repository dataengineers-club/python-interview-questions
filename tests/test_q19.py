import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from conftest import load

mod = load("chapters/07-pandas/q19_safe_join.py")


def orders(rows):
    return pd.DataFrame(rows, columns=["order_id", "customer_id"])


def custs(rows):
    return pd.DataFrame(rows, columns=["customer_id", "name"])


def test_rule1_duplicate_keys_sorted_and_distinct():
    df = pd.DataFrame({
        "customer_id": ["c4", "c2", "c1", "c2", "c4", "c4"],
    })
    assert mod.find_duplicate_keys(df, "customer_id") == ["c2", "c4"]


def test_rule1_no_duplicates_returns_empty_list():
    df = pd.DataFrame({"customer_id": ["c1", "c2", "c3"]})
    assert mod.find_duplicate_keys(df, "customer_id") == []


def test_rule2_left_join_keeps_every_order_in_order():
    out = mod.safe_join(
        orders([(1, "c1"), (2, "c2"), (3, "c9")]),
        custs([("c1", "Ana"), ("c2", "Ben")]),
    )
    assert list(zip(out["order_id"], out["customer_id"])) == [
        (1, "c1"), (2, "c2"), (3, "c9"),
    ]
    assert list(out["name"])[:2] == ["Ana", "Ben"]


def test_rule3_duplicate_customer_key_raises_value_error():
    right = custs([("c1", "Ana"), ("c2", "Ben"), ("c2", "Ben")])
    with pytest.raises(ValueError) as err:
        mod.safe_join(orders([(1, "c1"), (2, "c2")]), right)
    assert type(err.value) is ValueError
    assert "c2" in str(err.value)


def test_rule3_message_lists_every_duplicated_key_sorted():
    right = pd.DataFrame({
        "customer_id": ["c1", "c1", "c4", "c4", "c4", "c9"],
        "name": ["A", "A", "D", "D", "D", "E"],
    })
    with pytest.raises(ValueError) as err:
        mod.safe_join(orders([(1, "c9")]), right)
    assert "['c1', 'c4']" in str(err.value)


def test_rule4_matched_column_replaces_merge_in_order():
    right = pd.DataFrame({
        "customer_id": ["c1", "c2"],
        "name": ["Ana", "Ben"],
        "city": ["Lisbon", "Porto"],
    })
    out = mod.safe_join(orders([(2, "c2"), (3, "c9")]), right)
    assert list(out.columns) == [
        "order_id", "customer_id", "name", "city", "matched",
    ]
    assert "_merge" not in out.columns
    assert out["matched"].dtype == bool
    assert out["matched"].tolist() == [True, False]


def test_rule5_exact_row_count_and_unmatched_keep_missing():
    out = mod.safe_join(
        orders([(1, "c1"), (2, "c2"), (3, "c9")]),
        custs([("c1", "Ana"), ("c2", "Ben")]),
    )
    assert len(out) == 3
    assert out["matched"].tolist() == [True, True, False]
    assert pd.isna(out["name"]).tolist() == [False, False, True]


def test_edge_orders_side_may_repeat_the_key():
    out = mod.safe_join(
        orders([(1, "c2"), (2, "c2"), (3, "c2"), (4, "c1")]),
        custs([("c1", "Ana"), ("c2", "Ben")]),
    )
    assert len(out) == 4
    assert out["matched"].tolist() == [True, True, True, True]


def test_edge_no_customers_at_all():
    right = pd.DataFrame({"customer_id": [], "name": []})
    out = mod.safe_join(orders([(1, "c1"), (2, "c2")]), right)
    assert len(out) == 2
    assert out["matched"].tolist() == [False, False]
    assert out["name"].isna().all()


def test_c6_null_order_key_never_matches_a_null_customer_key():
    """Regression (C6): pandas would pair NaN with NaN; SQL never does."""
    out = mod.safe_join(
        orders([(1, "c1"), (2, None)]),
        custs([("c1", "Ana"), (None, "ghost")]),
    )
    assert out["order_id"].tolist() == [1, 2]
    assert out["matched"].tolist() == [True, False]
    assert out["name"].isna().tolist() == [False, True]


def test_c6_repeated_null_customer_keys_do_not_raise_or_match():
    out = mod.safe_join(
        orders([(1, None)]),
        custs([(None, "g1"), (None, "g2"), ("c1", "Ana")]),
    )
    assert len(out) == 1
    assert out["matched"].tolist() == [False]


def test_c6_duplicate_finder_counts_null_keys_last():
    df = custs([("c2", "a"), (None, "b"), ("c2", "c"), (None, "d")])
    assert mod.find_duplicate_keys(df, "customer_id") == ["c2", None]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/07-pandas/q19_safe_join.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q19.txt").read_bytes()
    assert done.stdout == expected
