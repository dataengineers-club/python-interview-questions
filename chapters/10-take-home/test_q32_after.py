import io
import json
import logging
import sys
from decimal import Decimal
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import q32_etl_after as etl  # noqa: E402

CUSTOMERS = {"customers": [{"id": "c1", "country": "DE"},
                           {"id": "c2", "country": "BR"}]}
ORDERS_CSV = (
    "order_id,customer_id,amount\n"
    "1,c1,10.10\n"
    "2,c2,5.00\n"
    "3,c1,abc\n"
    "4,c9,7.00\n"
    "5,c1\n"
    "6,c1,0.20\n"
)


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def __call__(self, url, timeout=None):
        self.calls.append((url, timeout))
        return io.BytesIO(json.dumps(self.payload).encode())


def write_orders(tmp_path, text=ORDERS_CSV):
    path = tmp_path / "orders.csv"
    path.write_text(text, encoding="utf-8")
    return path


def order(oid, cid, amount, country=None):
    row = {"order_id": oid, "customer_id": cid,
           "amount": Decimal(amount)}
    if country is not None:
        row["country"] = country
    return row


# fetch_customers


def test_fetch_passes_url_and_timeout_to_opener():
    opener = FakeOpener(CUSTOMERS)
    etl.fetch_customers("http://x/customers", opener=opener)
    assert opener.calls == [("http://x/customers", 10)]


def test_fetch_custom_timeout_is_used():
    opener = FakeOpener(CUSTOMERS)
    etl.fetch_customers("http://x", opener=opener, timeout=3)
    assert opener.calls[0][1] == 3


def test_fetch_returns_id_to_country():
    opener = FakeOpener(CUSTOMERS)
    out = etl.fetch_customers("http://x", opener=opener)
    assert out == {"c1": "DE", "c2": "BR"}


# load_orders


def test_load_good_rows_use_decimal(tmp_path):
    good, _ = etl.load_orders(write_orders(tmp_path))
    assert [o["order_id"] for o in good] == ["1", "2", "4", "6"]
    assert good[0]["amount"] == Decimal("10.10")
    assert isinstance(good[0]["amount"], Decimal)


def test_load_header_is_not_data(tmp_path):
    good, bad = etl.load_orders(write_orders(tmp_path))
    assert all(o["order_id"] != "order_id" for o in good)
    assert all(b["line"] != 1 for b in bad)


def test_load_bad_rows_have_physical_line_numbers(tmp_path):
    _, bad = etl.load_orders(write_orders(tmp_path))
    assert bad == [{"line": 4, "reason": "bad amount"},
                   {"line": 6, "reason": "missing field"}]


BAD_AMOUNTS = ["nan", "inf", "-Infinity", ""]


@pytest.mark.parametrize("amount", BAD_AMOUNTS)
def test_load_non_finite_or_empty_amount_is_bad(tmp_path,
                                                amount):
    text = f"order_id,customer_id,amount\n1,c1,{amount}\n"
    good, bad = etl.load_orders(write_orders(tmp_path, text))
    assert good == []
    assert bad[0]["line"] == 2


def test_load_header_only_gives_empty_lists(tmp_path):
    text = "order_id,customer_id,amount\n"
    path = write_orders(tmp_path, text)
    assert etl.load_orders(path) == ([], [])


# add_country


def test_add_country_uses_lookup_and_splits_unknown():
    orders = [order("1", "c1", "1"), order("4", "c9", "7")]
    matched, unmatched = etl.add_country(orders, {"c1": "DE"})
    assert matched == [order("1", "c1", "1", "DE")]
    assert unmatched == [order("4", "c9", "7")]


def test_add_country_does_not_mutate_inputs():
    orders = [order("1", "c1", "1")]
    etl.add_country(orders, {"c1": "DE"})
    assert "country" not in orders[0]


def test_add_country_keeps_no_state_between_calls():
    etl.add_country([order("1", "c1", "1")], {"c1": "DE"})
    matched, _ = etl.add_country([order("2", "c1", "2")],
                                 {"c1": "DE"})
    assert [o["order_id"] for o in matched] == ["2"]


# totals_by_country


def test_totals_are_exact_decimals_with_sorted_keys():
    orders = [order("1", "c1", "0.10", "DE"),
              order("2", "c2", "5", "BR"),
              order("3", "c1", "0.20", "DE")]
    totals = etl.totals_by_country(orders)
    assert list(totals) == ["BR", "DE"]
    assert totals["DE"] == Decimal("0.30")


# write_report


def test_write_report_text(tmp_path):
    out = tmp_path / "report.csv"
    totals = {"BR": Decimal("5"), "DE": Decimal("10.30")}
    etl.write_report(out, totals)
    data = out.read_bytes()  # bytes: read_text() hides \r\n
    assert data == b"country,total\nBR,5.00\nDE,10.30\n"


# main


def test_main_end_to_end_with_logging(tmp_path, caplog):
    api = tmp_path / "customers.json"
    api.write_text(json.dumps(CUSTOMERS), encoding="utf-8")
    out = tmp_path / "report.csv"
    argv = ["--orders", str(write_orders(tmp_path)),
            "--out", str(out), "--api-url", api.as_uri()]
    with caplog.at_level(logging.INFO):
        assert etl.main(argv) == 0
    report = out.read_bytes()
    assert report == b"country,total\nBR,5.00\nDE,10.30\n"
    messages = [r.getMessage() for r in caplog.records]
    assert "rows read: 6" in messages
    assert "bad rows: 2" in messages
    assert "unmatched orders: 1" in messages
    assert "countries written: 2" in messages
    warnings = [r for r in caplog.records
                if r.levelno == logging.WARNING]
    assert len(warnings) == 1


def test_main_requires_all_arguments():
    with pytest.raises(SystemExit):
        etl.main(["--orders", "x.csv"])


# Rule 3 and the import itself


def test_lines_fit_and_only_stdlib_is_imported():
    source = Path(etl.__file__).read_text(encoding="utf-8")
    assert all(len(line) <= 66 for line in source.splitlines())
    allowed = {"argparse", "csv", "json", "logging",
               "urllib.request", "decimal"}
    for line in source.splitlines():
        if line.startswith(("import ", "from ")):
            assert line.split()[1] in allowed
