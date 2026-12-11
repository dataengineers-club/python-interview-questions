import builtins
import csv
import json
import subprocess
import sys
import tracemalloc
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/06-generators-memory/q16_pipeline.py")


def make_csv(tmp_path, text, name="in.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def track_open(monkeypatch, handles):
    """Patch builtins.open to record every handle it returns."""
    real_open = builtins.open

    def recording_open(*args, **kwargs):
        fh = real_open(*args, **kwargs)
        handles.append(fh)
        return fh

    monkeypatch.setattr(builtins, "open", recording_open)


def counting_rows(n):
    """A row source that records how far the consumer has pulled."""
    pulled = []

    def source():
        for i in range(n):
            pulled.append(i)
            yield {"id": str(i + 1), "amount": "1.00"}

    return source(), pulled


class WriteCounter:
    """File wrapper that records the line count of each writelines."""

    def __init__(self, fh, calls):
        self._fh = fh
        self._calls = calls

    def writelines(self, lines):
        lines = list(lines)
        self._calls.append(len(lines))
        self._fh.writelines(lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._fh.close()
        return False


def sample_csv():
    root = Path(__file__).resolve().parents[1]
    return root / "data" / "q16_payments.csv"


def test_rule1_yields_dict_rows_with_header_keys(tmp_path):
    path = make_csv(tmp_path, "id,amount\n1,2.00\n")
    rows = list(mod.read_rows(path))
    assert rows == [{"id": "1", "amount": "2.00"}]


def test_rule1_opens_utf8_newline_empty_inside_the_generator(
    tmp_path, monkeypatch
):
    path = make_csv(tmp_path, "id,amount\n1,2.00\n")
    seen = []
    real_open = builtins.open

    def tracking_open(*args, **kwargs):
        seen.append(kwargs)
        return real_open(*args, **kwargs)

    monkeypatch.setattr(builtins, "open", tracking_open)
    rows = mod.read_rows(path)
    assert seen == []
    next(rows)
    assert seen == [{"encoding": "utf-8", "newline": ""}]


def test_rule1_closes_the_file_when_the_generator_ends(
    tmp_path, monkeypatch
):
    path = make_csv(tmp_path, "id,amount\n1,2.00\n2,3.00\n")
    handles = []
    track_open(monkeypatch, handles)
    rows = list(mod.read_rows(path))
    assert len(rows) == 2
    assert handles[0].closed


def test_rule1_closing_the_generator_early_closes_the_file(
    tmp_path, monkeypatch
):
    path = make_csv(tmp_path, "id,amount\n1,2.00\n2,3.00\n")
    handles = []
    track_open(monkeypatch, handles)
    rows = mod.read_rows(path)
    next(rows)
    rows.close()
    assert handles[0].closed


def test_rule1_a_reader_returned_from_a_with_block_is_dead(tmp_path):
    path = make_csv(tmp_path, "id,amount\n1,2.00\n")

    def wrong(path):
        with open(path, encoding="utf-8", newline="") as fh:
            return csv.DictReader(fh)

    reader = wrong(path)
    with pytest.raises(ValueError):
        next(reader)


def test_rule2_yields_int_id_amount_text_and_counts():
    stats = {"read": 0, "bad": 0}
    rows = [
        {"id": "1", "amount": "2.00"},
        {"id": "x", "amount": "1.00"},
        {"id": "3", "amount": " 0.50 "},
    ]
    out = list(mod.clean(rows, stats))
    assert out == [
        {"id": 1, "amount": "2.00"},
        {"id": 3, "amount": "0.50"},
    ]
    assert stats == {"read": 3, "bad": 1}


def test_rule2_id_must_be_a_stripped_positive_integer():
    stats = {"read": 0, "bad": 0}
    rows = [
        {"id": " 4 ", "amount": "1.00"},
        {"id": "0", "amount": "1.00"},
        {"id": "-3", "amount": "1.00"},
        {"id": "2.5", "amount": "1.00"},
        {"id": "", "amount": "1.00"},
    ]
    out = list(mod.clean(rows, stats))
    assert out == [{"id": 4, "amount": "1.00"}]
    assert stats == {"read": 5, "bad": 4}


def test_rule2_amount_must_be_finite_and_at_least_zero():
    stats = {"read": 0, "bad": 0}
    rows = [
        {"id": "1", "amount": "12.50"},
        {"id": "2", "amount": "-2"},
        {"id": "3", "amount": "NaN"},
        {"id": "4", "amount": "Infinity"},
        {"id": "5", "amount": "abc"},
    ]
    out = list(mod.clean(rows, stats))
    assert out == [{"id": 1, "amount": "12.50"}]
    assert stats == {"read": 5, "bad": 4}


def test_rule3_writes_json_lines_and_counts_batches(tmp_path):
    out_path = tmp_path / "out.jsonl"
    records = counting_rows(5)[0]
    batches = mod.write_jsonl(records, out_path, 2)
    assert batches == 3
    text = out_path.read_text(encoding="utf-8")
    assert text.endswith("\n")
    lines = text.splitlines()
    assert len(lines) == 5
    assert json.loads(lines[0]) == {"id": "1", "amount": "1.00"}
    assert json.loads(lines[4]) == {"id": "5", "amount": "1.00"}


def test_rule3_one_writelines_call_per_batch(tmp_path, monkeypatch):
    out_path = tmp_path / "out.jsonl"
    calls = []
    real_open = builtins.open

    def counting_open(*args, **kwargs):
        fh = real_open(*args, **kwargs)
        if Path(args[0]) == out_path:
            return WriteCounter(fh, calls)
        return fh

    monkeypatch.setattr(builtins, "open", counting_open)
    records = counting_rows(5)[0]
    batches = mod.write_jsonl(records, out_path, 2)
    assert batches == 3
    assert calls == [2, 2, 1]


def test_rule3_size_below_one_raises_value_error(tmp_path):
    out_path = tmp_path / "out.jsonl"
    for size in (0, -1):
        with pytest.raises(ValueError):
            mod.write_jsonl(counting_rows(3)[0], out_path, size)


def test_rule3_size_check_fires_before_any_record_is_pulled(tmp_path):
    out_path = tmp_path / "out.jsonl"
    source, pulled = counting_rows(3)
    with pytest.raises(ValueError):
        mod.write_jsonl(source, out_path, 0)
    assert pulled == []


def test_rule4_run_returns_exact_stats_on_the_sample(tmp_path):
    out_path = tmp_path / "out.jsonl"
    out = mod.run(sample_csv(), out_path, size=2)
    assert out == {"read": 7, "bad": 3, "written": 4, "batches": 2}
    lines = out_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4
    assert json.loads(lines[0]) == {"id": 1, "amount": "12.50"}
    assert json.loads(lines[-1]) == {"id": 7, "amount": "99.99"}


def test_rule4_default_size_is_100(tmp_path):
    out_path = tmp_path / "out.jsonl"
    out = mod.run(sample_csv(), out_path)
    assert out["batches"] == 1
    assert len(out_path.read_text(encoding="utf-8").splitlines()) == 4


def test_rule4_clean_pulls_one_row_at_a_time():
    stats = {"read": 0, "bad": 0}
    source, pulled = counting_rows(6)
    stream = mod.clean(source, stats)
    assert next(stream) == {"id": 1, "amount": "1.00"}
    assert pulled == [0]
    assert next(stream) == {"id": 2, "amount": "1.00"}
    assert pulled == [0, 1]


def test_rule4_a_generator_has_no_len_and_runs_once(tmp_path):
    path = make_csv(tmp_path, "id,amount\n1,1.00\n2,2.00\n")
    rows = mod.read_rows(path)
    with pytest.raises(TypeError):
        len(rows)
    assert len(list(rows)) == 2
    assert list(rows) == []


def test_rule4_no_stage_builds_a_list_of_all_rows(tmp_path):
    n = 30_000
    rows_text = "".join(f"{i},1.00\n" for i in range(1, n + 1))
    path = make_csv(tmp_path, "id,amount\n" + rows_text)
    out_path = tmp_path / "out.jsonl"

    tracemalloc.start()
    mod.run(path, out_path, size=100)
    _, peak_stream = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    tracemalloc.start()
    eager = [{"id": i, "amount": "1.00"} for i in range(1, n + 1)]
    _, peak_eager = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert len(eager) == n
    assert peak_stream * 10 < peak_eager


def test_rule5_read_equals_written_plus_bad(tmp_path):
    cases = [
        "",
        "id,amount\n",
        "id,amount\nx,1.00\n",
        "id,amount\n1,1.00\n2,2.00\n",
        "id,amount\n1,1.00\nx,9\n3,-1\n4,NaN\n",
    ]
    for text in cases:
        path = make_csv(tmp_path, text)
        out_path = tmp_path / "out.jsonl"
        out = mod.run(path, out_path, size=3)
        assert out["read"] == out["written"] + out["bad"]
        lines = out_path.read_text(encoding="utf-8").splitlines()
        assert out["written"] == len(lines)


def test_c21_written_is_measured_and_a_lost_batch_raises(
        tmp_path, monkeypatch):
    """Regression (C21): written was read - bad, true by construction."""
    path = make_csv(tmp_path, "id,amount\n1,1.00\n2,2.00\n3,3.00\n")
    out_path = tmp_path / "out.jsonl"
    assert mod.run(path, out_path, size=2)["written"] == 3

    def first_batch_only(records, n):
        everything = list(records)  # pulls (and counts) every row
        return [tuple(everything[:n])]

    monkeypatch.setattr(mod, "batched", first_batch_only)
    with pytest.raises(RuntimeError, match="reconcile"):
        mod.run(path, out_path, size=2)


def test_c15_stated_leniency_python_number_syntax_is_accepted():
    """C15 (Partly): int()/Decimal() syntax is the stated rule here,
    so underscores, exponents and non-ASCII digits pass on purpose."""
    stats = {"read": 0, "bad": 0}
    rows = [
        {"id": "1_0", "amount": "1.00"},
        {"id": "\u0663", "amount": "1_000"},
        {"id": "5", "amount": "1e3"},
    ]
    out = list(mod.clean(rows, stats))
    assert out == [{"id": 10, "amount": "1.00"},
                   {"id": 3, "amount": "1_000"},
                   {"id": 5, "amount": "1e3"}]
    assert stats == {"read": 3, "bad": 0}


def test_edge_a_short_row_is_bad_not_a_crash(tmp_path):
    path = make_csv(tmp_path, "id,amount\n8\n")
    stats = {"read": 0, "bad": 0}
    out = list(mod.clean(mod.read_rows(path), stats))
    assert out == []
    assert stats == {"read": 1, "bad": 1}


def test_edge_a_zero_amount_is_valid():
    stats = {"read": 0, "bad": 0}
    rows = [{"id": "6", "amount": "0"}]
    assert list(mod.clean(rows, stats)) == [{"id": 6, "amount": "0"}]
    assert stats == {"read": 1, "bad": 0}


def test_edge_a_header_only_csv_writes_an_empty_file(tmp_path):
    path = make_csv(tmp_path, "id,amount\n")
    out_path = tmp_path / "out.jsonl"
    out = mod.run(path, out_path, size=2)
    assert out == {"read": 0, "bad": 0, "written": 0, "batches": 0}
    assert out_path.read_text(encoding="utf-8") == ""


def test_rule2_keeps_valid_amount_text_verbatim():
    stats = {"read": 0, "bad": 0}
    rows = [{"id": "9", "amount": "1e3"}]
    assert list(mod.clean(rows, stats)) == [{"id": 9, "amount": "1e3"}]
    assert stats == {"read": 1, "bad": 0}


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/06-generators-memory/q16_pipeline.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q16.txt").read_bytes()
    assert done.stdout == expected
