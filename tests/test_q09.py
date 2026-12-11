import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/04-cleaning-dedup-time/q09_daily_counts.py")

NY = "America/New_York"


def test_rule1_mixed_offsets_count_on_the_tz_calendar_date():
    # 2026-07-01T01:00:00+05:00 is 2026-06-30T20:00Z, 16:00 in New York.
    out = mod.daily_counts(["2026-07-01T01:00:00+05:00"], tz=NY)
    assert out == [(date(2026, 6, 30), 1)]


def test_rule1_timestamp_without_offset_is_utc():
    # 02:00Z on 2026-03-01 is 21:00 on 2026-02-28 in New York.
    out = mod.daily_counts(["2026-03-01T02:00:00"], tz=NY)
    assert out == [(date(2026, 2, 28), 1)]


def test_rule1_unparsable_string_raises_value_error_with_the_value():
    for bad in ("not-a-timestamp", "2026-13-01T00:00:00Z"):
        with pytest.raises(ValueError) as err:
            mod.daily_counts([bad])
        assert bad in str(err.value)


def test_rule1_empty_string_is_unparsable():
    with pytest.raises(ValueError):
        mod.daily_counts([""])


def test_rule1_accepts_a_one_shot_generator():
    gen = (t for t in ("2026-03-01T00:00:00Z", "2026-03-02T05:00:00Z"))
    out = mod.daily_counts(gen)
    assert out == [(date(2026, 3, 1), 1), (date(2026, 3, 2), 1)]


def test_rule2_counts_events_on_the_tz_calendar_date():
    # 20:00Z and 01:00Z are both the evening of 03-01 in New York.
    out = mod.daily_counts(
        ["2026-03-01T20:00:00Z", "2026-03-02T01:00:00Z"], tz=NY)
    assert out == [(date(2026, 3, 1), 2)]


def test_rule2_midnight_opens_the_new_day():
    out = mod.daily_counts(
        ["2026-03-01T04:59:59Z", "2026-03-01T05:00:00Z"], tz=NY)
    assert out == [(date(2026, 2, 28), 1), (date(2026, 3, 1), 1)]


def test_rule2_default_tz_is_utc():
    out = mod.daily_counts(["2026-03-01T23:30:00", "2026-03-02T00:30:00Z"])
    assert out == [(date(2026, 3, 1), 1), (date(2026, 3, 2), 1)]


def test_rule3_spring_forward_day_is_one_row():
    # 2026-03-08 has 23 hours in New York; both events land on it.
    out = mod.daily_counts(
        ["2026-03-08T05:00:00Z", "2026-03-08T06:00:00Z"], tz=NY)
    assert out == [(date(2026, 3, 8), 2)]


def test_rule3_fall_back_day_is_one_row():
    # The 01:30 wall time happens twice on 2026-11-01 in New York.
    out = mod.daily_counts(
        ["2026-11-01T05:30:00Z", "2026-11-01T06:30:00Z"], tz=NY)
    assert out == [(date(2026, 11, 1), 2)]


def test_rule4_none_bounds_come_from_the_data():
    out = mod.daily_counts(
        ["2026-03-04T12:00:00Z", "2026-03-01T12:00:00Z",
         "2026-03-02T12:00:00Z"])
    assert out == [(date(2026, 3, 1), 1), (date(2026, 3, 2), 1),
                   (date(2026, 3, 3), 0), (date(2026, 3, 4), 1)]


def test_rule4_one_bound_given_one_from_the_data():
    out = mod.daily_counts(
        ["2026-03-01T12:00:00Z", "2026-03-05T12:00:00Z"],
        end=date(2026, 3, 6))
    assert out == [(date(2026, 3, 1), 1), (date(2026, 3, 2), 0),
                   (date(2026, 3, 3), 0), (date(2026, 3, 4), 0),
                   (date(2026, 3, 5), 1), (date(2026, 3, 6), 0)]


def test_rule4_given_range_fills_zero_days():
    out = mod.daily_counts(["2026-03-05T12:00:00Z"],
                           start=date(2026, 3, 1), end=date(2026, 3, 4))
    assert out == [(date(2026, 3, d), 0) for d in range(1, 5)]


def test_rule4_events_outside_the_range_are_ignored():
    out = mod.daily_counts(
        ["2026-02-01T00:00:00Z", "2026-03-02T12:00:00Z",
         "2026-04-01T00:00:00Z"],
        start=date(2026, 3, 1), end=date(2026, 3, 3))
    assert out == [(date(2026, 3, 1), 0), (date(2026, 3, 2), 1),
                   (date(2026, 3, 3), 0)]


def test_rule4_no_data_and_no_range_is_empty():
    assert mod.daily_counts([]) == []


def test_rule4_no_data_with_a_full_range_fills_zeros():
    out = mod.daily_counts([], start=date(2026, 3, 1),
                           end=date(2026, 3, 2))
    assert out == [(date(2026, 3, 1), 0), (date(2026, 3, 2), 0)]


def test_rule4_no_data_with_one_bound_only_is_empty():
    assert mod.daily_counts([], start=date(2026, 3, 1)) == []
    assert mod.daily_counts([], end=date(2026, 3, 1)) == []


def test_rule4_start_after_end_raises():
    with pytest.raises(ValueError):
        mod.daily_counts(["2026-03-01T00:00:00Z"],
                         start=date(2026, 3, 2), end=date(2026, 3, 1))


def test_rule4_start_after_end_raises_with_no_data():
    with pytest.raises(ValueError):
        mod.daily_counts([], start=date(2026, 3, 2),
                         end=date(2026, 3, 1))


def test_rule4_filled_end_before_given_start_raises():
    # end fills to the latest local date, 03-01, which is before start.
    with pytest.raises(ValueError):
        mod.daily_counts(["2026-03-01T00:00:00Z"], start=date(2026, 3, 5))


def test_rule5_output_is_date_count_tuples_sorted_by_date():
    out = mod.daily_counts(
        ["2026-03-03T13:00:00Z", "2026-03-01T12:00:00Z",
         "2026-03-03T12:00:00Z"])
    assert out == [(date(2026, 3, 1), 1), (date(2026, 3, 2), 0),
                   (date(2026, 3, 3), 2)]
    assert all(isinstance(day, date) for day, _ in out)
    assert all(isinstance(n, int) for _, n in out)


@pytest.mark.parametrize("raw", [1_700_000_000, None, b"2026-03-01"])
def test_c29_non_string_timestamp_raises_value_error(raw):
    """Regression (C29): was TypeError from fromisoformat."""
    with pytest.raises(ValueError, match="bad timestamp"):
        mod.daily_counts([raw])


def test_demo_data_in_new_york_matches_the_expected_rows():
    out = mod.daily_counts(mod.TS, tz=NY)
    assert out == [
        (date(2026, 3, 7), 1),
        (date(2026, 3, 8), 2),
        (date(2026, 3, 9), 1),
        (date(2026, 3, 10), 0),
        (date(2026, 3, 11), 1),
    ]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/04-cleaning-dedup-time/q09_daily_counts.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q09.txt").read_bytes()
    assert done.stdout == expected


def test_g70_range_ending_on_date_max_does_not_overflow():
    out = mod.daily_counts([], start=date.max, end=date.max)
    assert out == [(date.max, 0)]
