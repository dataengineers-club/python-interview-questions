"""window_sum, fixed: a half-open window compared as instants."""

from datetime import UTC, datetime


def _instant(text):
    """Parse an ISO 8601 string; no offset means UTC."""
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value


def window_sum(rows, start, end):
    """Sum amount for rows with start <= ts < end.

    ts, start and end are ISO 8601 strings that may carry
    different UTC offsets.
    """
    start = _instant(start)
    end = _instant(end)
    total = 0
    for row in rows:
        if start <= _instant(row["ts"]) < end:
            total += row["amount"]
    return round(total, 2)


S, E = "2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z"
ROWS = [
    {"ts": "2026-03-01T12:00:00Z", "amount": 5},
    {"ts": "2026-03-02T00:00:00Z", "amount": 5},
    {"ts": "2026-03-01T00:00:00Z", "amount": 5},
    {"ts": "2026-03-02T01:00:00+03:00", "amount": 7},
]


if __name__ == "__main__":
    print(f"total: {window_sum(ROWS, S, E)}")
