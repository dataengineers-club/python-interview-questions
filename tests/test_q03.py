import subprocess
import sys
from collections import Counter
from pathlib import Path

from conftest import load

mod = load("chapters/03-core-python/q03_top_k.py")


def test_rule1_ignores_missing_none_and_empty_user_id():
    events = [
        {"user_id": "a"},
        {"user_id": None},
        {},
        {"user_id": ""},
        {"user_id": "a"},
    ]
    assert mod.top_k_users(events, 5) == [("a", 2)]


def test_rule1_accepts_any_iterable_of_events():
    events = ({"user_id": user} for user in "aba")
    assert mod.top_k_users(events, 2) == [("a", 2), ("b", 1)]


def test_rule2_orders_by_count_then_user_id():
    events = [{"user_id": user} for user in "cbacbdbadx"]
    events += [{"user_id": None}, {}]
    assert mod.top_k_users(events, 3) == [("b", 3), ("a", 2), ("c", 2)]


def test_rule2_breaks_ties_by_user_id_ascending():
    events = [{"user_id": user} for user in "zmza"]
    assert mod.top_k_users(events, 3) == [
        ("z", 2), ("a", 1), ("m", 1)
    ]


def test_rule2_output_does_not_depend_on_event_order():
    first = [{"user_id": user} for user in "cbacbdbadx"]
    second = [{"user_id": user} for user in "xaabbcdcbd"]
    expected = [("b", 3), ("a", 2), ("c", 2)]
    assert mod.top_k_users(first, 3) == expected
    assert mod.top_k_users(second, 3) == expected


def test_rule2_returns_a_list_of_pairs():
    out = mod.top_k_users([{"user_id": "a"}], 1)
    assert type(out) is list
    assert out == [("a", 1)]
    assert type(out[0]) is tuple


def test_rule3_nonpositive_k_returns_empty_list():
    events = [{"user_id": user} for user in "abc"]
    assert mod.top_k_users(events, 0) == []
    assert mod.top_k_users(events, -2) == []


def test_rule3_fewer_users_than_k_returns_all_of_them():
    events = [{"user_id": user} for user in "cbacbdbadx"]
    out = mod.top_k_users(events, 99)
    assert out == [
        ("b", 3), ("a", 2), ("c", 2), ("d", 2), ("x", 1)
    ]


def test_rule4_tie_order_is_user_sorted_not_first_seen():
    events = [{"user_id": user} for user in "zyx"]
    assert Counter("zyx").most_common(2) == [("z", 1), ("y", 1)]
    assert mod.top_k_users(events, 2) == [("x", 1), ("y", 1)]


def test_edge_empty_counts_return_an_empty_list():
    assert mod.top_k_users([], 3) == []
    assert mod.top_k_users([{}, {"user_id": None}], 3) == []


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/03-core-python/q03_top_k.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q03.txt").read_bytes()
    assert done.stdout == expected
