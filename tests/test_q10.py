import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/05-nested-json-csv/q10_flatten.py")


def deep_record(levels):
    """A record nested `levels` deep, one "a" key per level."""
    root = {}
    node = root
    for _ in range(levels):
        node["a"] = {}
        node = node["a"]
    node["a"] = 1
    return root


def test_rule1_all_json_value_types():
    text = (
        '{"s": "x", "n": 3, "f": 0.5, "b": true, "z": null,'
        ' "l": [1, 2], "d": {"k": "v"}}'
    )
    out = mod.flatten(json.loads(text))
    assert out == {
        "s": "x",
        "n": 3,
        "f": 0.5,
        "b": True,
        "z": None,
        "l": "[1,2]",
        "d.k": "v",
    }


def test_rule2_nested_keys_are_joined_with_sep():
    assert mod.flatten({"a": {"b": 1}}) == {"a.b": 1}
    assert mod.flatten({"a": {"b": 1}}, sep="_") == {"a_b": 1}
    assert mod.flatten({"top": None}) == {"top": None}


def test_rule3_every_list_becomes_one_compact_json_column():
    out = mod.flatten({
        "ids": [3, 1, 2],
        "items": [{"sku": "A1", "qty": 2}],
    })
    assert out == {
        "ids": "[3,1,2]",
        "items": '[{"qty":2,"sku":"A1"}]',
    }
    assert list(out) == ["ids", "items"]


def test_rule3_empty_list_becomes_empty_json_string():
    assert mod.flatten({"empty": []}) == {"empty": "[]"}


def test_rule4_empty_nested_dict_keeps_its_column_as_none():
    assert mod.flatten({"a": {}}) == {"a": None}


def test_rule4_empty_top_level_record_returns_empty_dict():
    assert mod.flatten({}) == {}


def test_rule5_duplicate_column_raises_naming_the_column():
    with pytest.raises(ValueError, match=r"a\.b"):
        mod.flatten({"a.b": 1, "a": {"b": 2}})
    with pytest.raises(ValueError, match=r"a\.b"):
        mod.flatten({"a": {"b": 2}, "a.b": 1})


def test_rule6_output_follows_input_order_depth_first():
    rec = {"a": {"x": {"deep": 1}, "keep": 2}, "b": 3}
    assert list(mod.flatten(rec)) == ["a.x.deep", "a.keep", "b"]


def test_rule7_5000_levels_deep_flattens():
    out = mod.flatten(deep_record(5000))
    column = ".".join(["a"] * 5001)
    assert out == {column: 1}


def test_edge_empty_containers_keep_their_columns():
    out = mod.flatten({"tags": [], "meta": {}})
    assert out == {"tags": "[]", "meta": None}


def test_edge_a_dotted_key_is_one_column():
    assert mod.flatten({"a.b": 1}) == {"a.b": 1}


def test_edge_uneven_list_items_stay_one_column():
    rec = {"items": [{"sku": "A1"}, {"qty": 2}]}
    assert mod.flatten(rec) == {
        "items": '[{"sku":"A1"},{"qty":2}]'
    }


def test_edge_deep_chain_with_sibling_keeps_order():
    rec = {"deep": deep_record(5000), "plain": 1}
    out = mod.flatten(rec)
    deep_column = "deep." + ".".join(["a"] * 5001)
    assert list(out) == [deep_column, "plain"]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/05-nested-json-csv/q10_flatten.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q10.txt").read_bytes()
    assert done.stdout == expected
