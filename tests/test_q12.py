import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import load

mod = load(
    "chapters/05-nested-json-csv/q12_quarantine_bad_rows.py"
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "q12_orders.csv"
HEADER = "order_id,customer_id,amount,order_ts,channel\n"


def make_csv(tmp_path, text, bom=False):
    """Write a CSV file, optionally with a UTF-8 BOM."""
    raw = text.encode("utf-8")
    if bom:
        raw = b"\xef\xbb\xbf" + raw
    file = tmp_path / "orders.csv"
    file.write_bytes(raw)
    return file


def test_rule1_missing_columns_raise_with_sorted_names(tmp_path):
    file = make_csv(tmp_path, "order_id,channel\n")
    with pytest.raises(ValueError) as err:
        mod.read_orders(file)
    message = str(err.value)
    assert "amount" in message
    assert "customer_id" in message
    assert "order_id" not in message
    assert message.index("amount") < message.index("customer_id")
    file = make_csv(tmp_path, "customer_id,amount,extra\n")
    with pytest.raises(ValueError) as err:
        mod.read_orders(file)
    assert "order_id" in str(err.value)


def test_rule1_empty_file_names_all_three_columns(tmp_path):
    file = make_csv(tmp_path, "")
    with pytest.raises(ValueError) as err:
        mod.read_orders(file)
    message = str(err.value)
    for name in ("amount", "customer_id", "order_id"):
        assert name in message


def test_rule1_bom_any_order_and_extra_columns(tmp_path):
    text = (
        "channel,amount,customer_id,order_id\n"
        "web, 5.00 , c-1 ,8\n"
    )
    file = make_csv(tmp_path, text, bom=True)
    good, bad = mod.read_orders(file)
    assert bad == []
    assert good == [
        {
            "order_id": 8,
            "customer_id": "c-1",
            "amount": Decimal("5.00"),
        }
    ]


def test_rule2_quoted_comma_and_newline_fields_parse(tmp_path):
    text = (
        HEADER
        + '1,c-1,5.00,"ts, x","a, b"\n'
        + '2,"c\n-2",6.00,ts,ok\n'
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert bad == []
    assert good[0]["amount"] == Decimal("5.00")
    assert good[1]["customer_id"] == "c\n-2"


def test_rule3_good_row_comes_out_typed(tmp_path):
    text = HEADER + " 8 , c-8 ,0,ts,app\n"
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert bad == []
    row = good[0]
    assert isinstance(row["order_id"], int)
    assert isinstance(row["amount"], Decimal)
    assert row == {
        "order_id": 8,
        "customer_id": "c-8",
        "amount": Decimal("0"),
    }


def test_rule4_bad_rows_carry_start_line_and_raw_fields(tmp_path):
    text = (
        "order_id,customer_id,amount\n"
        "oops\n"
        '1,"c\nbad amount",zz\n'
        "2,c-2,5.00\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert [row["line"] for row in bad] == [2, 3]
    assert bad[0] == {
        "line": 2,
        "reason": "wrong_column_count",
        "raw": ["oops"],
    }
    assert bad[1]["reason"] == "bad_amount"
    assert bad[1]["raw"][1] == "c\nbad amount"
    assert [row["order_id"] for row in good] == [2]


def test_rule5_first_failure_wins_in_order(tmp_path):
    text = (
        "order_id,customer_id,amount\n"
        "bad row\n"
        "x,,zz\n"
        "1,,zz\n"
        "1,c-1,zz\n"
        "1,c-1,5.00\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert [row["reason"] for row in bad] == [
        "wrong_column_count",
        "bad_order_id",
        "missing_customer_id",
        "bad_amount",
    ]
    assert len(good) == 1


def test_rule6_completely_empty_lines_are_skipped(tmp_path):
    text = (
        "order_id,customer_id,amount\n"
        "\n"
        "1,c-1,5.00\n"
        "\n\n"
        "2,c-2,6.00\n"
        "\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert len(good) == 2
    assert bad == []


def test_rule6_sample_reconciles_in_file_order():
    good, bad = mod.read_orders(SAMPLE)
    assert [row["order_id"] for row in good] == [
        1, 2, 7, 8, 9, 12, 11,
    ]
    assert [(row["line"], row["reason"]) for row in bad] == [
        (4, "bad_amount"),
        (5, "bad_order_id"),
        (7, "missing_customer_id"),
        (8, "bad_amount"),
        (14, "wrong_column_count"),
    ]
    assert len(good) + len(bad) == 12


def test_edge_amount_refuses_nan_infinity_negative_empty(tmp_path):
    text = (
        HEADER
        + "1,c-1,NaN,ts,app\n"
        + "2,c-2,Infinity,ts,app\n"
        + "3,c-3,-2.00,ts,app\n"
        + "4,c-4,,ts,app\n"
        + '5,c-5,"1,200.00",ts,app\n'
        + "6,c-6,4.999,ts,app\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert [row["order_id"] for row in good] == [6]
    assert [row["reason"] for row in bad] == ["bad_amount"] * 5


def test_edge_whitespace_only_line_is_not_empty(tmp_path):
    text = (
        "order_id,customer_id,amount\n"
        "1,c-1,5.00\n"
        "   \n"
        "2,c-2,6.00\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert len(good) == 2
    assert [row["reason"] for row in bad] == ["wrong_column_count"]
    assert bad[0]["line"] == 3


def test_edge_short_and_long_rows_fail_the_count_check(tmp_path):
    text = (
        "order_id,customer_id,amount\n"
        "1,c-1\n"
        "2,c-2,5.00,extra\n"
    )
    file = make_csv(tmp_path, text)
    good, bad = mod.read_orders(file)
    assert good == []
    assert [row["reason"] for row in bad] == [
        "wrong_column_count",
        "wrong_column_count",
    ]


def test_c15_stated_leniency_python_number_syntax_is_good():
    """C15 (Partly): int()/Decimal() syntax is accepted, as stated."""
    pos = {"order_id": 0, "customer_id": 1, "amount": 2}
    typed, reason = mod._check(["1_0", "c", "1e3"], 3, pos)
    assert reason is None
    assert typed == {"order_id": 10, "customer_id": "c",
                     "amount": Decimal("1E+3")}


def test_demo_stdout_matches_expected_file():
    script = (
        ROOT
        / "chapters/05-nested-json-csv"
        / "q12_quarantine_bad_rows.py"
    )
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = ROOT / "tests" / "expected" / "q12.txt"
    assert done.stdout == expected.read_bytes()


def test_g14_field_over_the_csv_size_limit_stops_the_load(tmp_path):
    """Pins rule 1 (G14): a structural csv.Error is not quarantined."""
    import csv

    big = "9" * (csv.field_size_limit() + 1)
    file = make_csv(tmp_path, HEADER + f"1,c1,{big},x,web\n")
    with pytest.raises(csv.Error, match="field limit"):
        mod.read_orders(file)


def test_g15_unterminated_quote_folds_later_lines_into_one_bad_row(
        tmp_path):
    """Pins the edge case (G15): the swallowed rows show up in raw."""
    file = make_csv(
        tmp_path,
        "order_id,customer_id,amount\n"
        '1,"c1,2\n2,c2,3\n3,c3,4\n',
    )
    good, bad = mod.read_orders(file)
    assert good == []
    assert [(b["line"], b["reason"]) for b in bad] == [
        (2, "wrong_column_count")
    ]
    assert "3,c3,4" in bad[0]["raw"][1]
