import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load
from mock_api import FakeOrdersAPI

mod = load("chapters/08-apis/q26_checkpoint.py")

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "chapters" / "08-apis" / "q26_checkpoint.py"
EXPECTED = ROOT / "tests" / "expected" / "q26.txt"


def records(n=6, bad=(4,)):
    rows = []
    for i in range(1, n + 1):
        amount = "10.00"
        if i in bad:
            amount = "n/a"
        rows.append({"id": i, "amount": amount,
                     "updated_at": f"2026-03-01T10:0{i}:00Z"})
    return rows


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "checkpoint.json")


# Rule 1: checkpoint file format, default, atomic save
def test_rule1_missing_file_gives_fresh_state(path):
    assert mod.load_checkpoint(path) == {"cursor": None,
                                         "done": False}


def test_rule1_save_is_atomic_via_tmp_and_replace(path, monkeypatch):
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        seen.append((src, dst))
        real_replace(src, dst)

    monkeypatch.setattr(mod.os, "replace", spy)
    mod.save_checkpoint(path, {"cursor": "c2", "done": False})
    assert seen == [(path + ".tmp", path)]
    assert not os.path.exists(path + ".tmp")
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == {"cursor": "c2", "done": False}


def test_rule1_crash_while_writing_keeps_old_file(path, monkeypatch):
    mod.save_checkpoint(path, {"cursor": "c2", "done": False})

    def broken_dump(obj, f):
        f.write('{"cursor": "c')
        raise OSError("disk full")

    monkeypatch.setattr(mod.json, "dump", broken_dump)
    with pytest.raises(OSError):
        mod.save_checkpoint(path, {"cursor": "c4", "done": False})
    assert mod.load_checkpoint(path) == {"cursor": "c2",
                                         "done": False}


# Rule 2: resume from saved cursor; done means no API calls
def test_rule2_resumes_from_saved_cursor(path):
    mod.save_checkpoint(path, {"cursor": "c4", "done": False})
    api = FakeOrdersAPI(records(), page_size=2)
    store = {}
    mod.sync(api, store, {}, path)
    assert api.calls[0] == ("/orders", {"limit": 2, "cursor": "c4"})
    assert sorted(store) == [5, 6]


def test_rule2_done_returns_without_calling_api(path):
    mod.save_checkpoint(path, {"cursor": None, "done": True})
    api = FakeOrdersAPI(records(), page_size=2)
    result = mod.sync(api, {}, {}, path)
    assert api.calls == []
    assert result == {"pages": 0, "records": 0, "dead": 0}


# Rule 3: request params and non-200 status
def test_rule3_params_like_q24(path):
    api = FakeOrdersAPI(records(), page_size=2)
    mod.sync(api, {}, {}, path, limit=3)
    assert [p for _, p in api.calls] == [
        {"limit": 3},
        {"limit": 3, "cursor": "c3"},
    ]


def test_rule3_non_200_raises_and_keeps_last_page(path):
    api = FakeOrdersAPI(records(), page_size=2, script={2: "503"})
    with pytest.raises(RuntimeError, match="503"):
        mod.sync(api, {}, {}, path)
    assert mod.load_checkpoint(path) == {"cursor": "c2",
                                         "done": False}


def test_rule3_failure_on_first_page_writes_nothing(path):
    api = FakeOrdersAPI(records(), page_size=2, script={1: "500"})
    with pytest.raises(RuntimeError):
        mod.sync(api, {}, {}, path)
    assert not os.path.exists(path)


# Rule 4: validation and dead-letter list
def test_rule4_valid_upserted_invalid_dead_lettered(path):
    api = FakeOrdersAPI(records(), page_size=2)
    store, dead = {}, {}
    mod.sync(api, store, dead, path)
    assert sorted(store) == [1, 2, 3, 5, 6]
    assert store[1]["amount"] == "10.00"
    assert dead == {4: "bad amount"}


def test_rule4_bad_record_does_not_stop_job(path):
    api = FakeOrdersAPI(records(bad=(1, 2, 3)), page_size=2)
    store, dead = {}, {}
    result = mod.sync(api, store, dead, path)
    assert sorted(dead) == [1, 2, 3]
    assert sorted(store) == [4, 5, 6]
    assert result["pages"] == 3


# Rule 5: checkpoint after each page; upserts make replays safe
def test_rule5_checkpoint_saved_after_each_page(path, monkeypatch):
    saved = []
    real_save = mod.save_checkpoint

    def spy(p, state):
        saved.append(dict(state))
        real_save(p, state)

    monkeypatch.setattr(mod, "save_checkpoint", spy)
    api = FakeOrdersAPI(records(), page_size=2)
    mod.sync(api, {}, {}, path)
    assert saved == [
        {"cursor": "c2", "done": False},
        {"cursor": "c4", "done": False},
        {"cursor": None, "done": True},
    ]


def test_rule5_replaying_a_page_creates_no_duplicates(path):
    store, dead = {}, {}
    api = FakeOrdersAPI(records(), page_size=2)
    mod.sync(api, store, dead, path)
    mod.save_checkpoint(path, {"cursor": "c2", "done": False})
    api = FakeOrdersAPI(records(), page_size=2)
    mod.sync(api, store, dead, path)
    assert sorted(store) == [1, 2, 3, 5, 6]
    assert dead == {4: "bad amount"}


# Rule 6: per-run stats
def test_rule6_stats_count_this_run_only(path):
    store, dead = {}, {}
    api = FakeOrdersAPI(records(), page_size=2, script={3: "500"})
    with pytest.raises(RuntimeError):
        mod.sync(api, store, dead, path)
    api = FakeOrdersAPI(records(), page_size=2)
    result = mod.sync(api, store, dead, path)
    assert result == {"pages": 1, "records": 2, "dead": 0}


def test_rule6_full_run_stats(path):
    api = FakeOrdersAPI(records(), page_size=2)
    result = mod.sync(api, {}, {}, path)
    assert result == {"pages": 3, "records": 6, "dead": 1}


# Edge cases
@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-inf",
                                    "sNaN", "", "1,00"])
def test_edge_non_finite_or_unparsable_amount(path, amount):
    rows = [{"id": 1, "amount": amount,
             "updated_at": "2026-03-01T10:01:00Z"}]
    store, dead = {}, {}
    mod.sync(FakeOrdersAPI(rows), store, dead, path)
    assert store == {}
    assert dead == {1: "bad amount"}


@pytest.mark.parametrize("amount", ["1_000", "1e3", "٣", "1E+3"])
def test_c15_stated_leniency_decimal_syntax_is_upserted(path, amount):
    """C15 (Partly): any finite Decimal() text is valid, as stated."""
    rows = [{"id": 1, "amount": amount,
             "updated_at": "2026-03-01T10:01:00Z"}]
    store, dead = {}, {}
    mod.sync(FakeOrdersAPI(rows), store, dead, path)
    assert store == {1: rows[0]}
    assert dead == {}


def test_c8_checkpoint_is_flushed_and_fsynced_before_replace(
        path, monkeypatch):
    """Regression (C8): os.replace is atomic, not durable."""
    events = []
    real_fsync, real_replace = os.fsync, os.replace

    def fsync(fd):
        with open(path + ".tmp", encoding="utf-8") as f:
            events.append(("fsync", f.read()))
        real_fsync(fd)

    def replace(src, dst):
        events.append(("replace", dst))
        real_replace(src, dst)

    monkeypatch.setattr(mod.os, "fsync", fsync)
    monkeypatch.setattr(mod.os, "replace", replace)
    mod.save_checkpoint(path, {"cursor": "c2", "done": False})
    assert events == [
        ("fsync", '{"cursor": "c2", "done": false}'),
        ("replace", path),
    ]


@pytest.mark.parametrize("amount", [10.0, 10, None])
def test_edge_amount_not_a_string(path, amount):
    rows = [{"id": 1, "amount": amount,
             "updated_at": "2026-03-01T10:01:00Z"}]
    dead = {}
    mod.sync(FakeOrdersAPI(rows), {}, dead, path)
    assert dead == {1: "bad amount"}


def test_edge_missing_amount_key(path):
    rows = [{"id": 1, "updated_at": "2026-03-01T10:01:00Z"}]
    dead = {}
    mod.sync(FakeOrdersAPI(rows), {}, dead, path)
    assert dead == {1: "bad amount"}


def test_edge_server_repeats_a_page(path):
    api = FakeOrdersAPI(records(), page_size=2, repeat_page=2)
    store, dead = {}, {}
    result = mod.sync(api, store, dead, path)
    assert result["pages"] == 4
    assert sorted(store) == [1, 2, 3, 5, 6]
    assert dead == {4: "bad amount"}


def test_edge_empty_source_marks_done(path):
    api = FakeOrdersAPI([], page_size=2)
    result = mod.sync(api, {}, {}, path)
    assert result == {"pages": 1, "records": 0, "dead": 0}
    assert mod.load_checkpoint(path) == {"cursor": None,
                                         "done": True}


def test_edge_second_run_after_success_is_a_no_op(path):
    store = {}
    mod.sync(FakeOrdersAPI(records(), page_size=2), store, {}, path)
    api = FakeOrdersAPI(records(), page_size=2)
    assert mod.sync(api, store, {}, path)["pages"] == 0
    assert api.calls == []


def test_demo_output_matches_expected():
    out = subprocess.run([sys.executable, str(SCRIPT)],
                         capture_output=True, text=True, check=True)
    assert out.stdout == EXPECTED.read_text(encoding="utf-8")
