"""Top users from a log too large for memory."""

import collections
from pathlib import Path

PREFIX = "user="


def _user_in(line: str) -> str | None:
    """Return the line's user value, or None if it has none."""
    for token in line.split():
        if token.startswith(PREFIX):
            return token[len(PREFIX):] or None
    return None


def top_users_from_log(path, k=10) -> dict:
    """Count lines per user; return the top k and line stats."""
    counts = collections.Counter()
    lines = 0
    skipped = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            lines += 1
            user = _user_in(line)
            if user is None:
                skipped += 1
            else:
                counts[user] += 1
    ranked = sorted(
        counts.items(), key=lambda pair: (-pair[1], pair[0])
    )
    return {
        "top": ranked[:max(k, 0)],
        "lines": lines,
        "skipped": skipped,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    log = root / "data" / "q14_access.log"
    out = top_users_from_log(log, k=3)
    for user, count in out["top"]:
        print(user, count)
    print("lines:", out["lines"], "skipped:", out["skipped"])
