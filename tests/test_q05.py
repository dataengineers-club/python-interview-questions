import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/03-core-python/q05_join.py")


def order(order_id, customer_id, status="paid"):
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "status": status,
    }


def customer(customer_id, name, status="active"):
    return {
        "customer_id": customer_id,
        "name": name,
        "status": status,
    }


class CountingList(list):
    """A list that counts how many times it is iterated."""

    def __init__(self, rows):
        super().__init__(rows)
        self.iterations = 0

    def __iter__(self):
        self.iterations += 1
        return super().__iter__()


def test_rule1_joins_two_lists_of_dicts_on_the_key():
    left = [order(1, "c1"), order(2, "c2")]
    right = [customer("c1", "Ana"), customer("c2", "Ben")]
    rows = mod.join(left, right, "customer_id")
    assert rows == [
        {
            "order_id": 1,
            "customer_id": "c1",
            "status": "paid",
            "name": "Ana",
            "status_right": "active",
        },
        {
            "order_id": 2,
            "customer_id": "c2",
            "status": "paid",
            "name": "Ben",
            "status_right": "active",
        },
    ]


def test_rule1_right_is_indexed_once_not_once_per_left_row():
    right = [customer("c1", "Ana"), customer("c2", "Ben")]

    small = CountingList(right)
    one_left = [order(1, "c1")]
    mod.join(one_left, small, "customer_id")

    big = CountingList(right)
    many_left = [order(i, "c1") for i in range(50)]
    mod.join(many_left, big, "customer_id")

    assert big.iterations == small.iterations


def test_rule2_rejects_any_how_other_than_inner_or_left():
    left = [order(1, "c1")]
    right = [customer("c1", "Ana")]
    for how in ("outer", "INNER", "", None):
        with pytest.raises(ValueError):
            mod.join(left, right, "customer_id", how)


def test_rule2_inner_is_the_default():
    left = [order(1, "c1")]
    right = [customer("c1", "Ana")]
    default = mod.join(left, right, "customer_id")
    explicit = mod.join(left, right, "customer_id", "inner")
    assert default == explicit == [
        {
            "order_id": 1,
            "customer_id": "c1",
            "status": "paid",
            "name": "Ana",
            "status_right": "active",
        }
    ]


def test_rule3_duplicate_keys_produce_one_row_per_match():
    left = [order(2, "c2")]
    right = [
        customer("c2", "Ben", "active"),
        customer("c2", "Ben B.", "closed"),
    ]
    rows = mod.join(left, right, "customer_id")
    assert [row["name"] for row in rows] == ["Ben", "Ben B."]
    assert [row["status_right"] for row in rows] == [
        "active", "closed"
    ]


def test_rule3_output_follows_left_order_then_right_order():
    left = [order(2, "c2"), order(1, "c1"), order(3, "c2")]
    right = [
        customer("c1", "Ana"),
        customer("c2", "Ben"),
        customer("c2", "Ben B.", "closed"),
    ]
    rows = mod.join(left, right, "customer_id")
    assert [row["order_id"] for row in rows] == [2, 2, 1, 3, 3]
    assert [row["name"] for row in rows] == [
        "Ben", "Ben B.", "Ana", "Ben", "Ben B."
    ]


def test_rule4_row_has_left_fields_then_right_fields_key_once():
    left = [order(1, "c1")]
    right = [customer("c1", "Ana", "gold")]
    rows = mod.join(left, right, "customer_id")
    assert list(rows[0]) == [
        "order_id", "customer_id", "status",
        "name", "status_right",
    ]


def test_rule4_colliding_name_keeps_both_values():
    left = [{"customer_id": "c1", "status": "paid"}]
    right = [{"customer_id": "c1", "status": "active"}]
    rows = mod.join(left, right, "customer_id")
    assert rows == [
        {
            "customer_id": "c1",
            "status": "paid",
            "status_right": "active",
        }
    ]


def test_rule4_inputs_are_never_modified():
    left = [order(1, "c1")]
    right = [customer("c1", "Ana")]
    left_copy = [dict(row) for row in left]
    right_copy = [dict(row) for row in right]
    rows = mod.join(left, right, "customer_id", "left")
    assert rows[0] is not left[0]
    rows[0]["name"] = "changed"
    rows[0]["order_id"] = 99
    assert left == left_copy
    assert right == right_copy


def test_rule5_unmatched_left_row_is_kept_once_with_none_fields():
    left = [order(1, "c9")]
    right = [customer("c1", "Ana")]
    rows = mod.join(left, right, "customer_id", "left")
    assert rows == [
        {
            "order_id": 1,
            "customer_id": "c9",
            "status": "paid",
            "name": None,
            "status_right": None,
        }
    ]


def test_rule5_none_names_follow_first_seen_order():
    left = [order(1, "c9")]
    right = [
        {"customer_id": "c1", "phone": "555-0100"},
        {"customer_id": "c2", "email": "ben@example.org"},
    ]
    rows = mod.join(left, right, "customer_id", "left")
    assert list(rows[0]) == [
        "order_id", "customer_id", "status", "phone", "email"
    ]
    assert rows[0]["phone"] is None
    assert rows[0]["email"] is None


def test_rule5_renaming_depends_on_each_left_rows_fields():
    left = [order(1, "c9"), {"customer_id": "c8"}]
    right = [customer("c1", "Ana")]
    rows = mod.join(left, right, "customer_id", "left")
    assert rows[0]["status_right"] is None
    assert rows[1]["status"] is None


def test_rule5_inner_join_drops_unmatched_left_rows():
    left = [order(1, "c1"), order(2, "c9")]
    right = [customer("c1", "Ana")]
    rows = mod.join(left, right, "customer_id")
    assert [row["order_id"] for row in rows] == [1]


def test_edge_empty_right_left_join_keeps_rows_bare():
    left = [order(1, "c9")]
    rows = mod.join(left, [], "customer_id", "left")
    assert rows == [order(1, "c9")]
    assert rows[0] is not left[0]
    assert mod.join(left, [], "customer_id") == []


def test_edge_empty_left_returns_no_rows():
    right = [customer("c1", "Ana")]
    assert mod.join([], right, "customer_id") == []
    assert mod.join([], right, "customer_id", "left") == []


def test_edge_matched_rows_carry_only_their_own_right_fields():
    left = [order(1, "c1")]
    right = [
        {"customer_id": "c1", "name": "Ana"},
        {"customer_id": "c1", "phone": "555-0100"},
    ]
    rows = mod.join(left, right, "customer_id")
    assert list(rows[0]) == [
        "order_id", "customer_id", "status", "name"
    ]
    assert list(rows[1]) == [
        "order_id", "customer_id", "status", "phone"
    ]


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/03-core-python/q05_join.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    path = root / "tests" / "expected" / "q05.txt"
    expected = path.read_bytes()
    assert done.stdout == expected


@pytest.mark.parametrize(
    ("left", "right"),
    [
        # the left row already has the generated name
        ([{"k": 1, "status": "paid", "status_right": "keep"}],
         [{"k": 1, "status": "closed"}]),
        # a right field already uses the generated name
        ([{"k": 1, "status": "paid"}],
         [{"k": 1, "status": "closed", "status_right": "x"}]),
    ],
)
def test_g6_generated_name_collision_raises(left, right):
    with pytest.raises(ValueError, match="status_right"):
        mod.join(left, right, "k")


def test_g13_duplicate_keys_on_both_sides_give_n_times_m_rows():
    left = [{"k": 1, "a": i} for i in range(3)]
    right = [{"k": 1, "b": j} for j in range(4)]
    assert len(mod.join(left, right, "k")) == 12
