"""Batch an iterable into chunks of n items."""

import itertools


def batched(iterable, n):
    """Yield n-item tuples in order; the last may be short."""
    if n < 1:
        raise ValueError("n must be at least 1")
    return _walk(iter(iterable), n)


def _walk(it, n):
    """Pull only the next n items, then yield them as a tuple."""
    while True:
        chunk = tuple(itertools.islice(it, n))
        if not chunk:
            return
        yield chunk


if __name__ == "__main__":
    chunks = list(batched(range(7), 3))
    print(chunks)
    same = chunks == list(itertools.batched(range(7), 3))
    print("same as itertools:", same)
    pairs = batched(itertools.count(), 2)
    print([next(pairs), next(pairs)])
