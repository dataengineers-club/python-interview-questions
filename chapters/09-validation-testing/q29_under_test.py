"""Three small pieces of pipeline code that need tests."""

import csv
from pathlib import Path


def normalize_email(s):
    """Return a cleaned email, or None for a missing value."""
    if s is None or not s.strip():
        return None
    s = s.strip().lower()
    local, at, domain = s.partition("@")
    if not local or not domain or "@" in domain:
        raise ValueError(f"bad email: {s!r}")
    return s


def count_orders(api, status):
    """Count orders of one status across every page."""
    n, cursor = 0, None
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        r = api.get("/orders", params)
        if r.status != 200:
            raise RuntimeError(f"status {r.status}")
        body = r.json()
        n += sum(1 for x in body["items"] if x.get("status") == status)
        cursor = body["next_cursor"]
        if cursor is None:
            return n


def write_report(path, counts):
    """Write counts as CSV, header first, rows sorted."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["status", "count"])
        for status in sorted(counts):
            w.writerow([status, counts[status]])
    return Path(path)
