import os
import subprocess
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/03-core-python/q02_composite_keys.py")


def test_rule1_groups_events_by_utc_day():
    events = [
        {"user_id": "u1", "ts": "2026-03-01T23:30:00-02:00"},
        {"user_id": "u1", "ts": "2026-03-02T00:10:00Z"},
        {"user_id": "u2", "ts": "2026-03-01T08:00:00"},
        {"user_id": "u1", "ts": "2026-03-01T12:00:00Z"},
    ]
    out = mod.count_by_user_day(events)
    assert out == {
        ("u1", date(2026, 3, 1)): 1,
        ("u1", date(2026, 3, 2)): 2,
        ("u2", date(2026, 3, 1)): 1,
    }


def test_rule1_accepts_any_iterable_of_events():
    events = [
        {"user_id": "u1", "ts": "2026-03-01T12:00:00Z"},
        {"user_id": "u1", "ts": "2026-03-01T15:00:00Z"},
    ]
    gen = (event for event in events)
    assert mod.count_by_user_day(gen) == {
        ("u1", date(2026, 3, 1)): 2
    }


def test_rule1_returns_a_plain_dict_of_tuples_and_dates():
    out = mod.count_by_user_day(
        [{"user_id": "u1", "ts": "2026-03-01T12:00:00Z"}]
    )
    assert type(out) is dict
    [key] = out
    assert key == ("u1", date(2026, 3, 1))
    assert type(key[1]) is date
    assert out[key] == 1


def test_rule1_naive_timestamp_is_utc_not_server_time():
    saved = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    try:
        out = mod.count_by_user_day(
            [{"user_id": "u1", "ts": "2026-03-01T23:30:00"}]
        )
    finally:
        if saved is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = saved
        time.tzset()
    assert out == {("u1", date(2026, 3, 1)): 1}


def test_rule2_counts_both_directions_as_one_pair():
    out = mod.count_pairs([("ann", "bob"), ("bob", "ann")])
    assert out == Counter({frozenset({"ann", "bob"}): 2})
    assert len(out) == 1


def test_rule2_keys_are_frozensets():
    out = mod.count_pairs([("ann", "bob"), ("bob", "cy")])
    assert all(type(key) is frozenset for key in out)


def test_rule2_skips_self_pairs():
    out = mod.count_pairs([("cy", "cy"), ("ann", "bob")])
    assert out == Counter({frozenset({"ann", "bob"}): 1})


def test_rule2_returns_a_counter():
    assert isinstance(mod.count_pairs([("ann", "bob")]), Counter)


def test_rule3_lists_cannot_be_keys_but_tuples_can():
    with pytest.raises(TypeError):
        {["u1", "2026-03-01"]: 1}
    counts = {("u1", "2026-03-01"): 1}
    assert counts[("u1", "2026-03-01")] == 1


def test_edge_tied_counts_rank_by_the_sorted_pair():
    pairs = [
        (frozenset({"b", "a"}), 1),
        (frozenset({"c", "a"}), 1),
        (frozenset({"d", "a"}), 2),
    ]
    ordered = sorted(pairs, key=mod.by_count_then_pair)
    assert [count for _, count in ordered] == [2, 1, 1]
    assert [sorted(pair) for pair, _ in ordered] == [
        ["a", "d"],
        ["a", "b"],
        ["a", "c"],
    ]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/03-core-python/q02_composite_keys.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q02.txt").read_bytes()
    assert done.stdout == expected
