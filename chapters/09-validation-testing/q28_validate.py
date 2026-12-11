"""Validate rows against small rules and collect every failure."""

import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    row: int
    field: str
    rule: str


@dataclass(frozen=True)
class Rule:
    field: str
    name: str
    check: Callable[[object], bool]


def blank(value) -> bool:
    if isinstance(value, str):
        return not value.strip()
    return value is None


def required(field) -> Rule:
    return Rule(field, "required", lambda value: not blank(value))


def is_int(field) -> Rule:
    def check(value):
        if blank(value):
            return True
        if isinstance(value, int):
            return not isinstance(value, bool)
        if not isinstance(value, str):
            return False
        return re.fullmatch(r"-?[0-9]+", value) is not None
    return Rule(field, "is_int", check)


def in_range(field, lo, hi) -> Rule:
    def check(value):
        if blank(value):
            return True
        if isinstance(value, bool):
            return False
        try:
            return lo <= float(value) <= hi
        except (TypeError, ValueError, OverflowError):  # 10**400
            return False
    return Rule(field, "in_range", check)


def one_of(field, values) -> Rule:
    def check(value):
        if blank(value):
            return True
        try:
            return value in values
        except TypeError:  # unhashable, e.g. a list from JSON
            return False
    return Rule(field, "one_of", check)


def validate(rows, rules) -> list[Violation]:
    out = []
    rules = tuple(rules)  # a generator would be used up by row 0
    for i, row in enumerate(rows):
        for rule in rules:
            value = row.get(rule.field)
            if not rule.check(value):
                out.append(Violation(i, rule.field, rule.name))
    return out


RULES = [
    required("order_id"), is_int("order_id"),
    required("status"), one_of("status", {"paid", "refunded"}),
    in_range("amount", 0, 10_000),
]
ROWS = [
    {"order_id": "17", "status": "paid", "amount": 25.0},
    {"order_id": "x9", "status": "shipped", "amount": -5},
    {"status": " ", "amount": "12.5"},
    {"order_id": 4, "status": "refunded", "amount": True},
]

if __name__ == "__main__":
    for v in validate(ROWS, RULES):
        print(v.row, v.field, v.rule)
