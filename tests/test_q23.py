import csv
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from conftest import load

mod = load("chapters/07-pandas/q23_chunked.py")

ROOT = Path(__file__).resolve().parents[1]
HEADER = ["order_id", "country", "status", "amount"]
DTYPES = {"country": "str", "status": "str", "amount": "float64"}

ROWS = [
    (0, "BR", "paid", 100.0),
    (1, "US", "paid", 40.0),
    (2, "BR", "refunded", 99.0),
    (3, "MX", "paid", 10.126),
    (4, "US", "paid", 60.0),
    (5, "DE", "paid", 20.0),
    (6, "BR", "paid", 30.0),
    (7, "MX", "refunded", 11.0),
]


def write_csv(path, header, rows):
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def full_load_reference(path):
    """The same report with the whole file loaded in one read."""
    whole = pd.read_csv(
        path, usecols=["country", "status", "amount"], dtype=DTYPES
    )
    paid = whole[whole["status"] == "paid"]
    out = paid.groupby("country", as_index=False).agg(
        orders=("amount", "size"), revenue=("amount", "sum")
    )
    out["avg_order"] = out["revenue"] / out["orders"]
    out["revenue"] = out["revenue"].round(2)
    out["avg_order"] = out["avg_order"].round(2)
    return out.sort_values(
        ["revenue", "country"], ascending=[False, True],
        ignore_index=True,
    )


def test_rule1_read_uses_chunksize_usecols_and_dtypes(
    tmp_path, monkeypatch,
):
    path = tmp_path / "orders.csv"
    write_csv(path, HEADER, ROWS)
    seen = {}
    real = pd.read_csv

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(pd, "read_csv", spy)
    mod.revenue_by_country_chunked(path, chunksize=5)
    assert seen["chunksize"] == 5
    assert seen["usecols"] == ["country", "status", "amount"]
    assert seen["dtype"] == DTYPES


def test_rule1_result_keeps_declared_dtypes(tmp_path):
    path = tmp_path / "orders.csv"
    write_csv(path, HEADER, ROWS)
    out = mod.revenue_by_country_chunked(path)
    assert str(out["country"].dtype) == "str"
    assert str(out["orders"].dtype) == "int64"
    assert str(out["revenue"].dtype) == "float64"
    assert str(out["avg_order"].dtype) == "float64"


def test_rule1_extra_columns_are_never_parsed(tmp_path):
    narrow = tmp_path / "narrow.csv"
    wide = tmp_path / "wide.csv"
    write_csv(narrow, HEADER, ROWS)
    write_csv(wide, HEADER + ["note"],
              [row + ("junk",) for row in ROWS])
    narrow_out = mod.revenue_by_country_chunked(narrow)
    wide_out = mod.revenue_by_country_chunked(wide)
    pd.testing.assert_frame_equal(narrow_out, wide_out)


def test_rule2_partials_sum_across_chunk_boundaries(tmp_path):
    path = tmp_path / "orders.csv"
    write_csv(path, HEADER, ROWS)
    out = mod.revenue_by_country_chunked(path, chunksize=3)
    truth = {
        "BR": (2, 130.0),
        "US": (2, 100.0),
        "DE": (1, 20.0),
        "MX": (1, 10.13),
    }
    got = out.set_index("country")[["orders", "revenue"]]
    for country, (orders, revenue) in truth.items():
        assert got.loc[country, "orders"] == orders
        assert got.loc[country, "revenue"] == pytest.approx(revenue)


def test_rule2_avg_order_weights_orders_not_chunks(tmp_path):
    path = tmp_path / "orders.csv"
    rows = [
        (0, "X", "refunded", 1.0),
        (1, "X", "refunded", 1.0),
        (2, "X", "refunded", 1.0),
        (3, "X", "paid", 100.0),
        (4, "X", "paid", 0.0),
        (5, "X", "paid", 0.0),
        (6, "X", "paid", 0.0),
        (7, "X", "refunded", 5.0),
    ]
    write_csv(path, HEADER, rows)
    out = mod.revenue_by_country_chunked(path, chunksize=4)
    assert out["orders"].tolist() == [4]
    assert out["revenue"].tolist() == [100.0]
    assert out["avg_order"].tolist() == [25.0]


def test_rule3_columns_rounding_sort_and_fresh_index(tmp_path):
    path = tmp_path / "orders.csv"
    write_csv(path, HEADER, ROWS)
    out = mod.revenue_by_country_chunked(path)
    expected = pd.DataFrame({
        "country": ["BR", "US", "DE", "MX"],
        "orders": [2, 2, 1, 1],
        "revenue": [130.0, 100.0, 20.0, 10.13],
        "avg_order": [65.0, 50.0, 20.0, 10.13],
    })
    pd.testing.assert_frame_equal(out, expected)


def test_rule3_revenue_tie_sorts_by_country_ascending(tmp_path):
    path = tmp_path / "orders.csv"
    rows = [
        (0, "CC", "paid", 5.0),
        (1, "AA", "paid", 5.0),
        (2, "BB", "paid", 5.0),
    ]
    write_csv(path, HEADER, rows)
    out = mod.revenue_by_country_chunked(path)
    assert out["country"].tolist() == ["AA", "BB", "CC"]
    assert list(out.index) == [0, 1, 2]


def test_rule3_no_paid_rows_returns_empty_frame(tmp_path):
    refunded = tmp_path / "refunded.csv"
    write_csv(refunded, HEADER, [
        (0, "BR", "refunded", 1.0),
        (1, "US", "refunded", 2.0),
    ])
    out = mod.revenue_by_country_chunked(refunded)
    assert len(out) == 0
    assert list(out.columns) == [
        "country", "orders", "revenue", "avg_order",
    ]

    header_only = tmp_path / "header_only.csv"
    write_csv(header_only, HEADER, [])
    out = mod.revenue_by_country_chunked(header_only)
    assert len(out) == 0
    assert list(out.columns) == [
        "country", "orders", "revenue", "avg_order",
    ]


def fee_frame():
    return pd.DataFrame({
        "status": ["paid", "paid", "paid", "refunded",
                   "pending", "paid"],
        "amount": [100.0, 14.5, 15.5, 99.0, 50.0, 0.0],
    })


def test_rule4_fee_slow_charges_percent_or_floor():
    fees = mod.fee_slow(fee_frame())
    assert fees.tolist() == [2.0, 0.30, 0.31, 0.0, 0.0, 0.30]


def test_rule4_fee_fast_matches_fee_slow():
    df = fee_frame()
    slow = mod.fee_slow(df)
    fast = mod.fee_fast(df)
    pd.testing.assert_series_equal(slow, fast, check_names=False)
    assert str(fast.dtype) == "float64"
    assert list(fast.index) == list(df.index)


def test_rule5_chunked_equals_full_load(tmp_path):
    path = tmp_path / "orders.csv"
    countries = ["BR", "DE", "MX", "US"]
    rows = []
    for i in range(25):
        if i % 7 == 0:
            status = "refunded"
        else:
            status = "paid"
        rows.append(
            (i, countries[i % 4], status, (i % 11) + 0.5)
        )
    write_csv(path, HEADER, rows)
    out = mod.revenue_by_country_chunked(path, chunksize=2)
    pd.testing.assert_frame_equal(out, full_load_reference(path))
    single = mod.revenue_by_country_chunked(path, chunksize=10_000)
    pd.testing.assert_frame_equal(out, single)


def test_edge_round_once_at_the_end(tmp_path):
    path = tmp_path / "orders.csv"
    write_csv(path, HEADER, [
        (0, "X", "paid", 0.004),
        (1, "X", "paid", 0.004),
    ])
    out = mod.revenue_by_country_chunked(path, chunksize=1)
    assert out["revenue"].tolist() == [0.01]
    assert out["avg_order"].tolist() == [0.0]


def test_edge_fee_floor_when_two_percent_rounds_low():
    df = pd.DataFrame({
        "status": ["paid", "paid", "paid"],
        "amount": [14.5, 15.0, 15.5],
    })
    assert mod.fee_slow(df).tolist() == [0.30, 0.30, 0.31]
    assert mod.fee_fast(df).tolist() == [0.30, 0.30, 0.31]


def test_g2_half_cent_fee_agrees_between_slow_and_fast():
    """G2: Python round(0.345..., 2) is 0.35 but Series.round gives
    0.34; both versions now round half up in whole cents."""
    df = pd.DataFrame({
        "status": ["paid"] * 6,
        "amount": [17.25, 17.75, 16.25, 0.25, 33.33, 1234.75],
    })
    slow = mod.fee_slow(df)
    fast = mod.fee_fast(df)
    pd.testing.assert_series_equal(slow, fast, check_names=False)
    assert slow.tolist() == [0.35, 0.36, 0.33, 0.30, 0.67, 24.70]


def test_g2_fee_versions_agree_on_every_cent_amount():
    amounts = [c / 100 for c in range(0, 50_001)]
    df = pd.DataFrame({"status": "paid", "amount": amounts})
    pd.testing.assert_series_equal(
        mod.fee_slow(df), mod.fee_fast(df), check_names=False
    )


def test_g4_running_total_never_holds_more_than_one_row_per_country(
    tmp_path, monkeypatch,
):
    """G4: memory is one chunk plus one row per country, not one
    partial per chunk kept until the end."""
    path = tmp_path / "orders.csv"
    countries = ["BR", "DE", "MX", "US"]
    write_csv(path, HEADER, [
        (i, countries[i % 4], "paid", 1.5) for i in range(400)
    ])
    sizes = []
    real = pd.concat

    def spy(frames, *args, **kwargs):
        frames = list(frames)
        sizes.append([len(f) for f in frames])
        return real(frames, *args, **kwargs)

    monkeypatch.setattr(pd, "concat", spy)
    out = mod.revenue_by_country_chunked(path, chunksize=8)
    assert len(sizes) == 49  # one merge per chunk after the first
    assert all(len(s) == 2 and max(s) <= 4 for s in sizes)
    assert out["orders"].tolist() == [100, 100, 100, 100]


def test_demo_stdout_matches_expected_file():
    script = ROOT / "chapters/07-pandas/q23_chunked.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = ROOT / "tests" / "expected" / "q23.txt"
    assert done.stdout == expected.read_bytes()
