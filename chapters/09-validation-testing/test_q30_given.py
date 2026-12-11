import importlib, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
window_sum = importlib.import_module(
    os.environ.get("Q30_MODULE", "q30_window_sum")).window_sum

S, E = "2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z"


def test_inside():
    rows = [{"ts": "2026-03-01T12:00:00Z", "amount": 5}]
    assert window_sum(rows, S, E) == 5


def test_end_is_excluded():
    rows = [{"ts": "2026-03-02T00:00:00Z", "amount": 5}]
    assert window_sum(rows, S, E) == 0


def test_start_is_included():
    rows = [{"ts": "2026-03-01T00:00:00Z", "amount": 5}]
    assert window_sum(rows, S, E) == 5


def test_other_offset_inside():
    rows = [{"ts": "2026-03-02T01:00:00+03:00", "amount": 7}]
    assert window_sum(rows, S, E) == 7


def test_empty():
    assert window_sum([], S, E) == 0


def test_cents():
    rows = [{"ts": "2026-03-01T01:00:00Z", "amount": 0.1},
            {"ts": "2026-03-01T02:00:00Z", "amount": 0.2}]
    assert window_sum(rows, S, E) == 0.3
