import subprocess
import sys
from pathlib import Path

import pandas as pd

from conftest import load

mod = load("chapters/07-pandas/q18_named_agg.py")


def frame(rows):
    return pd.DataFrame(
        rows,
        columns=["order_id", "customer_id", "status", "amount"],
    )


def test_rule1_reads_a_frame_with_the_four_columns():
    df = frame([
        (1, "c2", "paid", 10.0),
        (2, "c1", "paid", 5.5),
        (3, "c3", "refunded", 99.0),
    ])
    out = mod.summarize_orders(df)
    assert out.shape == (2, 4)


def test_rule2_only_paid_rows_count():
    df = frame([
        (1, "c1", "paid", 10.0),
        (2, "c1", "refunded", 99.0),
    ])
    out = mod.summarize_orders(df)
    assert list(out["customer_id"]) == ["c1"]
    assert out["orders"].iloc[0] == 1
    assert out["revenue"].iloc[0] == 10.0
    assert out["max_order"].iloc[0] == 10.0


def test_rule3_named_aggregations():
    df = frame([
        (1, "c2", "paid", 10.0),
        (2, "c1", "paid", 5.5),
        (3, "c2", "paid", 2.25),
        (4, "c3", "refunded", 99.0),
        (5, "c1", "paid", 6.75),
    ])
    out = mod.summarize_orders(df).set_index("customer_id")
    assert out.loc["c2", "orders"] == 2
    assert out.loc["c2", "revenue"] == 12.25
    assert out.loc["c2", "max_order"] == 10.0
    assert out.loc["c1", "orders"] == 2
    assert out.loc["c1", "revenue"] == 12.25
    assert out.loc["c1", "max_order"] == 6.75


def test_rule3_revenue_rounded_to_two_places():
    df = frame([
        (1, "c7", "paid", 0.104),
        (2, "c7", "paid", 0.104),
    ])
    assert mod.summarize_orders(df)["revenue"].iloc[0] == 0.21


def test_rule4_exact_columns_and_customer_id_not_index():
    df = frame([(1, "c1", "paid", 4.0)])
    out = mod.summarize_orders(df)
    assert list(out.columns) == [
        "customer_id", "orders", "revenue", "max_order",
    ]
    assert out.index.equals(pd.RangeIndex(1))
    assert out["customer_id"].iloc[0] == "c1"


def test_rule4_sorted_by_revenue_descending():
    df = frame([
        (1, "c1", "paid", 4.0),
        (2, "c2", "paid", 30.0),
    ])
    out = mod.summarize_orders(df)
    assert list(out["customer_id"]) == ["c2", "c1"]


def test_rule5_no_paid_rows_empty_frame_with_the_columns():
    df = frame([
        (1, "c1", "refunded", 4.0),
        (2, "c2", "pending", 30.0),
    ])
    out = mod.summarize_orders(df)
    assert len(out) == 0
    assert list(out.columns) == [
        "customer_id", "orders", "revenue", "max_order",
    ]
    assert out.index.equals(pd.RangeIndex(0))


def test_edge_float_drift_rounds_clean():
    df = frame([
        (1, "c9", "paid", 0.1),
        (2, "c9", "paid", 0.2),
    ])
    assert mod.summarize_orders(df)["revenue"].iloc[0] == 0.3


def test_edge_refunded_only_customer_disappears():
    df = frame([
        (1, "c3", "refunded", 99.0),
        (2, "c1", "paid", 5.0),
    ])
    out = mod.summarize_orders(df)
    assert list(out["customer_id"]) == ["c1"]


def test_edge_revenue_tie_sorted_by_customer_id():
    df = frame([
        (1, "c2", "paid", 6.25),
        (2, "c1", "paid", 6.25),
    ])
    out = mod.summarize_orders(df)
    assert list(out["customer_id"]) == ["c1", "c2"]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/07-pandas/q18_named_agg.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q18.txt").read_bytes()
    assert done.stdout == expected
