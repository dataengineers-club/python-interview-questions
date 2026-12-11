import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load
from mock_api.fake_api import FakeOrdersAPI, Response

mod = load("chapters/08-apis/q24_paginate.py")


def rec(i):
    return {"id": i, "updated_at": f"2026-03-01T10:0{i}:00Z"}


def api_of(n=5, **kwargs):
    records = [rec(i) for i in range(1, n + 1)]
    return FakeOrdersAPI(records, **kwargs)


class StubAPI:
    """Serves scripted 200 pages and records every call."""

    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []

    def get(self, path, params=None):
        self.calls.append((path, params))
        return Response(200, self.pages.pop(0))


def test_rule1_first_request_has_no_cursor_later_ones_do():
    api = api_of()
    ids = [r["id"] for r in mod.fetch_all(api, limit=3)]
    assert ids == [1, 2, 3, 4, 5]
    assert api.calls[0] == ("/orders", {"limit": 3})
    later = ("/orders", {"limit": 3, "cursor": "c3"})
    assert api.calls[1] == later


def test_rule2_stops_when_next_cursor_is_none():
    api = api_of()
    out = list(mod.fetch_all(api))
    assert out == [rec(i) for i in range(1, 6)]
    assert len(api.calls) == 3


def test_rule2_empty_page_with_a_cursor_is_not_the_end():
    pages = [
        {"items": [rec(1)], "next_cursor": "c1"},
        {"items": [], "next_cursor": "c7"},
        {"items": [rec(8)], "next_cursor": None},
    ]
    api = StubAPI(pages)
    ids = [r["id"] for r in mod.fetch_all(api)]
    assert ids == [1, 8]
    assert len(api.calls) == 3


def test_rule3_non_200_raises_runtime_error_naming_the_status():
    api = api_of(script={1: "500"})
    with pytest.raises(RuntimeError) as exc:
        list(mod.fetch_all(api))
    assert "500" in str(exc.value)
    assert len(api.calls) == 1


def test_rule4_never_yields_an_id_twice_when_a_page_repeats():
    api = api_of(page_size=2, repeat_page=2)
    ids = [r["id"] for r in mod.fetch_all(api)]
    assert ids == [1, 2, 3, 4, 5]
    assert len(api.calls) == 4


def test_rule5_more_than_max_pages_raises():
    pages = [
        {"items": [rec(i)], "next_cursor": f"c{i}"}
        for i in range(1, 30)
    ]
    api = StubAPI(pages)
    with pytest.raises(RuntimeError) as exc:
        list(mod.fetch_all(api, max_pages=3))
    assert "3" in str(exc.value)
    assert len(api.calls) == 3


def test_rule5_exactly_max_pages_is_allowed():
    api = api_of()
    ids = [r["id"] for r in mod.fetch_all(api, max_pages=3)]
    assert ids == [1, 2, 3, 4, 5]
    assert len(api.calls) == 3


def test_rule6_next_on_a_fresh_generator_makes_one_request():
    api = api_of()
    gen = mod.fetch_all(api)
    assert len(api.calls) == 0
    assert next(gen) == rec(1)
    assert len(api.calls) == 1


def test_rule6_a_page_is_fetched_only_when_needed():
    api = api_of()
    gen = mod.fetch_all(api)
    assert next(gen)["id"] == 1
    assert next(gen)["id"] == 2
    assert len(api.calls) == 1
    assert next(gen)["id"] == 3
    assert len(api.calls) == 2


def test_edge_failure_mid_stream_keeps_earlier_pages():
    api = api_of(script={2: "500"})
    got = []
    with pytest.raises(RuntimeError) as exc:
        for r in mod.fetch_all(api):
            got.append(r["id"])
    assert got == [1, 2]
    assert "500" in str(exc.value)


def test_edge_abandoning_the_generator_costs_no_more_requests():
    api = api_of()
    gen = mod.fetch_all(api)
    next(gen)
    gen.close()
    assert len(api.calls) == 1


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/08-apis/q24_paginate.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q24.txt")
    assert done.stdout == expected.read_bytes()
