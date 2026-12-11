"""Regression tests for the Q30 code-reading round (finding C4)."""

from conftest import load

good = load("chapters/09-validation-testing/q30_window_sum.py")
buggy = load("chapters/09-validation-testing/q30_window_sum_buggy.py")

S, E = "2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z"


def test_c4_plus_one_hour_offset_at_start_is_kept_even_as_text():
    """01:00+01:00 is the start instant, and it also sorts inside."""
    row = [{"ts": "2026-03-01T01:00:00+01:00", "amount": 5}]
    assert S <= row[0]["ts"] < E
    assert good.window_sum(row, S, E) == 5
    assert buggy.window_sum(row, S, E) == 5


def test_c4_minus_one_hour_offset_is_dropped_by_text_order():
    """23:30-01:00 on Feb 28 is 00:30Z on Mar 1: inside the window."""
    row = [{"ts": "2026-02-28T23:30:00-01:00", "amount": 5}]
    assert row[0]["ts"] < S
    assert good.window_sum(row, S, E) == 5
    assert buggy.window_sum(row, S, E) == 0
