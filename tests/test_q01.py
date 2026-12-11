import copy
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/03-core-python/q01_shared_state.py")


def mutable_ids(obj):
    """id() of every dict and list at any depth inside obj."""
    ids = set()
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            ids.add(id(cur))
            stack.extend(cur.values())
        elif isinstance(cur, list):
            ids.add(id(cur))
            stack.extend(cur)
    return ids


def test_rule1_none_starts_a_fresh_list_every_call():
    first = mod.add_tag("a")
    second = mod.add_tag("b")
    assert first == ["a"]
    assert second == ["b"]
    assert first is not second


def test_rule1_callers_list_is_appended_to_and_returned():
    tags = ["x"]
    out = mod.add_tag("y", tags)
    assert out is tags
    assert out == ["x", "y"]


def test_rule2_sets_the_value_and_keeps_the_input_unchanged():
    base = {"db": {"pool": {"size": 5}}, "retries": 3}
    snapshot = copy.deepcopy(base)
    out = mod.set_path(base, "db.pool.size", 10)
    assert out == {"db": {"pool": {"size": 10}}, "retries": 3}
    assert base == snapshot


def test_rule2_creates_missing_intermediate_dicts():
    assert mod.set_path({}, "db.pool.size", 10) == {
        "db": {"pool": {"size": 10}}
    }
    out = mod.set_path({"db": {}}, "db.pool.size", 10)
    assert out["db"] == {"pool": {"size": 10}}
    assert mod.set_path({}, "size", 3) == {"size": 3}


def test_rule2_result_shares_no_mutable_objects_with_input():
    cfg = {
        "db": {"pool": {"size": 5}, "hosts": ["a"]},
        "cache": {"lru": [{"k": 1}]},
    }
    snapshot = copy.deepcopy(cfg)
    out = mod.set_path(cfg, "db.pool.size", 10)
    assert mutable_ids(cfg).isdisjoint(mutable_ids(out))
    out["db"]["hosts"].append("b")
    out["cache"]["lru"][0]["k"] = 99
    assert cfg == snapshot


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/03-core-python/q01_shared_state.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q01.txt").read_bytes()
    assert done.stdout == expected


def test_g31_value_taken_from_the_config_is_copied_too():
    base = {"db": {"pool": {"size": 5}, "hosts": ["a"]}}
    snapshot = copy.deepcopy(base)
    new = mod.set_path(base, "alias", base["db"])
    assert new["alias"] == base["db"]
    assert not (mutable_ids(new) & mutable_ids(base))
    new["alias"]["hosts"].append("b")
    assert base == snapshot
