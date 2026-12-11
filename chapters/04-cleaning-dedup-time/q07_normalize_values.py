"""Normalize messy values and count every change made."""

import re
from collections import Counter
from decimal import Decimal, InvalidOperation

NULL_TOKENS = {"", "n/a", "na", "null", "none", "-"}


def _number(raw):
    """Return (Decimal or None, change kind or None).

    The last separator is decimal if one or two digits follow it;
    every other comma or dot is a thousands separator.
    """
    s = raw.strip()
    m = re.search(r"[.,](\d{1,2})$", s)
    if m:
        whole, frac = s[:m.start()], m.group(1)
    else:
        whole, frac = s, ""
    digits = whole.replace(",", "").replace(".", "")
    clean = f"{digits}.{frac}" if frac else digits
    try:
        value = Decimal(clean)
    except InvalidOperation:
        return None, "invalid_number"
    if not value.is_finite():
        return None, "invalid_number"
    return value, ("number_format" if clean != s else None)


def clean_rows(rows, numeric=(), text=(), lower=()):
    """Return (cleaned rows, a Counter of change kinds)."""
    changes = Counter()
    cleaned = []
    for row in rows:
        new = {}
        for field, raw in row.items():
            kind = None
            if raw is None:
                value = None
            elif raw.strip().lower() in NULL_TOKENS:
                value, kind = None, "null_token"
            elif field in numeric:
                value, kind = _number(raw)
            elif field in lower or field in text:
                value = " ".join(raw.split())
                if field in lower:
                    value = value.lower()
                if value != raw and field in lower:
                    kind = "lowercased"
                elif value != raw:
                    kind = "whitespace"
            else:
                value = raw
            new[field] = value
            if kind:
                changes[kind] += 1
        cleaned.append(new)
    return cleaned, changes


ROWS = [
    ("  Ana   Silva ", "Ana@Example.COM", "1,234.50"),
    ("Ben", " ben@example.com", "1.234,50"),
    ("N/A", "null", "12,5"),
    ("Cara", "cara@example.com", "abc"),
    ("Dev", None, " 99 "),
]

if __name__ == "__main__":
    rows, changes = clean_rows(
        [dict(zip(("name", "email", "amount"), r)) for r in ROWS],
        numeric=("amount",), text=("name",), lower=("email",))
    for r in rows:
        print(f"{r['name']} | {r['email']} | {r['amount']}")
    for k in sorted(changes):
        print(f"{k}: {changes[k]}")
