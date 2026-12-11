"""Convert JSON Lines into a typed CSV and report bad records."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = [("event_id", "int", True), ("user_id", "str", True),
          ("score", "int", False)]


def _no_constant(name):
    """Reject NaN, Infinity, -Infinity: not standard JSON."""
    raise ValueError(f"non-standard JSON constant {name}")


def _build_row(obj, schema):
    """Return (row, None), or (None, reason) for one object."""
    row = []
    for name, kind, required in schema:
        value = obj.get(name)
        if value is None:
            if required:
                return None, "missing:" + name
            row.append("")
            continue
        if kind == "str":
            if not isinstance(value, str):
                return None, "bad_type:" + name
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:  # a lone surrogate
                return None, "bad_type:" + name
            row.append(value)
            continue
        if isinstance(value, bool):
            return None, "bad_type:" + name
        if not isinstance(value, (int, str)):
            return None, "bad_type:" + name
        if isinstance(value, str):
            try:
                value = int(value.strip())
            except ValueError:
                return None, "bad_type:" + name
        row.append(value)
    return row, None


def jsonl_to_csv(in_path, out_path, schema) -> dict:
    """Stream JSONL into a typed CSV; return the load report."""
    names = [name for name, _kind, _req in schema]
    known = set(names)
    read = written = 0
    bad = []
    unknown = {}
    with open(in_path, encoding="utf-8") as src, open(
        out_path, "w", encoding="utf-8", newline=""
    ) as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(names)
        for line_no, raw in enumerate(src, start=1):
            if not raw.strip():
                continue
            read += 1
            try:
                obj = json.loads(raw, parse_constant=_no_constant)
                if not isinstance(obj, dict):
                    obj = None
                    reason = "not_object"
            except ValueError:  # JSONDecodeError, huge ints
                obj = None
                reason = "invalid_json"
            if obj is None:
                bad.append({"line": line_no, "reason": reason})
                continue
            for name in obj:
                if name not in known:
                    unknown[name] = unknown.get(name, 0) + 1
            row, reason = _build_row(obj, schema)
            if reason is None:
                writer.writerow(row)
                written += 1
            else:
                bad.append({"line": line_no, "reason": reason})
    return {
        "read": read, "written": written, "bad": bad,
        "unknown_fields": dict(sorted(unknown.items())),
    }


HERE = Path(__file__).resolve().parents[2]
SAMPLE = HERE / "data" / "q13_events.jsonl"


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "events.csv"
        report = jsonl_to_csv(SAMPLE, out_path, SCHEMA)
        print(out_path.read_text(encoding="utf-8"), end="")
        print(f"read: {report['read']}")
        print(f"written: {report['written']}")
        for item in report["bad"]:
            print(f"line {item['line']}: {item['reason']}")
        for name, count in report["unknown_fields"].items():
            print(f"unknown: {name}={count}")
