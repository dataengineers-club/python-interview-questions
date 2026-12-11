"""Grader tests for Q29: the printed answer file and the code in it."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load

SRC = "chapters/09-validation-testing/test_q29_examples.py"
ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / SRC).read_text(encoding="utf-8")
mod = load(SRC)

from mock_api import FakeOrdersAPI


def run_examples(*args):
    """Run pytest on the answer file from the companion root."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *args, SRC],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def build_fake():
    """The fake the answer's `api` fixture returns."""
    return mod.api.__wrapped__()


def _test_body_sizes():
    """Non-blank body lines of each test function in the answer file."""
    sizes = {}
    name = None
    for line in TEXT.splitlines():
        if line.startswith("def test_"):
            if name is not None:
                sizes[name] = count
            name = line[4:].split("(")[0]
            count = 0
        elif line and not line[0].isspace():
            if name is not None:
                sizes[name] = count
                name = None
        elif name is not None and line.strip():
            count += 1
    if name is not None:
        sizes[name] = count
    return sizes


def test_rule1_starts_with_the_path_line_and_the_required_imports():
    insert = "sys.path.insert(0, str(Path(__file__).resolve().parent))"
    assert insert in TEXT
    assert TEXT.index(insert) < TEXT.index("from q29_under_test import")
    root = "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))"
    assert root in TEXT
    assert TEXT.index(root) < TEXT.index("from mock_api.fake_api import")
    assert "from mock_api.fake_api import FakeOrdersAPI" in TEXT
    for banned in ("requests", "urllib", "socket", "http", "sleep"):
        assert banned not in TEXT


def test_rule2_examples_have_the_required_parametrized_cases():
    out = run_examples("--collect-only", "-v")
    assert out.count("test_normalize_email[") >= 5
    assert out.count("test_normalize_email_rejects_malformed[") >= 3


GOOD = [
    ("  ben@example.com ", "ben@example.com"),
    ("ANA@EXAMPLE.COM", "ana@example.com"),
    (None, None),
    ("", None),
    ("   ", None),
    ("cara@example.com", "cara@example.com"),
]


@pytest.mark.parametrize(("value", "expected"), GOOD)
def test_rule2_the_printed_pairs_hold(value, expected):
    assert mod.normalize_email(value) == expected


@pytest.mark.parametrize(
    "value", ["no-at.example.com", "@nodomain.com", "a@b@c.com"]
)
def test_rule2_the_three_bad_inputs_raise(value):
    with pytest.raises(ValueError):
        mod.normalize_email(value)


def test_rule3_fixture_serves_five_records_over_three_pages():
    api = mod.api.__wrapped__()
    assert isinstance(api, FakeOrdersAPI)
    assert len(api.records) == 5
    assert len({r["status"] for r in api.records}) >= 2
    sizes, cursor = [], None
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        body = api.get("/orders", params).json()
        sizes.append(len(body["items"]))
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert sizes == [2, 2, 1]


def test_rule3_count_orders_counts_across_all_pages():
    api = mod.api.__wrapped__()
    assert mod.count_orders(api, "paid") == 3
    assert len(api.calls) == 3
    assert mod.count_orders(mod.api.__wrapped__(), "open") == 1
    assert mod.count_orders(mod.api.__wrapped__(), "refunded") == 1


def test_rule3_scripted_500_on_call_2_raises_runtime_error():
    api = FakeOrdersAPI(mod.RECORDS, page_size=2, script={2: "500"})
    with pytest.raises(RuntimeError):
        mod.count_orders(api, "paid")
    assert len(api.calls) == 2


def test_rule4_write_report_writes_the_header_and_sorted_rows(tmp_path):
    counts = {"refunded": 1, "open": 1, "paid": 3}
    path = mod.write_report(tmp_path / "report.csv", counts)
    text = path.read_text(encoding="utf-8")
    assert text == "status,count\nopen,1\npaid,3\nrefunded,1\n"


def test_rule5_tests_are_small_and_named_for_the_behavior():
    sizes = _test_body_sizes()
    assert sizes
    for name, size in sizes.items():
        assert any(
            name.startswith("test_" + f)
            for f in ("normalize_email", "count_orders", "write_report")
        ), name
        assert size <= 8


def test_rule5_answer_file_passes_on_this_interpreter():
    out = run_examples()
    assert re.search(r"\d+ passed", out)


def test_edge_a_whitespace_only_string_is_as_missing_as_empty():
    assert mod.normalize_email("   ") is None


def test_edge_nothing_after_the_at_sign_raises():
    with pytest.raises(ValueError):
        mod.normalize_email("user@")


def test_edge_matches_spread_over_pages_so_lazy_clients_fail():
    api = mod.api.__wrapped__()
    page_one = api.get("/orders", {"limit": 2}).json()
    early = sum(1 for x in page_one["items"] if x["status"] == "paid")
    assert early == 2
    assert mod.count_orders(api, "paid") == 3


def test_edge_empty_counts_write_only_the_header_row(tmp_path):
    path = mod.write_report(tmp_path / "empty.csv", {})
    assert path.read_text(encoding="utf-8") == "status,count\n"


def test_edge_the_report_pins_newline_line_endings(tmp_path):
    path = mod.write_report(tmp_path / "endings.csv", {"paid": 1})
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw == b"status,count\npaid,1\n"


def test_c2_answer_file_runs_alone_from_any_folder(tmp_path):
    """Regression (C2): no reliance on tests/conftest.py or the cwd."""
    ini = tmp_path / "pytest.ini"
    ini.write_text("[pytest]\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "-p", "no:cacheprovider",
         "--rootdir", str(tmp_path), "-c", str(ini),
         str(ROOT / SRC)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert re.search(r"13 passed", done.stdout)


def test_c3_answer_test_catches_a_crlf_writer(tmp_path, monkeypatch):
    """Regression (C3): read_text() would hide \\r\\n; bytes do not."""
    import csv

    def crlf_report(path, counts):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)  # csv default lineterminator is \r\n
            w.writerow(["status", "count"])
            for status in sorted(counts):
                w.writerow([status, counts[status]])
        return Path(path)

    monkeypatch.setattr(mod, "write_report", crlf_report)
    with pytest.raises(AssertionError):
        mod.test_write_report_writes_header_rows_sorted(tmp_path)


def test_c22_answer_file_tests_nothing_after_the_at_sign():
    assert "\"user@\"" in TEXT


def test_expected_file_matches_the_real_summary_line():
    out = run_examples()
    match = re.search(r"(\d+) passed", out)
    assert match
    expected = (ROOT / "tests" / "expected" / "q29.txt").read_text(
        encoding="utf-8"
    )
    lines = expected.splitlines()
    assert lines[0] == "see test_q29_examples.py"
    assert lines[-1] == match.group(1) + " passed"
