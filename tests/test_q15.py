import itertools
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/06-generators-memory/q15_batched.py")


def pull_counting(n_items):
    """Records every item the consumer pulls."""
    pulled = []

    def source():
        for i in range(n_items):
            pulled.append(i)
            yield i

    return source(), pulled


def test_rule1_yields_ordered_tuples_with_a_short_last():
    out = list(mod.batched(range(7), 3))
    assert out == [(0, 1, 2), (3, 4, 5), (6,)]


def test_rule1_empty_input_yields_nothing():
    assert list(mod.batched([], 3)) == []
    assert list(mod.batched(iter([]), 2)) == []


def test_rule2_n_below_one_raises_at_call_time():
    for bad in (0, -1):
        with pytest.raises(ValueError):
            mod.batched(range(7), bad)


def test_rule2_check_fires_before_any_item_is_pulled():
    source, pulled = pull_counting(5)
    with pytest.raises(ValueError):
        mod.batched(source, 0)
    assert pulled == []


def test_rule3_pulls_only_what_the_next_batch_needs():
    source, pulled = pull_counting(9)
    stream = mod.batched(source, 3)
    assert next(stream) == (0, 1, 2)
    assert pulled == [0, 1, 2]
    assert next(stream) == (3, 4, 5)
    assert pulled == [0, 1, 2, 3, 4, 5]


def test_rule3_works_on_an_endless_generator():
    stream = mod.batched(itertools.count(10), 4)
    assert next(stream) == (10, 11, 12, 13)
    assert next(stream) == (14, 15, 16, 17)


def test_rule4_matches_itertools_batched():
    cases = [(list(range(7)), 3), ([], 2), ([1, 2], 5)]
    for items, n in cases:
        ours = list(mod.batched(items, n))
        assert ours == list(itertools.batched(items, n))


@pytest.mark.skipif(
    sys.version_info < (3, 13), reason="strict= arrived in 3.13"
)
def test_rule4_strict_true_raises_on_a_short_last_batch():
    with pytest.raises(ValueError):
        list(itertools.batched(range(7), 3, strict=True))
    assert list(mod.batched(range(7), 3))[-1] == (6,)


def test_edge_clean_division_ends_without_an_empty_batch():
    out = list(mod.batched(range(6), 3))
    assert out == [(0, 1, 2), (3, 4, 5)]


def test_edge_n_larger_than_input_gives_one_short_tuple():
    assert list(mod.batched([1, 2], 5)) == [(1, 2)]


def test_edge_non_list_iterables_split_fine():
    out = list(mod.batched("abcdef", 2))
    assert out == [("a", "b"), ("c", "d"), ("e", "f")]
    assert list(mod.batched((1, 2, 3), 2)) == [(1, 2), (3,)]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/06-generators-memory/q15_batched.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q15.txt").read_bytes()
    assert done.stdout == expected
