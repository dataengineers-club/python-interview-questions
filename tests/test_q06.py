import copy
import subprocess
import sys
from pathlib import Path

from conftest import load

mod = load("chapters/04-cleaning-dedup-time/q06_latest_per_key.py")


def rec(i, c, ts):
    return {"ingest_id": i, "customer_id": c, "updated_at": ts}


class Once:
    """Iterable that counts how many times iteration is started."""

    def __init__(self, items):
        self._items = iter(items)
        self.iter_calls = 0

    def __iter__(self):
        self.iter_calls += 1
        return self

    def __next__(self):
        return next(self._items)


def test_rule1_iterates_the_input_once():
    data = Once([
        rec(1, 1, "2026-01-01T00:00:00Z"),
        rec(2, 1, "2026-01-03T00:00:00Z"),
        rec(3, 2, "2026-01-02T00:00:00Z"),
    ])
    out = mod.latest_per_key(data)
    assert data.iter_calls == 1
    assert out == [
        rec(2, 1, "2026-01-03T00:00:00Z"),
        rec(3, 2, "2026-01-02T00:00:00Z"),
    ]


def test_rule1_accepts_a_one_shot_generator():
    gen = (r for r in [
        rec(1, 1, "2026-01-01T00:00:00Z"),
        rec(2, 1, "2026-01-03T00:00:00Z"),
    ])
    assert mod.latest_per_key(gen) == [rec(2, 1, "2026-01-03T00:00:00Z")]


def test_rule2_returns_the_latest_record_per_key():
    out = mod.latest_per_key([
        rec(1, 101, "2026-01-02T00:00:00Z"),
        rec(2, 101, "2026-01-05T00:00:00Z"),
        rec(3, 101, "2026-01-03T00:00:00Z"),
        rec(4, 202, "2026-01-01T00:00:00Z"),
    ])
    assert out == [
        rec(2, 101, "2026-01-05T00:00:00Z"),
        rec(4, 202, "2026-01-01T00:00:00Z"),
    ]


def test_rule3_mixed_offsets_compare_as_instants():
    out = mod.latest_per_key([
        rec(1, 5, "2026-03-05T14:30:00+01:00"),
        rec(2, 5, "2026-03-05T14:00:00Z"),
    ])
    assert out == [rec(2, 5, "2026-03-05T14:00:00Z")]


def test_rule3_timestamp_without_offset_is_utc():
    out = mod.latest_per_key([
        rec(1, 6, "2026-03-05T15:00:00+02:00"),
        rec(2, 6, "2026-03-05T13:45:00"),
    ])
    assert out == [rec(2, 6, "2026-03-05T13:45:00")]


def test_rule4_equal_instants_larger_tie_wins():
    rows = [
        rec(1, 9, "2026-03-05T13:30:00Z"),
        rec(2, 9, "2026-03-05T14:30:00+01:00"),
    ]
    winner = rec(2, 9, "2026-03-05T14:30:00+01:00")
    assert mod.latest_per_key(rows) == [winner]
    rows.reverse()
    assert mod.latest_per_key(rows) == [winner]


def test_rule5_no_timestamp_never_beats_a_real_one():
    out = mod.latest_per_key([
        rec(5, 30, None),
        rec(6, 30, "2026-02-20T10:00:00"),
    ])
    assert out == [rec(6, 30, "2026-02-20T10:00:00")]


def test_rule5_without_any_timestamp_larger_tie_wins():
    rows = [
        {"ingest_id": 2, "customer_id": 31, "updated_at": None},
        {"ingest_id": 7, "customer_id": 31},
        {"ingest_id": 4, "customer_id": 31, "updated_at": ""},
    ]
    assert mod.latest_per_key(rows) == [{"ingest_id": 7, "customer_id": 31}]


def test_rule6_records_without_the_key_field_are_skipped():
    stray = {
        "ingest_id": 9,
        "city": "Rome",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    out = mod.latest_per_key([
        stray,
        rec(1, 40, "2026-01-01T00:00:00Z"),
        stray,
    ])
    assert out == [rec(1, 40, "2026-01-01T00:00:00Z")]


def test_rule7_output_is_sorted_by_key():
    out = mod.latest_per_key([
        rec(1, 300, "2026-01-01T00:00:00Z"),
        rec(2, 100, "2026-01-01T00:00:00Z"),
        rec(3, 200, "2026-01-01T00:00:00Z"),
    ])
    assert [r["customer_id"] for r in out] == [100, 200, 300]


def test_rule7_content_unchanged_and_input_not_mutated():
    rows = [
        rec(1, 50, "2026-01-01T00:00:00Z"),
        rec(2, 50, "2026-01-02T00:00:00Z"),
        rec(3, 51, None),
    ]
    snapshot = copy.deepcopy(rows)
    out = mod.latest_per_key(rows)
    assert rows == snapshot
    assert out == [
        rec(2, 50, "2026-01-02T00:00:00Z"),
        rec(3, 51, None),
    ]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/04-cleaning-dedup-time/q06_latest_per_key.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q06.txt").read_bytes()
    assert done.stdout == expected
