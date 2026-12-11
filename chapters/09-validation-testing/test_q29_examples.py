"""Tests for the three functions in q29_under_test.py."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mock_api.fake_api import FakeOrdersAPI
from q29_under_test import count_orders, normalize_email
from q29_under_test import write_report

RECORDS = [
    {"id": 1, "status": "paid", "updated_at": "2026-01-01"},
    {"id": 2, "status": "paid", "updated_at": "2026-01-02"},
    {"id": 3, "status": "open", "updated_at": "2026-01-03"},
    {"id": 4, "status": "paid", "updated_at": "2026-01-04"},
    {"id": 5, "status": "refunded", "updated_at": "2026-01-05"},
]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  ben@example.com ", "ben@example.com"),
        ("ANA@EXAMPLE.COM", "ana@example.com"),
        (None, None),
        ("", None),
        ("   ", None),
        ("cara@example.com", "cara@example.com"),
    ],
)
def test_normalize_email(value, expected):
    assert normalize_email(value) == expected


@pytest.mark.parametrize(
    "value",
    ["no-at.example.com", "@nodomain.com", "a@b@c.com", "user@"],
)
def test_normalize_email_rejects_malformed(value):
    with pytest.raises(ValueError):
        normalize_email(value)


@pytest.fixture
def api():
    return FakeOrdersAPI(RECORDS, page_size=2)


def test_count_orders_counts_every_page(api):
    assert count_orders(api, "paid") == 3
    assert len(api.calls) == 3


def test_count_orders_raises_when_call_2_fails():
    api = FakeOrdersAPI(RECORDS, page_size=2, script={2: "500"})
    with pytest.raises(RuntimeError):
        count_orders(api, "paid")


def test_write_report_writes_header_rows_sorted(tmp_path):
    counts = {"paid": 3, "open": 1}
    path = write_report(tmp_path / "report.csv", counts)
    raw = path.read_bytes()
    assert raw == b"status,count\nopen,1\npaid,3\n"
