import builtins
import subprocess
import sys
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from conftest import load

mod = load("chapters/06-generators-memory/q17_merge_sorted.py")

HEADER = "ts,user,event"


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def write_shards(tmp_path, files=3, rows=4_000):
    """Demo-style sorted shards, small enough to stay fast."""
    start = datetime(2026, 3, 1, tzinfo=UTC)
    paths = []
    for i in range(files):
        lines = [HEADER]
        for j in range(rows):
            stamp = start + timedelta(seconds=3 * j + i)
            ts = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(f"{ts},u{j % 50},view")
        path = tmp_path / f"shard{i}.csv"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def test_rule1_merged_output_is_sorted_by_ts_text(tmp_path):
    texts = [
        "ts,user,event\n"
        "2026-03-01T00:00:10Z,u1,view\n"
        "2026-03-01T00:00:40Z,u4,view\n",
        "ts,user,event\n"
        "2026-03-01T00:00:20Z,u2,view\n"
        "2026-03-01T00:00:50Z,u5,view\n",
        "ts,user,event\n"
        "2026-03-01T00:00:30Z,u3,view\n"
        "2026-03-01T00:00:59Z,u6,view\n",
    ]
    paths = []
    for i, text in enumerate(texts):
        paths.append(write(tmp_path, f"shard{i}.csv", text))
    out = tmp_path / "merged.csv"
    assert mod.merge_sorted_files(paths, out) == 6
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == HEADER
    stamps = [line.split(",")[0] for line in lines[1:]]
    assert stamps == sorted(stamps)
    assert stamps == [
        "2026-03-01T00:00:10Z",
        "2026-03-01T00:00:20Z",
        "2026-03-01T00:00:30Z",
        "2026-03-01T00:00:40Z",
        "2026-03-01T00:00:50Z",
        "2026-03-01T00:00:59Z",
    ]


def test_rule2_one_header_and_the_data_row_count(tmp_path):
    a = write(
        tmp_path,
        "a.csv",
        "ts,user,event\n"
        "2026-03-01T00:00:04Z,u3,view\n"
        "2026-03-01T00:00:07Z,u7,view\n",
    )
    b = write(
        tmp_path,
        "b.csv",
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,u0,view\n"
        "2026-03-01T00:00:05Z,u5,view\n",
    )
    out = tmp_path / "merged.csv"
    rows = mod.merge_sorted_files([a, b], out)
    assert rows == 4
    assert out.read_text(encoding="utf-8") == (
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,u0,view\n"
        "2026-03-01T00:00:04Z,u3,view\n"
        "2026-03-01T00:00:05Z,u5,view\n"
        "2026-03-01T00:00:07Z,u7,view\n"
    )


def test_rule2_every_input_open_at_once_and_closed_after(
    tmp_path, monkeypatch
):
    paths = []
    for i, sec in enumerate(("04", "01", "07")):
        text = (
            "ts,user,event\n"
            f"2026-03-01T00:00:{sec}Z,u{i},view\n"
        )
        paths.append(write(tmp_path, f"shard{i}.csv", text))
    inputs = set(paths)
    handles = {}
    real_open = builtins.open

    def spy_open(*args, **kwargs):
        fh = real_open(*args, **kwargs)
        key = Path(args[0])
        if key in inputs:
            for other in handles.values():
                assert not other.closed
            handles[key] = fh
        return fh

    monkeypatch.setattr(builtins, "open", spy_open)
    out = tmp_path / "merged.csv"
    assert mod.merge_sorted_files(paths, out) == 3
    assert len(handles) == 3
    assert all(fh.closed for fh in handles.values())


def test_rule2_memory_is_one_pending_row_per_file(tmp_path):
    paths = write_shards(tmp_path)
    out_a = tmp_path / "streamed.csv"
    out_b = tmp_path / "loaded.csv"
    assert mod.merge_sorted_files(paths, out_a) == 12_000
    assert mod.merge_load_all(paths, out_b) == 12_000
    stream = mod.peak_bytes(mod.merge_sorted_files, paths, out_a)
    loaded = mod.peak_bytes(mod.merge_load_all, paths, out_b)
    assert stream > 0
    assert stream * 10 < loaded


def test_rule3_ties_keep_paths_order_then_file_order(tmp_path):
    a = write(
        tmp_path,
        "a.csv",
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,a1,view\n"
        "2026-03-01T00:00:00Z,a2,view\n",
    )
    b = write(
        tmp_path,
        "b.csv",
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,b1,view\n",
    )
    out = tmp_path / "merged.csv"

    mod.merge_sorted_files([a, b], out)
    lines = out.read_text(encoding="utf-8").splitlines()[1:]
    users = [line.split(",")[1] for line in lines]
    assert users == ["a1", "a2", "b1"]

    mod.merge_sorted_files([b, a], out)
    lines = out.read_text(encoding="utf-8").splitlines()[1:]
    users = [line.split(",")[1] for line in lines]
    assert users == ["b1", "a1", "a2"]


def test_c32_tie_order_comes_from_the_key_not_from_heapq(tmp_path,
                                                         monkeypatch):
    """Regression (C32): heapq.merge documents no tie order, so the
    file index is part of the key. Even a merge that breaks ties
    the other way keeps the earlier file first."""
    a = write(tmp_path, "a.csv",
              "ts,user,event\n2026-03-01T00:00:00Z,a1,view\n")
    b = write(tmp_path, "b.csv",
              "ts,user,event\n2026-03-01T00:00:00Z,b1,view\n")
    out = tmp_path / "merged.csv"

    def reversed_tie_merge(*iterables, key):
        rows = [x for it in reversed(iterables) for x in it]
        return iter(sorted(rows, key=key))

    monkeypatch.setattr(mod.heapq, "merge", reversed_tie_merge)
    mod.merge_sorted_files([a, b], out)
    users = [line.split(",")[1]
             for line in out.read_text(encoding="utf-8").splitlines()[1:]]
    assert users == ["a1", "b1"]


def test_rule4_wrong_header_raises_naming_the_file(tmp_path):
    good = write(
        tmp_path,
        "good.csv",
        "ts,user,event\n2026-03-01T00:00:00Z,u1,view\n",
    )
    bad = write(
        tmp_path,
        "bad.csv",
        "timestamp,user,event\n2026-03-01T00:00:00Z,u1,view\n",
    )
    out = tmp_path / "merged.csv"
    with pytest.raises(ValueError) as exc:
        mod.merge_sorted_files([good, bad], out)
    assert "bad.csv" in str(exc.value)


def test_rule4_header_only_file_contributes_zero_rows(tmp_path):
    empty = write(tmp_path, "empty.csv", "ts,user,event\n")
    full = write(
        tmp_path,
        "full.csv",
        "ts,user,event\n2026-03-01T00:00:00Z,u1,view\n",
    )
    out = tmp_path / "merged.csv"
    rows = mod.merge_sorted_files([empty, full], out)
    assert rows == 1
    assert out.read_text(encoding="utf-8") == (
        "ts,user,event\n2026-03-01T00:00:00Z,u1,view\n"
    )


def test_rule4_blank_lines_never_become_rows(tmp_path):
    a = write(
        tmp_path,
        "a.csv",
        "ts,user,event\n"
        "\n"
        "2026-03-01T00:00:00Z,u1,view\n"
        "\n"
        "\n"
        "2026-03-01T00:00:02Z,u2,view\n",
    )
    out = tmp_path / "merged.csv"
    rows = mod.merge_sorted_files([a], out)
    assert rows == 2
    assert out.read_text(encoding="utf-8") == (
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,u1,view\n"
        "2026-03-01T00:00:02Z,u2,view\n"
    )


def test_rule5_load_all_matches_streaming_byte_for_byte(tmp_path):
    a = write(
        tmp_path,
        "a.csv",
        "ts,user,event\n"
        "\n"
        "2026-03-01T00:00:00Z,a1,view\n"
        "2026-03-01T00:00:02Z,a2,view\n"
        "2026-03-01T00:00:02Z,a3,view\n",
    )
    b = write(
        tmp_path,
        "b.csv",
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,b1,view\n"
        "2026-03-01T00:00:01Z,b2,view\n",
    )
    out_a = tmp_path / "streamed.csv"
    out_b = tmp_path / "loaded.csv"
    rows_a = mod.merge_sorted_files([a, b], out_a)
    rows_b = mod.merge_load_all([a, b], out_b)
    assert rows_a == rows_b == 5
    assert out_a.read_bytes() == out_b.read_bytes()


def test_rule5_load_all_skips_the_header_check(tmp_path):
    odd = write(
        tmp_path,
        "odd.csv",
        "stamp,user,event\n"
        "2026-03-01T00:00:00Z,u1,view\n",
    )
    out = tmp_path / "merged.csv"
    rows = mod.merge_load_all([odd], out)
    assert rows == 1
    assert out.read_text(encoding="utf-8") == (
        "ts,user,event\n"
        "2026-03-01T00:00:00Z,u1,view\n"
    )


def test_rule6_peak_bytes_measures_and_stops_tracing():
    def alloc(n):
        return [0.0] * n

    small = mod.peak_bytes(alloc, 1_000)
    big = mod.peak_bytes(alloc, 1_000_000)
    assert isinstance(small, int)
    assert 0 < small < big
    assert not tracemalloc.is_tracing()


def test_edge_an_empty_file_has_no_header_and_raises(tmp_path):
    empty = write(tmp_path, "empty.csv", "")
    out = tmp_path / "merged.csv"
    with pytest.raises(ValueError) as exc:
        mod.merge_sorted_files([empty], out)
    assert "empty.csv" in str(exc.value)


def test_edge_tracing_stops_even_when_fn_raises():
    def boom():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        mod.peak_bytes(boom)
    assert not tracemalloc.is_tracing()


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    folder = root / "chapters" / "06-generators-memory"
    script = folder / "q17_merge_sorted.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = root / "tests" / "expected" / "q17.txt"
    assert done.stdout == expected.read_bytes()
