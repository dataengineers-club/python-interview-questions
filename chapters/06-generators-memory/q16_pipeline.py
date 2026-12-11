"""A small read, clean and write pipeline in one pass."""

import csv
import json
import tempfile
from decimal import Decimal, InvalidOperation
from itertools import batched
from pathlib import Path


def read_rows(path):
    """Yield CSV rows one at a time; the file stays in here."""
    with open(path, encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh)


def clean(rows, stats):
    """Yield valid records; count reads and bads in stats."""
    for row in rows:
        stats["read"] += 1
        record = _clean_row(row)
        if record is None:
            stats["bad"] += 1
        else:
            yield record


def _clean_row(row):
    """Return the record, or None when the row is invalid."""
    text_id = (row.get("id") or "").strip()
    text_amount = (row.get("amount") or "").strip()
    try:
        row_id = int(text_id)
        amount = Decimal(text_amount)
    except (ValueError, InvalidOperation):
        return None
    if row_id < 1 or not amount.is_finite() or amount < 0:
        return None
    return {"id": row_id, "amount": text_amount}


def write_jsonl(records, out_path, size, stats=None):
    """Write JSON Lines in batches; return the batch count."""
    if size < 1:
        raise ValueError("size must be at least 1")
    batches = 0
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        for chunk in batched(records, size):
            fh.writelines(json.dumps(rec) + "\n" for rec in chunk)
            batches += 1
            if stats is not None:
                stats["written"] += len(chunk)
    return batches


def run(in_path, out_path, size=100) -> dict:
    """Stream the CSV through the three stages in one pass."""
    stats = {"read": 0, "bad": 0, "written": 0}
    records = clean(read_rows(in_path), stats)
    batches = write_jsonl(records, out_path, size, stats)
    if stats["read"] != stats["written"] + stats["bad"]:
        raise RuntimeError(f"counts do not reconcile: {stats}")
    return {
        "read": stats["read"],
        "bad": stats["bad"],
        "written": stats["written"],
        "batches": batches,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    src = root / "data" / "q16_payments.csv"
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "payments.jsonl"
        print(run(src, dst, size=2))
        print(dst.read_text(encoding="utf-8"), end="")
