"""Quarantine bad CSV rows while streaming the good ones."""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED = ("order_id", "customer_id", "amount")


def _check(row, width, pos):
    """Return (typed, None), or (None, reason) for a bad row."""
    if len(row) != width:
        return None, "wrong_column_count"
    try:
        order_id = int(row[pos["order_id"]])
    except ValueError:
        return None, "bad_order_id"
    customer = row[pos["customer_id"]].strip()
    if not customer:
        return None, "missing_customer_id"
    try:
        amount = Decimal(row[pos["amount"]])
    except InvalidOperation:
        return None, "bad_amount"
    if not amount.is_finite() or amount < 0:
        return None, "bad_amount"
    typed = {
        "order_id": order_id,
        "customer_id": customer,
        "amount": amount,
    }
    return typed, None


def read_orders(path) -> tuple[list[dict], list[dict]]:
    """Return (good_rows, bad_rows)."""
    good, bad = [], []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = csv.reader(fh)
        header = next(rows, [])
        missing = sorted(set(REQUIRED) - set(header))
        if missing:
            raise ValueError(
                "missing columns: " + ", ".join(missing)
            )
        pos = {name: header.index(name) for name in REQUIRED}
        last = rows.line_num
        for row in rows:
            line = last + 1
            last = rows.line_num
            if not row:
                continue
            typed, reason = _check(row, len(header), pos)
            if reason is None:
                good.append(typed)
            else:
                bad.append(
                    {"line": line, "reason": reason, "raw": row}
                )
    return good, bad


HERE = Path(__file__).resolve().parents[2]
SAMPLE = HERE / "data" / "q12_orders.csv"


if __name__ == "__main__":
    good, bad = read_orders(SAMPLE)
    print(f"good: {len(good)}")
    for row in bad:
        print(f"line {row['line']}: {row['reason']}")
