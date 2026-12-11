import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load
from mock_api import FakeClock, FakeOrdersAPI, Response

mod = load("chapters/08-apis/q25_retry_backoff.py")

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "chapters" / "08-apis" / "q25_retry_backoff.py"
EXPECTED = ROOT / "tests" / "expected" / "q25.txt"
RECORDS = [{"id": 1, "updated_at": "2026-01-05T10:00:00Z"}]


def scripted(*outcomes, **options):
    """Return (wrapped call, clock, call log) over fixed outcomes.

    Each outcome is a Response to return or an exception to raise.
    """
    clock = FakeClock()
    log = []

    @mod.retry(sleep=clock.sleep, **options)
    def call():
        outcome = outcomes[len(log)]
        log.append(outcome)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return call, clock, log


def through_api(script, **options):
    api = FakeOrdersAPI(RECORDS, script=script)
    clock = FakeClock()

    @mod.retry(sleep=clock.sleep, **options)
    def fetch():
        return api.get("/orders", {"limit": 2})

    return fetch, api, clock


# Rule 1: what is retried and what is returned or raised at once.

def test_rule1_429_5xx_timeout_and_reset_are_retried():
    script = {1: "429", 2: "500", 3: "503", 4: "timeout", 5: "conn"}
    fetch, api, clock = through_api(script, max_attempts=6)
    assert fetch().status == 200
    assert len(api.calls) == 6
    assert len(clock.sleeps) == 5


def test_rule1_599_is_retried_and_600_is_not():
    call, _, log = scripted(Response(599), Response(600))
    assert call().status == 600
    assert len(log) == 2


def test_rule1_other_4xx_and_2xx_return_immediately():
    for status in (200, 204, 400, 404):
        call, clock, log = scripted(Response(status))
        assert call().status == status
        assert len(log) == 1
        assert clock.sleeps == []


def test_rule1_other_exceptions_propagate_immediately():
    call, clock, log = scripted(ValueError("bad"), Response(200))
    with pytest.raises(ValueError):
        call()
    assert len(log) == 1
    assert clock.sleeps == []


def test_rule1_other_oserror_is_not_retried():
    call, _, log = scripted(PermissionError("no"), Response(200))
    with pytest.raises(PermissionError):
        call()
    assert len(log) == 1


# Rule 2: the delay before the next attempt.

def test_rule2_backoff_doubles_and_is_capped():
    fails = [Response(500)] * 6
    call, clock, _ = scripted(
        *fails, Response(200),
        max_attempts=7, base_delay=1.0, max_delay=8.0,
    )
    assert call().status == 200
    assert clock.sleeps == [1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_rule2_retry_after_is_used_exactly_and_not_capped():
    fetch, _, clock = through_api({1: "429:30"}, max_delay=8.0)
    assert fetch().status == 200
    assert clock.sleeps == [30.0]


def test_rule2_retry_after_zero_means_no_wait():
    fetch, _, clock = through_api({1: "429:0"})
    fetch()
    assert clock.sleeps == [0.0]


def test_rule2_header_name_is_case_insensitive():
    first = Response(429, headers={"retry-after": "3"})
    call, clock, _ = scripted(first, Response(200))
    call()
    assert clock.sleeps == [3.0]


def test_rule2_retry_after_counts_as_a_failure_for_n():
    script = {1: "429:5", 2: "500", 3: "500"}
    fetch, _, clock = through_api(script, base_delay=0.5)
    fetch()
    assert clock.sleeps == [5.0, 1.0, 2.0]


def test_rule2_429_without_header_uses_backoff():
    fetch, _, clock = through_api({1: "429", 2: "429"})
    fetch()
    assert clock.sleeps == [0.5, 1.0]


# Rule 3: give up cleanly.

def test_rule3_no_sleep_after_last_attempt_and_last_response():
    fetch, api, clock = through_api(
        {1: "500", 2: "503", 3: "502"}, max_attempts=3
    )
    with pytest.raises(mod.RetryError) as err:
        fetch()
    assert err.value.attempts == 3
    assert err.value.last.status == 502
    assert len(api.calls) == 3
    assert clock.sleeps == [0.5, 1.0]
    assert err.value.__cause__ is None


def test_rule3_last_exception_is_chained():
    fetch, _, _ = through_api({1: "500", 2: "conn"}, max_attempts=2)
    with pytest.raises(mod.RetryError) as err:
        fetch()
    assert isinstance(err.value.last, ConnectionError)
    assert err.value.__cause__ is err.value.last


# Rule 4: wrapper metadata and argument check.

def test_rule4_wraps_keeps_name_and_doc():
    @mod.retry()
    def fetch_orders():
        """Fetch one page."""

    assert fetch_orders.__name__ == "fetch_orders"
    assert fetch_orders.__doc__ == "Fetch one page."


def test_rule4_max_attempts_below_one_fails_at_creation():
    with pytest.raises(ValueError):
        mod.retry(max_attempts=0)


@pytest.mark.parametrize("option", ["base_delay", "max_delay", "max_retry_after"])
@pytest.mark.parametrize("value", [-1, float("inf"), float("nan")])
def test_g74_bad_delay_settings_fail_at_creation(option, value):
    """Regression (G74): retry(base_delay=-1) slept -1, which time.sleep rejects."""
    with pytest.raises(ValueError, match="delays"):
        mod.retry(**{option: value})


def test_g74_zero_delays_are_allowed():
    call, clock, _ = scripted(Response(503), Response(200),
                              base_delay=0, max_delay=0)
    assert call().status == 200
    assert clock.sleeps == [0]


def test_rule4_arguments_are_passed_through():
    api = FakeOrdersAPI(RECORDS, script={1: "503"})
    clock = FakeClock()

    @mod.retry(sleep=clock.sleep)
    def fetch(path, params=None):
        return api.get(path, params)

    fetch("/orders", params={"limit": 1})
    assert api.calls == [("/orders", {"limit": 1})] * 2


# Rule 5: no jitter, so delays repeat exactly.

def test_rule5_delays_are_deterministic():
    script = {1: "500", 2: "timeout", 3: "429:1.5", 4: "503"}
    runs = []
    for _ in range(2):
        fetch, _, clock = through_api(script)
        fetch()
        runs.append(clock.sleeps)
    assert runs[0] == runs[1] == [0.5, 1.0, 1.5, 4.0]


# Edge cases.

def test_edge_http_date_retry_after_falls_back():
    when = "Wed, 21 Oct 2026 07:28:00 GMT"
    first = Response(429, headers={"Retry-After": when})
    call, clock, _ = scripted(first, Response(200))
    call()
    assert clock.sleeps == [0.5]


def test_edge_negative_retry_after_falls_back():
    fetch, _, clock = through_api({1: "429:-4"})
    fetch()
    assert clock.sleeps == [0.5]


def test_edge_retry_after_on_503_is_ignored():
    first = Response(503, headers={"Retry-After": "9"})
    call, clock, _ = scripted(first, Response(200))
    call()
    assert clock.sleeps == [0.5]


def test_c11_huge_retry_after_is_capped_at_max_retry_after():
    """Regression (C11): a server value cannot park the job for days."""
    fetch, _, clock = through_api({1: "429:86400"})
    assert fetch().status == 200
    assert clock.sleeps == [60.0]
    fetch, _, clock = through_api({1: "429:86400"}, max_retry_after=5)
    fetch()
    assert clock.sleeps == [5]


@pytest.mark.parametrize("value", ["inf", "Infinity", "nan", "-inf"])
def test_c11_non_finite_retry_after_falls_back(value):
    """Regression (C11): float('inf') parsed, then time.sleep crashed."""
    first = Response(429, headers={"Retry-After": value})
    call, clock, _ = scripted(first, Response(200))
    call()
    assert clock.sleeps == [0.5]


def test_c11_real_sleep_never_sees_infinity():
    seen = []

    @mod.retry(sleep=seen.append)
    def call():
        if not seen:
            return Response(429, headers={"Retry-After": "inf"})
        return Response(200)

    assert call().status == 200
    assert seen == [0.5]


def test_edge_single_attempt_never_sleeps():
    call, clock, _ = scripted(TimeoutError("slow"), max_attempts=1)
    with pytest.raises(mod.RetryError) as err:
        call()
    assert err.value.attempts == 1
    assert clock.sleeps == []


def test_demo_output_matches_expected():
    out = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True, text=True, check=True,
    ).stdout
    assert out == EXPECTED.read_text(encoding="utf-8")
