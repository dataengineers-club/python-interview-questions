import collections
from datetime import date, datetime, timezone


def count_by_user_day(events) -> dict[tuple[str, date], int]:
    """Map (user_id, UTC day) to the number of events."""
    counts = collections.Counter()
    for event in events:
        when = datetime.fromisoformat(event["ts"])
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        day = when.astimezone(timezone.utc).date()
        counts[(event["user_id"], day)] += 1
    return dict(counts)


def count_pairs(edges) -> collections.Counter:
    """Count unordered pairs; keys are frozensets."""
    counts = collections.Counter()
    for left, right in edges:
        if left == right:
            continue
        counts[frozenset((left, right))] += 1
    return counts


def by_count_then_pair(item):
    """Demo sort key: count first, then the pair names."""
    pair, count = item
    return (-count, sorted(pair))


if __name__ == "__main__":
    EVENTS = [
        {"user_id": "u1", "ts": "2026-03-01T23:30:00-02:00"},
        {"user_id": "u1", "ts": "2026-03-02T00:10:00Z"},
        {"user_id": "u2", "ts": "2026-03-01T08:00:00"},
        {"user_id": "u1", "ts": "2026-03-01T12:00:00Z"},
    ]
    EDGES = [
        ("ann", "bob"), ("bob", "ann"),
        ("bob", "cy"), ("cy", "cy"),
    ]
    days = count_by_user_day(EVENTS)
    for (user, day), count in sorted(days.items()):
        print(user, day, count)
    pairs = count_pairs(EDGES)
    order = sorted(pairs.items(), key=by_count_then_pair)
    for pair, count in order:
        print("-".join(sorted(pair)), count)
