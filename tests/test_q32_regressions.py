"""Regression tests for review findings on Q32 (C12, C20)."""

import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from conftest import load

ROOT = Path(__file__).resolve().parents[1]
SRC = "chapters/10-take-home/test_q32_after.py"
after = load("chapters/10-take-home/q32_etl_after.py")


def test_c12_expected_block_has_no_timing_and_matches_a_real_run():
    expected = (ROOT / "tests" / "expected" / "q32.txt").read_text(
        encoding="utf-8")
    assert " in " not in expected  # no "in 0.04s" that varies per run
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", SRC],
        cwd=str(ROOT), capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    count = re.search(r"(\d+) passed", done.stdout).group(1)
    assert expected.splitlines() == ["see test_q32_after.py",
                                     count + " passed"]


def test_g52_answer_test_catches_a_crlf_report_writer(tmp_path,
                                                     monkeypatch):
    """Regression (G52): the answer test compares bytes, so a writer
    that switches to the csv default \\r\\n fails it."""
    import csv

    import pytest

    tests = load(SRC)

    def crlf_report(path, totals):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)  # default lineterminator is \r\n
            w.writerow(["country", "total"])
            for country in sorted(totals):
                w.writerow([country, f"{totals[country]:.2f}"])

    monkeypatch.setattr(tests.etl, "write_report", crlf_report)
    with pytest.raises(AssertionError):
        tests.test_write_report_text(tmp_path)


def test_g47_infinite_amounts_give_infinity_or_an_error_not_nan():
    """G47: the edge case now names all three outcomes."""
    from decimal import InvalidOperation

    import pytest

    inf = Decimal("Infinity")
    assert (Decimal("5") + inf).is_infinite()
    assert (Decimal("5") + Decimal("NaN")).is_nan()
    with pytest.raises(InvalidOperation):
        inf + Decimal("-Infinity")


def test_c20_rewrite_parses_quoted_commas(tmp_path):
    path = tmp_path / "orders.csv"
    path.write_text('order_id,customer_id,amount\n1,"c,1",5.00\n',
                    encoding="utf-8")
    good, bad = after.load_orders(path)
    assert bad == []
    assert good == [{"order_id": "1", "customer_id": "c,1",
                     "amount": Decimal("5.00")}]


def test_c20_rewrite_does_not_mutate_its_input():
    orders = [{"order_id": "1", "customer_id": "c1",
               "amount": Decimal("5")}]
    matched, _ = after.add_country(orders, {"c1": "BR"})
    assert "country" not in orders[0]
    assert matched[0]["country"] == "BR"


def test_c20_stated_policy_duplicate_order_ids_are_both_counted(
        tmp_path):
    """The original de-duplicated by order_id through its cache; the
    rewrite counts every row. The text now states this policy."""
    path = tmp_path / "orders.csv"
    path.write_text("order_id,customer_id,amount\n"
                    "1,c1,5.00\n1,c1,5.00\n", encoding="utf-8")
    good, _ = after.load_orders(path)
    matched, _ = after.add_country(good, {"c1": "BR"})
    assert after.totals_by_country(matched) == {"BR": Decimal("10.00")}


def test_c20_line_num_reports_the_last_line_of_a_multiline_record(
        tmp_path):
    """csv line_num counts physical lines read so far; the note in the
    text now says the rewrite reports the record's END line."""
    path = tmp_path / "orders.csv"
    path.write_text('order_id,customer_id,amount\n2,"c\n2",\n',
                    encoding="utf-8")
    _, bad = after.load_orders(path)
    assert bad == [{"line": 3, "reason": "missing field"}]
