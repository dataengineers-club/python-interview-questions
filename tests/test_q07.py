import copy
import subprocess
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from conftest import load

mod = load("chapters/04-cleaning-dedup-time/q07_normalize_values.py")


def one(raw, **sets):
    """Clean one single-field row; return (value, changes)."""
    cleaned, changes = mod.clean_rows([{"f": raw}], **sets)
    return cleaned[0]["f"], changes


def test_rule1_returns_new_dicts_same_keys_no_mutation():
    rows = [
        {"name": "Ann", "note": " raw ", "amount": "1.5"},
        {"name": " Bo  Li ", "amount": "abc"},
    ]
    snapshot = copy.deepcopy(rows)
    cleaned, changes = mod.clean_rows(
        rows, numeric=("amount",), text=("name",))
    assert rows == snapshot
    assert cleaned[0] is not rows[0]
    assert cleaned == [
        {"name": "Ann", "note": " raw ", "amount": Decimal("1.5")},
        {"name": "Bo Li", "amount": None},
    ]
    assert changes == Counter(
        {"invalid_number": 1, "whitespace": 1})


def test_rule1_missing_fields_are_not_added():
    cleaned, changes = mod.clean_rows(
        [{"a": "1,5"}], numeric=("a",), text=("name",))
    assert cleaned == [{"a": Decimal("1.5")}]
    assert "name" not in cleaned[0]
    assert changes == Counter({"number_format": 1})


def test_rule2_null_tokens_become_none_and_are_counted():
    tokens = ["N/A", "na", "Null", "NONE", "-", "", "   "]
    cleaned, changes = mod.clean_rows([{"f": t} for t in tokens])
    assert cleaned == [{"f": None}] * 7
    assert changes == Counter({"null_token": 7})


def test_rule2_none_stays_none_and_is_not_counted():
    cleaned, changes = mod.clean_rows([{"a": None, "b": "x"}])
    assert cleaned == [{"a": None, "b": "x"}]
    assert changes == Counter()


def test_rule3_both_separators_the_last_one_is_decimal():
    for raw in ("1,234.50", "1.234,50"):
        value, changes = one(raw, numeric=("f",))
        assert str(value) == "1234.50"
        assert changes == Counter({"number_format": 1})


def test_rule3_only_commas_thousands_or_decimal_point():
    cases = {
        "1,234": Decimal(1234),
        "12,5": Decimal("12.5"),
        "1,234,567": Decimal(1234567),
        "-1,5": Decimal("-1.5"),
    }
    for raw, want in cases.items():
        value, changes = one(raw, numeric=("f",))
        assert value == want, raw
        assert changes == Counter({"number_format": 1}), raw


def test_rule3_only_dots_single_dot_is_the_decimal_point():
    value, changes = one("1.234.567", numeric=("f",))
    assert value == Decimal(1234567)
    assert changes == Counter({"number_format": 1})
    for raw in ("1.5", " 99 ", "-2.25"):
        value, changes = one(raw, numeric=("f",))
        assert changes == Counter(), raw


def test_rule3_non_numbers_become_none_and_count_invalid():
    for raw in ("abc", "1,2x", "nan", "Infinity", "--5"):
        value, changes = one(raw, numeric=("f",))
        assert value is None, raw
        assert changes == Counter({"invalid_number": 1}), raw


def test_rule4_lower_fields_strip_collapse_and_lowercase():
    cleaned, changes = mod.clean_rows(
        [{"e": "  MiXed   CASE "}, {"e": "ok@example.com"}],
        lower=("e",))
    assert cleaned == [{"e": "mixed case"}, {"e": "ok@example.com"}]
    assert changes == Counter({"lowercased": 1})


def test_rule5_text_fields_strip_and_collapse_but_keep_case():
    cleaned, changes = mod.clean_rows(
        [{"n": "  Ana   Silva "}, {"n": "Ben"}], text=("n",))
    assert cleaned == [{"n": "Ana Silva"}, {"n": "Ben"}]
    assert changes == Counter({"whitespace": 1})


def test_rule6_fields_in_no_list_pass_through_unchanged():
    cleaned, changes = mod.clean_rows([{"x": " Raw  Value "}])
    assert cleaned == [{"x": " Raw  Value "}]
    assert changes == Counter()


def test_rule6_each_value_counts_under_one_rule_only():
    rows = [{"a": "N/A", "b": "1,2x"}]
    cleaned, changes = mod.clean_rows(rows, numeric=("a", "b"))
    assert cleaned == [{"a": None, "b": None}]
    assert changes == Counter(
        {"null_token": 1, "invalid_number": 1})


def test_edge_null_token_wins_over_every_field_list():
    cleaned, changes = mod.clean_rows(
        [{"e": " - "}], numeric=("e",), text=("e",), lower=("e",))
    assert cleaned == [{"e": None}]
    assert changes == Counter({"null_token": 1})


def test_edge_accepts_a_one_shot_generator():
    gen = ({"n": " A  B ", "a": "1,5"} for _ in [0])
    cleaned, changes = mod.clean_rows(
        gen, numeric=("a",), text=("n",))
    assert cleaned == [{"n": "A B", "a": Decimal("1.5")}]
    assert changes == Counter(
        {"number_format": 1, "whitespace": 1})


def test_edge_changes_is_a_collections_counter():
    _, changes = mod.clean_rows([])
    assert isinstance(changes, Counter)
    assert changes == Counter()


def test_c15_stated_leniency_decimal_syntax_passes_as_a_number():
    """C15 (Partly): Decimal() also takes underscores, exponents and
    non-ASCII digits; NOTES.md rule 3 now states this on purpose."""
    rows = [{"a": v} for v in ("1_000", "1e3", "\u0663")]
    out, changes = mod.clean_rows(rows, numeric=("a",))
    assert [r["a"] for r in out] == [
        Decimal("1000"), Decimal("1E+3"), Decimal("3")]
    assert changes == Counter()


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/04-cleaning-dedup-time/q07_normalize_values.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q07.txt").read_bytes()
    assert done.stdout == expected
