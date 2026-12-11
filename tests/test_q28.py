"""Grader tests for Q28: rules, edge cases and demo output."""

import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from conftest import load

SRC = "chapters/09-validation-testing/q28_validate.py"
mod = load(SRC)


def many(n, field, rule):
    """Wanted report: n rows, all failing `rule` on `field`."""
    return [mod.Violation(i, field, rule) for i in range(n)]


def test_rule1_required_fails_missing_none_and_blank_strings():
    rules = [mod.required("order_id")]
    rows = [
        {},
        {"order_id": None},
        {"order_id": ""},
        {"order_id": " "},
    ]
    got = mod.validate(rows, rules)
    assert got == many(4, "order_id", "required")


def test_rule1_required_passes_values_that_are_present():
    rules = [mod.required("order_id")]
    rows = [
        {"order_id": "a1"},
        {"order_id": 0},
        {"order_id": False},
    ]
    assert mod.validate(rows, rules) == []


def test_rule2_is_int_accepts_ints_and_digit_strings():
    rules = [mod.is_int("n")]
    rows = [{"n": 17}, {"n": "17"}, {"n": "-5"}, {"n": 0}]
    assert mod.validate(rows, rules) == []


def test_rule2_is_int_rejects_bools_floats_and_bad_strings():
    rules = [mod.is_int("n")]
    rows = [
        {"n": True},
        {"n": False},
        {"n": 1.5},
        {"n": "x9"},
        {"n": "1.5"},
        {"n": "-"},
    ]
    assert mod.validate(rows, rules) == many(6, "n", "is_int")


def test_rule3_in_range_accepts_numbers_inside_the_closed_range():
    rules = [mod.in_range("amount", 0, 100)]
    rows = [
        {"amount": 0},
        {"amount": 100},
        {"amount": 12.5},
        {"amount": "7"},
    ]
    assert mod.validate(rows, rules) == []


def test_rule3_in_range_rejects_bools_and_values_outside():
    rules = [mod.in_range("amount", 0, 100)]
    rows = [
        {"amount": True},
        {"amount": -0.5},
        {"amount": 100.5},
    ]
    got = mod.validate(rows, rules)
    assert got == many(3, "amount", "in_range")


def test_rule4_one_of_passes_members_and_rejects_the_rest():
    rules = [mod.one_of("status", {"paid", "refunded"})]
    good = [{"status": "paid"}, {"status": "refunded"}]
    assert mod.validate(good, rules) == []
    bad = [{"status": "shipped"}, {"status": "PAID"}]
    assert mod.validate(bad, rules) == many(2, "status", "one_of")


def test_rule5_only_required_complains_about_missing_values():
    rules = [
        mod.required("order_id"),
        mod.is_int("order_id"),
        mod.one_of("order_id", {"a"}),
        mod.in_range("order_id", 0, 10),
    ]
    rows = [{}, {"order_id": None}, {"order_id": ""}]
    got = mod.validate(rows, rules)
    assert got == many(3, "order_id", "required")


def test_rule6_reports_every_failure_in_row_then_rule_order():
    rules = [mod.is_int("n"), mod.one_of("s", {"ok"})]
    rows = [
        {"n": "x", "s": "no"},
        {"n": "y", "s": "no"},
        {"n": 5, "s": "ok"},
        {},
    ]
    got = mod.validate(rows, rules)
    want = [
        mod.Violation(0, "n", "is_int"),
        mod.Violation(0, "s", "one_of"),
        mod.Violation(1, "n", "is_int"),
        mod.Violation(1, "s", "one_of"),
    ]
    assert got == want
    flipped = [mod.one_of("s", {"ok"}), mod.is_int("n")]
    assert mod.validate(rows, flipped) == [
        want[1], want[0], want[3], want[2],
    ]


def test_edge_booleans_fail_is_int_and_in_range_not_required():
    rules = [
        mod.required("flag"),
        mod.is_int("flag"),
        mod.in_range("flag", 0, 10),
    ]
    rows = [{"flag": True}, {"flag": False}]
    want = [
        mod.Violation(0, "flag", "is_int"),
        mod.Violation(0, "flag", "in_range"),
        mod.Violation(1, "flag", "is_int"),
        mod.Violation(1, "flag", "in_range"),
    ]
    assert mod.validate(rows, rules) == want


def test_edge_a_blank_string_fails_required_only():
    rules = [
        mod.required("status"),
        mod.one_of("status", {"paid", "refunded"}),
    ]
    rows = [{"status": " "}, {}]
    want = [
        mod.Violation(0, "status", "required"),
        mod.Violation(1, "status", "required"),
    ]
    assert mod.validate(rows, rules) == want


def test_edge_a_value_float_cannot_take_never_crashes():
    rules = [mod.in_range("amount", 0, 100)]
    rows = [{"amount": "not a number"}, {"amount": ["1"]}]
    got = mod.validate(rows, rules)
    assert got == many(2, "amount", "in_range")


def test_edge_is_int_is_stricter_than_float():
    rules = [mod.is_int("n")]
    rows = [{"n": "1.5"}, {"n": "+5"}, {"n": " 7"}, {"n": "--5"}]
    assert mod.validate(rows, rules) == many(4, "n", "is_int")


def test_c10_one_of_with_an_unhashable_value_is_a_violation():
    """Regression (C10a): a list cell must not stop the run."""
    rules = [mod.one_of("status", {"paid"}), mod.required("id")]
    rows = [{"status": ["paid"], "id": "1"}, {"status": "paid"}]
    got = mod.validate(rows, rules)
    assert got == [mod.Violation(0, "status", "one_of"),
                   mod.Violation(1, "id", "required")]


def test_c10_is_int_rejects_non_ascii_digits_int_would_reject():
    """Regression (C10b): '²'.isdigit() is True but int('²') fails."""
    rules = [mod.is_int("n")]
    rows = [{"n": "²"}, {"n": "-³"}, {"n": "1_000"}, {"n": "7\n"}]
    assert mod.validate(rows, rules) == many(4, "n", "is_int")
    assert mod.validate([{"n": "-12"}, {"n": "0"}], rules) == []


def test_g24_in_range_huge_int_is_a_violation_not_a_crash():
    """Regression (G24): float(10**400) raises OverflowError."""
    rules = [mod.in_range("a", 0, 10), mod.required("b")]
    rows = [{"a": 10**400, "b": "x"}, {"a": 5}]
    assert mod.validate(rows, rules) == [
        mod.Violation(0, "a", "in_range"),
        mod.Violation(1, "b", "required")]


def test_g69_rules_given_as_a_generator_check_every_row():
    """Regression (G69): a generator must not be used up by row 0."""
    rules = (r for r in [mod.required("x")])
    got = mod.validate([{}, {}, {"x": "1"}, {}], rules)
    assert got == [mod.Violation(i, "x", "required") for i in (0, 1, 3)]


def test_violation_is_a_frozen_value_object():
    v = mod.Violation(2, "status", "required")
    assert (v.row, v.field, v.rule) == (2, "status", "required")
    with pytest.raises(FrozenInstanceError):
        v.rule = "changed"


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run(
        [sys.executable, str(root / SRC)],
        capture_output=True,
        check=True,
    )
    q28 = root / "tests" / "expected" / "q28.txt"
    assert done.stdout == q28.read_bytes()
