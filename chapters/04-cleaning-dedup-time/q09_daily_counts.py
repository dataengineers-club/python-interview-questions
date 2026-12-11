"""Count events per local calendar day in a time zone."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo


def daily_counts(timestamps, tz="UTC", start=None,
                 end=None) -> list[tuple[date, int]]:
    """Rows of (date, count) from start to end, zeros filled."""
    zone = ZoneInfo(tz)
    counts = {}
    for raw in timestamps:
        try:
            when = datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            raise ValueError(f"bad timestamp: {raw!r}") from None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        local = when.astimezone(zone).date()
        counts[local] = counts.get(local, 0) + 1
    if start is None and counts:
        start = min(counts)
    if end is None and counts:
        end = max(counts)
    if start is None or end is None:
        return []
    if start > end:
        raise ValueError("start must not be after end")
    out = []
    day = start
    while True:
        out.append((day, counts.get(day, 0)))
        if day == end:  # stop before date.max + 1 day overflows
            return out
        day += timedelta(days=1)


TS = [
    "2026-03-08T04:59:59Z", "2026-03-08T05:00:00Z",
    "2026-03-09T03:59:00Z", "2026-03-09T04:00:00Z",
    "2026-03-11T12:00:00-05:00",
]


if __name__ == "__main__":
    for day, count in daily_counts(TS, tz="America/New_York"):
        print(f"{day:%Y-%m-%d} {count}")
