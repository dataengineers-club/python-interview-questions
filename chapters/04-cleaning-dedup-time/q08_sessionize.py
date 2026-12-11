"""Split a click stream into per-user sessions at long gaps."""

from datetime import UTC, datetime, timedelta


def _session(user, n, moments):
    """One output row per session."""
    start, end = moments[0], moments[-1]
    return {"session_id": f"{user}-{n}", "user_id": user,
            "start": start, "end": end, "events": len(moments),
            "duration_s": int((end - start).total_seconds())}


def sessionize(events, gap_minutes=30) -> list[dict]:
    """Split each user's events into sessions at long gaps."""
    if gap_minutes <= 0:
        raise ValueError("gap_minutes must be positive")
    per_user = {}
    for event in events:
        raw = event.get("ts")
        if not raw:
            continue
        when = datetime.fromisoformat(raw)
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        when = when.astimezone(UTC)
        per_user.setdefault(event["user_id"], []).append(when)
    out = []
    gap = timedelta(minutes=gap_minutes)
    for user in sorted(per_user):
        moments = sorted(per_user[user])
        session, n = [moments[0]], 1
        for when in moments[1:]:
            if when - session[-1] > gap:
                out.append(_session(user, n, session))
                n += 1
                session = []
            session.append(when)
        out.append(_session(user, n, session))
    return out


ROWS = [
    ("u2", "2026-03-01T09:00:00Z", "view"),
    ("u1", "2026-03-01T11:31:00+01:00", "click"),
    ("u1", "2026-03-01T09:00:00Z", "view"),
    ("u1", "2026-03-01T09:30:00Z", "view"),
    ("u1", "2026-03-01T10:00:00Z", "view"),
    ("u2", "2026-03-01T09:00:00Z", "click"),
    ("u2", None, "view"),
]
EVENTS = [dict(user_id=u, ts=t, event=e) for u, t, e in ROWS]


if __name__ == "__main__":
    for s in sessionize(EVENTS):
        print(f"{s['session_id']} {s['start']:%H:%M} "
              f"{s['end']:%H:%M} {s['events']} {s['duration_s']}")
