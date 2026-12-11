"""Keep the latest record per key from one pass over the input."""

from datetime import datetime, timezone


def _rank(rec, ts, tie):
    """Bigger wins: has a ts, then instant, then tie value."""
    value = rec.get(ts)
    if not value:
        return False, None, rec[tie]
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return True, dt, rec[tie]


def latest_per_key(records, key="customer_id", ts="updated_at",
                   tie="ingest_id") -> list[dict]:
    """Latest record per key; ties go to the larger tie value."""
    best = {}
    for rec in records:
        if key not in rec:
            continue
        rank = _rank(rec, ts, tie)
        cur = best.get(rec[key])
        if cur is None or rank > cur[1]:
            best[rec[key]] = (rec, rank)
    return [best[k][0] for k in sorted(best)]


ROWS = [
    (1, 101, "Lisbon", "2026-03-01T09:00:00Z"),
    (2, 101, "Porto", "2026-03-05T14:30:00+01:00"),
    (3, 102, "Leeds", "2026-03-02T08:15:00Z"),
    (4, 102, "York", "2026-03-02T09:15:00+01:00"),
    (5, 103, "Bonn", None),
    (6, 103, "Cologne", "2026-02-20T10:00:00"),
    (7, 104, "Oslo", ""),
]
SAMPLE = [
    dict(ingest_id=i, customer_id=c, city=name, updated_at=ts)
    for i, c, name, ts in ROWS
]

if __name__ == "__main__":
    for r in latest_per_key(SAMPLE):
        print(r["customer_id"], r["city"], r["updated_at"])
