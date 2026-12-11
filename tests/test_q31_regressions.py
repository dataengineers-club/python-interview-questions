"""Regression tests for review findings on Q31 (C24, G28, G61, G67, G73)."""

import csv
import io
import json

import pytest

from conftest import ROOT, load
from mock_api import FakeOrdersAPI
from mock_api.fake_api import Response

pipeline = load("chapters/10-take-home/q31/pipeline.py")
CUSTOMERS_CSV = ROOT / "data" / "q31_customers.csv"


def test_c24_short_csv_row_is_cleaned_not_a_crash():
    text = ("customer_id,name,country,signup_date\n"
            "c9,Zed\n"
            "c1, Ana ,br,2025-11-02\n")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows[0]["country"] is None  # DictReader restval
    out = pipeline.clean_customers(rows)
    assert out == [
        {"customer_id": "c1", "name": "Ana", "country": "BR",
         "signup_date": "2025-11-02"},
        {"customer_id": "c9", "name": "Zed", "country": None,
         "signup_date": ""},
    ]


def test_g61_long_csv_row_drops_extras_not_a_crash():
    text = ("customer_id,name,country,signup_date\n"
            "c1,Ana,br,2025-11-02\n"
            "c1,Bea,at,2025-11-03,EXTRA,MORE\n"
            "c2,Cy,de,2025-11-04,EXTRA\n")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows[1][None] == ["EXTRA", "MORE"]  # DictReader restkey
    out = pipeline.clean_customers(rows)
    assert out == [
        {"customer_id": "c1", "name": "Ana", "country": "BR",
         "signup_date": "2025-11-02"},
        {"customer_id": "c2", "name": "Cy", "country": "DE",
         "signup_date": "2025-11-04"},
    ]


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-Infinity", "sNaN"])
def test_g67_non_finite_amount_raises_a_clear_value_error(amount):
    records = [{"id": 7, "customer_id": "c1", "status": "paid",
                "amount": amount, "updated_at": "2026-03-01T00:00:00Z"}]
    with pytest.raises(ValueError, match="order 7: bad amount"):
        pipeline.clean_orders(records)


class EndlessAPI:
    """Always answers 200 with the same non-null cursor."""

    def __init__(self):
        self.calls = 0

    def get(self, path, params):
        self.calls += 1
        return Response(200, {"items": [], "next_cursor": "c0"})


def test_g28_extract_stops_a_cursor_that_never_ends(tmp_path):
    api = EndlessAPI()
    with pytest.raises(RuntimeError, match="no last page after 3"):
        pipeline.extract(api, CUSTOMERS_CSV, tmp_path / "raw",
                         max_pages=3)
    assert api.calls == 3
    assert not (tmp_path / "raw" / "orders.jsonl").exists()


def test_g73_demo_limit_makes_the_sample_page_three_times(tmp_path):
    sample = ROOT / "data" / "q31_orders.json"
    records = json.loads(sample.read_text(encoding="utf-8"))
    api = FakeOrdersAPI(records)
    result = pipeline.run(api, CUSTOMERS_CSV, tmp_path, limit=5)
    assert len(records) == 12
    assert [p["limit"] for _, p in api.calls] == [5, 5, 5]
    assert "cursor" in api.calls[-1][1]
    assert result["orders_by_status"] == [
        ("cancelled", 1), ("new", 1), ("paid", 9), ("refunded", 1)]
