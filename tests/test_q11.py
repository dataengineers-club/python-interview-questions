import copy
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/05-nested-json-csv/q11_explode.py")


def test_rule1_orders_may_be_a_generator():
    orders = (
        order
        for order in [
            {"order_id": 1, "items": [{"sku": "A1"}]},
            {"order_id": 2, "items": []},
        ]
    )
    rows = mod.explode(orders)
    assert [row["order_id"] for row in rows] == [1, 2]


def test_rule2_row_is_parents_then_index_then_item_fields():
    orders = [
        {
            "order_id": 1,
            "customer_id": "c1",
            "items": [{"sku": "A1", "qty": 2}],
        }
    ]
    rows = mod.explode(orders)
    assert rows == [
        {
            "order_id": 1,
            "customer_id": "c1",
            "item_index": 0,
            "sku": "A1",
            "qty": 2,
        }
    ]
    assert list(rows[0]) == [
        "order_id",
        "customer_id",
        "item_index",
        "sku",
        "qty",
    ]


def test_rule2_missing_parent_field_becomes_none():
    orders = [{"order_id": 3, "items": [{"sku": "C3"}]}]
    rows = mod.explode(orders)
    assert rows[0]["customer_id"] is None


def test_rule3_collision_with_kept_name_gets_item_prefix():
    orders = [
        {
            "order_id": 3,
            "items": [{"sku": "C3", "order_id": 99}],
        }
    ]
    rows = mod.explode(orders)
    assert rows == [
        {
            "order_id": 3,
            "customer_id": None,
            "item_index": 0,
            "sku": "C3",
            "item_order_id": 99,
        }
    ]


def test_rule3_field_named_item_index_gets_item_prefix():
    orders = [{"order_id": 1, "items": [{"item_index": 7}]}]
    rows = mod.explode(orders)
    assert rows[0]["item_index"] == 0
    assert rows[0]["item_item_index"] == 7


def test_rule4_missing_none_and_empty_items_each_keep_one_row():
    orders = [
        {"order_id": 1, "items": [{"sku": "A1"}]},
        {"order_id": 2},
        {"order_id": 3, "items": None},
        {"order_id": 4, "items": []},
    ]
    rows = mod.explode(orders)
    assert rows == [
        {"order_id": 1, "customer_id": None,
         "item_index": 0, "sku": "A1"},
        {"order_id": 2, "customer_id": None,
         "item_index": None},
        {"order_id": 3, "customer_id": None,
         "item_index": None},
        {"order_id": 4, "customer_id": None,
         "item_index": None},
    ]


def test_rule5_non_dict_item_raises_naming_both_positions():
    orders = [
        {"order_id": 1, "items": [{"sku": "A1"}]},
        {"order_id": 2, "items": []},
        {"order_id": 3, "items": ["bad"]},
    ]
    with pytest.raises(ValueError) as err:
        mod.explode(orders)
    message = str(err.value)
    assert "order 2" in message
    assert "item 0" in message


def test_rule6_rows_follow_input_order_then_item_order():
    orders = [
        {"order_id": 2, "items": [{"sku": "B2"}, {"sku": "B3"}]},
        {"order_id": 1, "items": [{"sku": "A1"}]},
    ]
    rows = mod.explode(orders)
    assert [row["order_id"] for row in rows] == [2, 2, 1]
    assert [row["item_index"] for row in rows] == [0, 1, 0]


def test_rule6_input_dicts_are_never_modified():
    orders = [
        {
            "order_id": 1,
            "customer_id": "c1",
            "items": [{"sku": "A1", "order_id": 99}],
        },
        {"order_id": 2},
    ]
    snapshot = copy.deepcopy(orders)
    mod.explode(orders)
    assert orders == snapshot


def test_rule7_row_count_matches_the_reconciliation_rule():
    orders = [
        {
            "order_id": 1,
            "items": [{"sku": "A1"}, {"sku": "B2"}],
        },
        {"order_id": 2, "items": []},
        {"order_id": 3},
        {"order_id": 4, "items": None},
    ]
    rows = mod.explode(orders)
    expected = sum(
        max(1, len(order.get("items") or []))
        for order in orders
    )
    assert len(rows) == expected == 5


def test_edge_custom_list_field_and_keep_work():
    orders = [{"id": 9, "lines": [{"sku": "X"}, {"sku": "Y"}]}]
    rows = mod.explode(orders, list_field="lines", keep=("id",))
    assert rows == [
        {"id": 9, "item_index": 0, "sku": "X"},
        {"id": 9, "item_index": 1, "sku": "Y"},
    ]


def test_c14_second_level_collision_raises_instead_of_losing_data():
    """Regression (C14): order_id 9 used to vanish under item_order_id."""
    orders = [{"order_id": 1,
               "items": [{"order_id": 9, "item_order_id": 5}]}]
    with pytest.raises(ValueError, match="item_order_id collides"):
        mod.explode(orders)
    swapped = [{"order_id": 1,
                "items": [{"item_order_id": 5, "order_id": 9}]}]
    with pytest.raises(ValueError, match="item_order_id collides"):
        mod.explode(swapped)


@pytest.mark.parametrize("items", [{"sku": "A"}, "AB", ("x",)])
def test_c14_items_that_are_not_a_list_get_a_clear_message(items):
    """Regression (C14): was the misleading 'item 0 is not a dict'."""
    with pytest.raises(ValueError, match="items is not a list"):
        mod.explode([{"order_id": 1, "items": items}])


def test_g7_prefixed_name_that_is_a_kept_parent_field_raises():
    """Regression (G7): item order_id overwrote kept item_order_id."""
    orders = [{"order_id": 1, "item_order_id": 9,
               "items": [{"order_id": 99}]}]
    with pytest.raises(ValueError, match="item_order_id collides"):
        mod.explode(orders, keep=("order_id", "item_order_id"))
    assert orders[0]["item_order_id"] == 9


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/05-nested-json-csv/q11_explode.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected")
    assert done.stdout == (expected / "q11.txt").read_bytes()
