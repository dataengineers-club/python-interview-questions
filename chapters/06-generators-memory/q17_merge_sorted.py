"""Merge already-sorted CSVs two ways and watch peak memory."""

import csv
import heapq
import tempfile
import tracemalloc
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

HEADER = "ts,user,event"
BUF = 8192


def _open(path, mode="r"):
    """One open rule: UTF-8, raw newlines, small fixed buffer."""
    return open(
        path,
        mode,
        encoding="utf-8",
        newline="",
        buffering=BUF,
    )


def _rows(fh, path):
    """Check the header, then yield this file's non-blank rows."""
    reader = csv.reader(fh)
    if next(reader, None) != ["ts", "user", "event"]:
        raise ValueError(f"{path}: header is not {HEADER}")
    for row in reader:
        if row:
            yield row


def _tagged(rows, index):
    """Key by (ts, file index): ties go to the earlier file."""
    for row in rows:
        yield (row[0], index), row


def merge_sorted_files(paths, out_path) -> int:
    """Stream-merge sorted inputs; return the row count."""
    written = 0
    with ExitStack() as stack:
        fhs = [stack.enter_context(_open(p)) for p in paths]
        streams = [_tagged(_rows(fh, p), i)
                   for i, (fh, p) in enumerate(zip(fhs, paths))]
        merged = heapq.merge(*streams, key=lambda pair: pair[0])
        out = stack.enter_context(_open(out_path, "w"))
        out.write(HEADER + "\n")
        for _key, row in merged:
            out.write(",".join(row) + "\n")
            written += 1
    return written


def merge_load_all(paths, out_path) -> int:
    """The load-everything twin: one list, one sorted call."""
    rows = []
    for p in paths:
        with _open(p) as fh:
            reader = csv.reader(fh)
            next(reader, None)
            for row in reader:
                if row:
                    rows.append(row)
    ordered = sorted(rows, key=lambda row: row[0])
    with _open(out_path, "w") as fh:
        fh.write(HEADER + "\n")
        fh.writelines(",".join(row) + "\n" for row in ordered)
    return len(ordered)


def peak_bytes(fn, *args) -> int:
    """Peak traced bytes one call allocates."""
    tracemalloc.start()
    try:
        fn(*args)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak


def _demo_inputs(tmp):
    """Write three sorted shards of 20,000 rows; return paths."""
    start = datetime(2026, 3, 1, tzinfo=UTC)
    paths = []
    for i in range(3):
        path = tmp / f"shard{i}.csv"
        with _open(path, "w") as fh:
            fh.write(HEADER + "\n")
            for j in range(20_000):
                ts = start + timedelta(seconds=3 * j + i)
                line = f"{ts:%Y-%m-%dT%H:%M:%SZ},u{j % 50},view"
                fh.write(line + "\n")
        paths.append(path)
    return paths


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        paths = _demo_inputs(tmp)
        a = tmp / "streamed.csv"
        b = tmp / "loaded.csv"
        rows = merge_sorted_files(paths, a)
        merge_load_all(paths, b)
        same = a.read_bytes() == b.read_bytes()
        stream = peak_bytes(merge_sorted_files, paths, a)
        loaded = peak_bytes(merge_load_all, paths, b)
        print(f"rows: {rows}")
        print(f"same output: {same}")
        print(f"streaming peak under 10% of load-all: "
              f"{stream * 10 < loaded}")
