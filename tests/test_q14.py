import builtins
import subprocess
import sys
import tracemalloc
from pathlib import Path

from conftest import load

mod = load("chapters/06-generators-memory/q14_top_users_log.py")


class NoBulkRead:
    """File wrapper that records bulk reads instead of doing them."""

    def __init__(self, fh, calls):
        self._fh = fh
        self._calls = calls

    def read(self, *args):
        self._calls.append("read")

    def readlines(self, *args):
        self._calls.append("readlines")

    def __iter__(self):
        return iter(self._fh)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._fh.close()
        return False


def make_log(tmp_path, text, name="a.log"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_rule1_opens_utf8_with_errors_replace(tmp_path, monkeypatch):
    path = make_log(tmp_path, "user=u1\n")
    seen = []
    real_open = builtins.open

    def tracking_open(*args, **kwargs):
        seen.append(kwargs)
        return real_open(*args, **kwargs)

    monkeypatch.setattr(builtins, "open", tracking_open)
    mod.top_users_from_log(path, 5)
    assert seen == [{"encoding": "utf-8", "errors": "replace"}]


def test_rule1_never_calls_read_or_readlines(tmp_path, monkeypatch):
    path = make_log(tmp_path, "user=u1\nuser=u2\n")
    calls = []
    real_open = builtins.open

    def tracking_open(*args, **kwargs):
        return NoBulkRead(real_open(*args, **kwargs), calls)

    monkeypatch.setattr(builtins, "open", tracking_open)
    out = mod.top_users_from_log(path, 5)
    assert calls == []
    assert out["top"] == [("u1", 1), ("u2", 1)]


def test_rule1_a_bad_byte_never_crashes_the_job(tmp_path):
    path = tmp_path / "bad.log"
    path.write_bytes(b"2026-03-01T10:00:10Z user=u5 note=caf\xe9\n")
    out = mod.top_users_from_log(path, 5)
    assert out["top"] == [("u5", 1)]
    assert out["lines"] == 1
    assert out["skipped"] == 0


def test_rule2_skips_blank_lines_but_still_counts_them(tmp_path):
    path = make_log(tmp_path, "user=u1\n\n   \nuser=u1\n")
    out = mod.top_users_from_log(path, 5)
    assert out["top"] == [("u1", 2)]
    assert out["lines"] == 4
    assert out["skipped"] == 2


def test_rule2_skips_lines_without_a_user_token(tmp_path):
    path = make_log(
        tmp_path,
        "2026-03-01T10:00:04Z action=heartbeat\n"
        "2026-03-01T10:00:01Z action=view user=u1\n",
    )
    out = mod.top_users_from_log(path, 5)
    assert out["top"] == [("u1", 1)]
    assert out["skipped"] == 1


def test_rule2_skips_an_empty_user_value(tmp_path):
    path = make_log(tmp_path, "user= action=view\nuser=u9\n")
    out = mod.top_users_from_log(path, 5)
    assert out["top"] == [("u9", 1)]
    assert out["lines"] == 2
    assert out["skipped"] == 1


def test_rule3_returns_the_exact_result_shape(tmp_path):
    path = make_log(tmp_path, "user=u1\n")
    out = mod.top_users_from_log(path, 5)
    assert out == {"top": [("u1", 1)], "lines": 1, "skipped": 0}


def test_rule3_orders_by_count_then_user_ascending(tmp_path):
    path = make_log(
        tmp_path,
        "user=z\nuser=a\nuser=b\nuser=a\nuser=z\nuser=y\n",
    )
    expected = [("a", 2), ("z", 2), ("b", 1), ("y", 1)]
    assert mod.top_users_from_log(path, 10)["top"] == expected
    path.write_text(
        "user=y\nuser=b\nuser=z\nuser=a\nuser=a\nuser=z\n",
        encoding="utf-8",
    )
    assert mod.top_users_from_log(path, 10)["top"] == expected


def test_rule3_top_holds_at_most_k_users(tmp_path):
    path = make_log(
        tmp_path,
        "user=u4\nuser=u2\nuser=u0\nuser=u3\nuser=u1\n",
    )
    out = mod.top_users_from_log(path, 3)
    assert out["top"] == [("u0", 1), ("u1", 1), ("u2", 1)]
    out = mod.top_users_from_log(path, 99)
    assert len(out["top"]) == 5


def test_rule3_default_k_is_10(tmp_path):
    path = make_log(
        tmp_path, "".join(f"user=u{i:02}\n" for i in range(12))
    )
    out = mod.top_users_from_log(path)
    assert [user for user, _ in out["top"]] == [
        f"u{i:02}" for i in range(10)
    ]
    assert out["lines"] == 12


def test_rule4_memory_follows_distinct_users_not_lines(tmp_path):
    tall = tmp_path / "tall.log"
    wide = tmp_path / "wide.log"
    tall.write_text("user=u\n" * 100_000, encoding="utf-8")
    wide.write_text(
        "".join(f"user=v{i:06}\n" for i in range(20_000)),
        encoding="utf-8",
    )

    def peak(path):
        tracemalloc.start()
        mod.top_users_from_log(path, 10)
        _, top = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return top

    assert peak(tall) * 10 < peak(wide)


def test_rule5_nonpositive_k_returns_an_empty_top_but_counts(tmp_path):
    path = make_log(tmp_path, "user=u1\n\n2026-03-01T10:00:04Z a=b\n")
    for k in (0, -3):
        out = mod.top_users_from_log(path, k)
        assert out["top"] == []
        assert out["lines"] == 3
        assert out["skipped"] == 2


def test_edge_empty_file_counts_nothing(tmp_path):
    path = make_log(tmp_path, "")
    out = mod.top_users_from_log(path, 5)
    assert out == {"top": [], "lines": 0, "skipped": 0}


def test_edge_last_line_without_a_newline_is_still_read(tmp_path):
    path = make_log(tmp_path, "user=u1\nuser=u2")
    out = mod.top_users_from_log(path, 5)
    assert out["lines"] == 2
    assert out["top"] == [("u1", 1), ("u2", 1)]


def test_edge_sample_log_top_three():
    root = Path(__file__).resolve().parents[1]
    log = root / "data" / "q14_access.log"
    out = mod.top_users_from_log(log, 3)
    assert out == {
        "top": [("u1", 3), ("u2", 2), ("u3", 2)],
        "lines": 12,
        "skipped": 3,
    }


def test_demo_stdout_matches_expected_file():
    root = Path(__file__).resolve().parents[1]
    script = root / "chapters/06-generators-memory/q14_top_users_log.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = (root / "tests" / "expected" / "q14.txt").read_bytes()
    assert done.stdout == expected
