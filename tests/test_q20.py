import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from conftest import load

mod = load("chapters/07-pandas/q20_latest_pandas.py")


def updates(rows):
    return pd.DataFrame(
        rows,
        columns=["ingest_id", "customer_id", "city", "updated_at"],
    )


def test_rule1_mixed_offsets_become_one_utc_instant():
    df = updates([
        (1, 7, "Lisbon", "2026-03-05T14:30:00+01:00"),
        (2, 7, "Braga", "2026-03-05T13:30:00Z"),
        (3, 7, "Ave", "2026-03-05T15:30:00+02:00"),
    ])
    out = mod.latest_per_key(df)
    assert out["updated_at"].tolist() == [
        pd.Timestamp("2026-03-05 13:30:00", tz="UTC"),
    ]
    assert str(out["updated_at"].dtype).endswith(", UTC]")


def test_rule1_timestamp_without_offset_is_utc():
    df = updates([
        (1, 8, "Lisbon", "2026-03-05T14:30:00+01:00"),
        (2, 8, "Setubal", "2026-03-05T14:00:00"),
    ])
    out = mod.latest_per_key(df)
    assert out["ingest_id"].tolist() == [2]
    assert out["updated_at"].iloc[0] == pd.Timestamp(
        "2026-03-05 14:00:00", tz="UTC"
    )


def test_rule1_missing_timestamp_rows_are_dropped():
    df = updates([
        (1, 9, "Porto", None),
        (2, 9, "Braga", "2026-03-05T13:30:00Z"),
        (3, 10, "Faro", None),
    ])
    out = mod.latest_per_key(df)
    assert out["customer_id"].tolist() == [9]
    assert out["ingest_id"].tolist() == [2]


def test_rule2_latest_instant_wins_per_key():
    df = updates([
        (1, 11, "Lisbon", "2026-03-01T09:00:00Z"),
        (2, 11, "Porto", "2026-03-05T12:00:00Z"),
        (3, 11, "Ave", "2026-03-03T09:00:00Z"),
        (4, 12, "Bonn", "2026-02-20T10:00:00Z"),
    ])
    out = mod.latest_per_key(df)
    assert list(zip(out["ingest_id"], out["customer_id"])) == [
        (2, 11), (4, 12),
    ]


def test_rule2_equal_instants_larger_tie_wins():
    df = updates([
        (1, 13, "Lisbon", "2026-03-05T14:30:00+01:00"),
        (2, 13, "Porto", "2026-03-05T13:30:00Z"),
        (4, 13, "Braga", "2026-03-05T15:30:00+02:00"),
    ])
    out = mod.latest_per_key(df)
    assert out["ingest_id"].tolist() == [4]
    assert out["city"].tolist() == ["Braga"]


def test_rule3_result_does_not_depend_on_row_order():
    rows = [
        (4, 13, "Braga", "2026-03-05T13:30:00+00:00"),
        (1, 13, "Lisbon", "2026-03-05T14:30:00+01:00"),
        (2, 13, "Porto", "2026-03-05T13:30:00Z"),
    ]
    out = mod.latest_per_key(updates(rows))
    assert out["ingest_id"].tolist() == [4]
    rows.reverse()
    out = mod.latest_per_key(updates(rows))
    assert out["ingest_id"].tolist() == [4]


def test_rule4_original_columns_and_utc_datetime():
    df = updates([
        (1, 14, "Lisbon", "2026-03-05T14:30:00+01:00"),
    ])
    out = mod.latest_per_key(df)
    assert list(out.columns) == [
        "ingest_id", "customer_id", "city", "updated_at",
    ]
    assert str(out["updated_at"].dtype).endswith(", UTC]")
    assert out["updated_at"].iloc[0] == pd.Timestamp(
        "2026-03-05 13:30:00", tz="UTC"
    )


def test_rule4_sorted_by_key_with_fresh_index():
    df = updates([
        (1, 30, "Oslo", "2026-01-01T00:00:00Z"),
        (2, 10, "Bonn", "2026-01-01T00:00:00Z"),
        (3, 20, "Leeds", "2026-01-01T00:00:00Z"),
    ])
    out = mod.latest_per_key(df)
    assert out["customer_id"].tolist() == [10, 20, 30]
    assert list(out.index) == list(range(len(out)))


def test_rule4_input_frame_is_not_modified():
    df = updates([
        (1, 40, "Lisbon", "2026-03-05T14:30:00+01:00"),
        (2, 41, "Porto", None),
    ])
    before = df.copy(deep=True)
    mod.latest_per_key(df)
    pd.testing.assert_frame_equal(df, before)


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/07-pandas/q20_latest_pandas.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q20.txt").read_bytes()
    assert done.stdout == expected


def test_g64_null_tie_raises_instead_of_winning():
    # sort_values puts NaN last, so a null ingest_id used to win the tie
    df = updates([
        (7, 50, "valid", "2026-03-05T13:30:00Z"),
        (None, 50, "null-id", "2026-03-05T13:30:00Z"),
    ])
    with pytest.raises(ValueError, match="1 row.*null or repeated"):
        mod.latest_per_key(df)


def test_g65_repeated_tie_within_a_key_raises():
    rows = [
        (4, 51, "A", "2026-03-05T13:30:00Z"),
        (4, 51, "B", "2026-03-05T13:30:00Z"),
    ]
    with pytest.raises(ValueError, match="2 row.*ingest_id"):
        mod.latest_per_key(updates(rows))


def test_g65_same_tie_on_different_keys_is_fine():
    # one load stamps one ingest_id on many customers
    df = updates([
        (4, 52, "A", "2026-03-05T13:30:00Z"),
        (4, 53, "B", "2026-03-05T13:30:00Z"),
        (5, None, "C", None),
    ])
    out = mod.latest_per_key(df)
    assert out["city"].tolist() == ["A", "B"]


def test_g64_null_tie_on_a_dropped_row_is_ignored():
    df = updates([
        (None, 54, "no time", None),
        (2, 54, "Braga", "2026-03-05T13:30:00Z"),
    ])
    assert mod.latest_per_key(df)["city"].tolist() == ["Braga"]
