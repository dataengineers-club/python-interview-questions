import collections
import heapq


def top_k_users(events, k) -> list[tuple[str, int]]:
    """Return up to k (user_id, count) pairs, top count first."""
    if k <= 0:
        return []
    counts = collections.Counter()
    for event in events:
        user = event.get("user_id")
        if not user:
            continue
        counts[user] += 1
    return heapq.nsmallest(
        k, counts.items(), key=by_count_then_user
    )


def by_count_then_user(pair):
    """Order key: count descending, then user_id ascending."""
    user, count = pair
    return (-count, user)


if __name__ == "__main__":
    EVENTS = [{"user_id": user} for user in "cbacbdbadx"]
    EVENTS += [{"user_id": None}, {}]
    for user, count in top_k_users(EVENTS, 3):
        print(user, count)
    print(top_k_users(EVENTS, 0))
