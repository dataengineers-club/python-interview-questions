import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/04-cleaning-dedup-time/q08_sessionize.py")


def ev(user, ts):
    return {"user_id": user, "ts": ts, "event": "view"}


def dt(hour, minute=0):
    return datetime(2026, 3, 1, hour, minute, tzinfo=UTC)


def test_rule1_mixed_offsets_compare_as_instants():
    out = mod.sessionize([
        ev("u", "2026-03-01T10:31:00+02:00"),
        ev("u", "2026-03-01T09:00:00Z"),
    ])
    assert out == [{
        "session_id": "u-1", "user_id": "u",
        "start": dt(8, 31), "end": dt(9), "events": 2,
        "duration_s": 29 * 60,
    }]


def test_rule1_timestamp_without_offset_is_utc():
    out = mod.sessionize([
        ev("u", "2026-03-01T10:00:00Z"),
        ev("u", "2026-03-01T10:30:00"),
    ])
    assert out == [{
        "session_id": "u-1", "user_id": "u",
        "start": dt(10), "end": dt(10, 30), "events": 2,
        "duration_s": 30 * 60,
    }]


def test_rule1_skips_missing_none_and_empty_ts():
    out = mod.sessionize([
        ev("u", None),
        {"user_id": "u", "event": "view"},
        ev("u", ""),
        ev("u", "2026-03-01T09:00:00Z"),
    ])
    assert out == [{
        "session_id": "u-1", "user_id": "u",
        "start": dt(9), "end": dt(9), "events": 1,
        "duration_s": 0,
    }]


def test_rule1_a_user_with_no_valid_ts_gets_no_session():
    out = mod.sessionize([
        ev("u1", None),
        ev("u1", ""),
        ev("u2", "2026-03-01T09:00:00Z"),
    ])
    assert [s["user_id"] for s in out] == ["u2"]


def test_rule1_accepts_a_one_shot_generator():
    gen = (ev("u", t) for t in (
        "2026-03-01T09:00:00Z", "2026-03-01T09:31:00Z"))
    out = mod.sessionize(gen)
    assert [s["events"] for s in out] == [1, 1]


def test_rule1_empty_input_returns_no_sessions():
    assert mod.sessionize([]) == []


def test_rule2_orders_each_user_by_instant():
    out = mod.sessionize([
        ev("u", "2026-03-01T10:00:00Z"),
        ev("u", "2026-03-01T09:00:00Z"),
        ev("u", "2026-03-01T09:00:00+00:00"),
        ev("u", "2026-03-01T10:31:00Z"),
    ])
    assert [(s["start"], s["end"], s["events"]) for s in out] == [
        (dt(9), dt(9), 2),
        (dt(10), dt(10), 1),
        (dt(10, 31), dt(10, 31), 1),
    ]


def test_rule3_a_gap_of_exactly_gap_minutes_stays():
    out = mod.sessionize([
        ev("u", "2026-03-01T09:00:00Z"),
        ev("u", "2026-03-01T09:30:00Z"),
    ])
    assert len(out) == 1
    assert out[0]["events"] == 2


def test_rule3_a_gap_one_second_over_splits():
    out = mod.sessionize([
        ev("u", "2026-03-01T09:00:00Z"),
        ev("u", "2026-03-01T09:30:01Z"),
    ])
    assert [s["events"] for s in out] == [1, 1]


def test_rule3_equal_timestamps_share_a_session():
    out = mod.sessionize([
        ev("u", "2026-03-01T09:00:00Z"),
        ev("u", "2026-03-01T10:00:00+01:00"),
    ])
    assert len(out) == 1
    assert out[0]["events"] == 2
    assert out[0]["duration_s"] == 0


def test_rule4_rows_have_the_specified_shape():
    out = mod.sessionize([
        ev("u1", "2026-03-01T09:00:00Z"),
        ev("u1", "2026-03-01T09:20:00Z"),
    ])
    assert out == [{
        "session_id": "u1-1", "user_id": "u1",
        "start": dt(9), "end": dt(9, 20), "events": 2,
        "duration_s": 20 * 60,
    }]
    assert out[0]["start"].tzinfo is UTC
    assert out[0]["end"].tzinfo is UTC


def test_rule4_n_counts_from_1_per_user():
    out = mod.sessionize([
        ev("u1", "2026-03-01T09:00:00Z"),
        ev("u1", "2026-03-01T09:31:00Z"),
        ev("u2", "2026-03-01T09:00:00Z"),
        ev("u2", "2026-03-01T09:31:00Z"),
    ])
    assert [s["session_id"] for s in out] == [
        "u1-1", "u1-2", "u2-1", "u2-2",
    ]


def test_rule4_one_event_session_has_zero_duration():
    out = mod.sessionize([ev("u", "2026-03-01T09:00:00Z")])
    assert out[0]["events"] == 1
    assert out[0]["duration_s"] == 0


def test_rule5_sorted_by_user_then_start():
    out = mod.sessionize([
        ev("u2", "2026-03-01T11:00:00Z"),
        ev("u1", "2026-03-01T10:00:00Z"),
        ev("u1", "2026-03-01T09:00:00Z"),
    ])
    assert [s["session_id"] for s in out] == ["u1-1", "u1-2", "u2-1"]


def test_rule5_user_ids_sort_as_strings():
    out = mod.sessionize([
        ev("u2", "2026-03-01T09:00:00Z"),
        ev("u10", "2026-03-01T09:00:00Z"),
    ])
    assert [s["user_id"] for s in out] == ["u10", "u2"]


def test_rule6_gap_minutes_le_zero_raises():
    for bad in (0, -5):
        with pytest.raises(ValueError):
            mod.sessionize([ev("u", "2026-03-01T09:00:00Z")], bad)


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/04-cleaning-dedup-time/q08_sessionize.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q08.txt").read_bytes()
    assert done.stdout == expected
