import subprocess
import sys
from pathlib import Path

import pandas as pd

from conftest import load

mod = load("chapters/07-pandas/q21_windows.py")


def events(rows):
    return pd.DataFrame(rows, columns=["user_id", "ts", "amount"])


def test_rule1_any_offset_converts_to_one_utc_instant():
    df = events([
        ("a", "2026-03-08T00:00:00+01:00", 1.0),
        ("a", "2026-03-08T00:00:00Z", 2.0),
    ])
    out = mod.add_windows(df)
    assert str(out["ts"].dtype).endswith(", UTC]")
    assert out["ts"].iloc[0] == pd.Timestamp(
        "2026-03-07 23:00:00", tz="UTC"
    )


def test_rule1_timestamp_without_offset_is_utc():
    df = events([
        ("a", "2026-03-01T02:00:00", 1.0),
        ("a", "2026-03-01T01:00:00Z", 2.0),
    ])
    out = mod.add_windows(df)
    assert out["amount"].tolist() == [2.0, 1.0]
    assert out["ts"].iloc[0] == pd.Timestamp(
        "2026-03-01 01:00:00", tz="UTC"
    )


def test_rule2_sorted_by_user_then_ts_with_fresh_index():
    df = events([
        ("b", "2026-03-02T00:00:00Z", 1.0),
        ("a", "2026-03-05T00:00:00Z", 2.0),
        ("a", "2026-03-01T00:00:00Z", 3.0),
    ])
    out = mod.add_windows(df)
    assert out["user_id"].tolist() == ["a", "a", "b"]
    assert out["amount"].tolist() == [3.0, 2.0, 1.0]
    assert list(out.index) == [0, 1, 2]


def test_rule2_equal_instants_keep_input_order():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 1.0),
        ("a", "2026-03-01T01:00:00+01:00", 2.0),
        ("a", "2026-03-01T00:00:00+00:00", 3.0),
    ])
    out = mod.add_windows(df)
    assert out["amount"].tolist() == [1.0, 2.0, 3.0]


def test_rule2_input_frame_is_not_modified():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 1.0),
        ("b", "2026-03-02T00:00:00Z", 2.0),
    ])
    before = df.copy(deep=True)
    mod.add_windows(df)
    pd.testing.assert_frame_equal(df, before)


def test_result_columns_in_order():
    df = events([("a", "2026-03-01T00:00:00Z", 1.0)])
    out = mod.add_windows(df)
    assert list(out.columns) == [
        "user_id", "ts", "amount", "rank",
        "running_total", "rolling_7d",
    ]


def test_rule3_rank_within_user_largest_first():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 10.0),
        ("a", "2026-03-02T00:00:00Z", 20.0),
        ("a", "2026-03-03T00:00:00Z", 10.0),
        ("a", "2026-03-04T00:00:00Z", 1.0),
        ("b", "2026-03-01T00:00:00Z", 5.0),
    ])
    out = mod.add_windows(df)
    assert out["rank"].tolist() == [2, 1, 2, 4, 1]
    assert out["rank"].dtype == "int64"


def test_rule3_ties_share_the_lowest_rank_and_skip():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 20.0),
        ("a", "2026-03-02T00:00:00Z", 20.0),
        ("a", "2026-03-03T00:00:00Z", 10.0),
    ])
    out = mod.add_windows(df)
    assert out["rank"].tolist() == [1, 1, 3]


def test_rule4_running_total_within_user_in_time_order():
    df = events([
        ("a", "2026-03-05T00:00:00Z", 20.0),
        ("a", "2026-03-01T00:00:00Z", 10.0),
        ("b", "2026-03-01T00:00:00Z", 5.0),
    ])
    out = mod.add_windows(df)
    assert out["running_total"].tolist() == [10.0, 30.0, 5.0]


def test_rule5_rolling_7d_sums_seven_days_per_user():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 10.0),
        ("a", "2026-03-06T12:00:00Z", 2.0),
        ("b", "2026-03-01T00:00:00Z", 5.0),
        ("a", "2026-03-07T12:00:00Z", 1.0),
    ])
    out = mod.add_windows(df)
    assert out["rolling_7d"].tolist() == [10.0, 12.0, 13.0, 5.0]


def test_edge_row_exactly_seven_days_old_leaves_window():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 10.0),
        ("a", "2026-03-08T00:00:00Z", 1.0),
    ])
    out = mod.add_windows(df)
    assert out["rolling_7d"].tolist() == [10.0, 1.0]


def test_edge_quiet_week_window_holds_only_current_row():
    df = events([
        ("a", "2026-03-01T00:00:00Z", 10.0),
        ("a", "2026-03-20T00:00:00Z", 2.0),
    ])
    out = mod.add_windows(df)
    assert out["rolling_7d"].tolist() == [10.0, 2.0]
    assert out["running_total"].tolist() == [10.0, 12.0]


def test_edge_offset_row_lands_on_its_true_instant():
    df = events([
        ("a", "2026-03-08T00:00:00Z", 2.0),
        ("a", "2026-03-08T00:00:00+01:00", 1.0),
    ])
    out = mod.add_windows(df)
    assert out["amount"].tolist() == [1.0, 2.0]
    assert out["rolling_7d"].tolist() == [1.0, 3.0]


def test_c23_null_user_id_raises_a_clear_value_error():
    """Regression (C23): was IntCastingNaNError from astype."""
    import pytest

    df = events([
        ("a", "2026-03-01T00:00:00Z", 1.0),
        (None, "2026-03-01T00:00:00Z", 2.0),
    ])
    with pytest.raises(ValueError, match="1 row"):
        mod.add_windows(df)


def test_c9_running_total_is_row_by_row_like_sql_rows_frame():
    """C9: cumsum matches ROWS BETWEEN UNBOUNDED PRECEDING AND
    CURRENT ROW, not the default RANGE frame (which adds peers)."""
    import sqlite3

    df = events([
        ("a", "2026-03-01T00:00:00Z", 1.0),
        ("a", "2026-03-01T00:00:00Z", 2.0),
    ])
    out = mod.add_windows(df)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE e (pos INT, u TEXT, ts TEXT, amt REAL)")
    conn.executemany("INSERT INTO e VALUES (?, ?, ?, ?)",
                     [(0, "a", "t", 1.0), (1, "a", "t", 2.0)])
    rows_frame = [r[0] for r in conn.execute(
        "SELECT SUM(amt) OVER (PARTITION BY u ORDER BY ts, pos "
        "ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) "
        "FROM e ORDER BY pos")]
    range_default = [r[0] for r in conn.execute(
        "SELECT SUM(amt) OVER (PARTITION BY u ORDER BY ts) "
        "FROM e ORDER BY pos")]
    conn.close()
    assert out["running_total"].tolist() == rows_frame == [1.0, 3.0]
    assert range_default == [3.0, 3.0]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/07-pandas/q21_windows.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q21.txt").read_bytes()
    assert done.stdout == expected


def test_g5_equal_instants_count_row_by_row_in_the_rolling_sum():
    """G5: rolling("7D") adds rows at the same instant one at a
    time, like cumsum; the stated rule says so explicitly."""
    df = events([
        ("a", "2026-03-01T00:00:00Z", 2.0),
        ("a", "2026-03-01T00:00:00Z", 3.0),
    ])
    out = mod.add_windows(df)
    assert out["rolling_7d"].tolist() == [2.0, 5.0]
    assert out["running_total"].tolist() == [2.0, 5.0]


def test_g56_demo_output_fits_the_printed_code_block():
    """G56: the 6x9 code block holds about 69 monospace characters;
    the demo table used to print 74 and wrapped in the PDF."""
    root = Path(__file__).resolve().parents[1]
    text = (root / "tests" / "expected" / "q21.txt").read_text()
    assert max(len(line) for line in text.splitlines()) <= 69


def test_g37_ties_keep_input_position_whatever_the_index():
    # kind= does not apply to a multi-column sort; position is a key
    rows = [("a", "2026-03-01T00:00:00Z", float(i)) for i in range(40)]
    df = events(rows)
    df.index = [7] * 40  # labels say nothing about input order
    out = mod.add_windows(df)
    assert out["amount"].tolist() == [float(i) for i in range(40)]
    assert out.index.name is None
    assert "pos" not in out.columns
