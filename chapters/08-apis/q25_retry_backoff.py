"""Retry an HTTP-like call with exponential backoff."""

import functools
import math
import sys
import time
from pathlib import Path

RETRY_ERRORS = (TimeoutError, ConnectionError)


class RetryError(Exception):
    """Raised when every attempt failed."""

    def __init__(self, attempts, last):
        super().__init__(f"gave up after {attempts} attempts")
        self.attempts = attempts
        self.last = last


def _is_retryable(status):
    return status == 429 or 500 <= status <= 599


def _retry_after(failure):
    """Seconds from a 429 Retry-After header, or None."""
    if isinstance(failure, Exception) or failure.status != 429:
        return None
    for name, value in failure.headers.items():
        if name.lower() != "retry-after":
            continue
        try:
            seconds = float(value)
        except ValueError:
            return None
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
    return None


def _delay(failure, n, base_delay, max_delay, max_retry_after):
    """Seconds to wait after the n-th failed attempt."""
    seconds = _retry_after(failure)
    if seconds is not None:
        return min(seconds, max_retry_after)
    return min(max_delay, base_delay * 2 ** (n - 1))


def retry(max_attempts=5, base_delay=0.5, max_delay=8.0,
          sleep=time.sleep, max_retry_after=60.0):
    """Decorator factory: retry 429, 5xx, timeouts, resets."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    for delay in (base_delay, max_delay, max_retry_after):
        if not (math.isfinite(delay) and delay >= 0):
            raise ValueError("delays must be finite and >= 0")

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for n in range(1, max_attempts + 1):
                try:
                    response = func(*args, **kwargs)
                except RETRY_ERRORS as exc:
                    last = exc
                else:
                    if not _is_retryable(response.status):
                        return response
                    last = response
                if n < max_attempts:
                    sleep(_delay(last, n, base_delay, max_delay,
                                 max_retry_after))
            if isinstance(last, Exception):
                raise RetryError(max_attempts, last) from last
            raise RetryError(max_attempts, last)

        return wrapper

    return decorator


COMPANION = Path(__file__).resolve().parents[2]


if __name__ == "__main__":
    sys.path.insert(0, str(COMPANION))
    from mock_api import FakeClock, FakeOrdersAPI

    records = [{"id": 1, "updated_at": "2026-01-05T10:00:00Z"}]
    script = {1: "429:2", 2: "503", 3: "timeout"}
    api = FakeOrdersAPI(records, script=script)
    clock = FakeClock()

    @retry(sleep=clock.sleep)
    def fetch(params):
        return api.get("/orders", params)

    response = fetch({"limit": 2})
    print(f"status: {response.status}")
    print(f"calls: {len(api.calls)}")
    print(f"sleeps: {clock.sleeps}")
