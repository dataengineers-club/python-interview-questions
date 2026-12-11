import pytest

from mock_api import FakeClock, FakeOrdersAPI

RECS = [{"id": i, "updated_at": f"2026-01-0{i}T00:00:00Z"} for i in range(1, 6)]


def test_pages_and_cursor():
    api = FakeOrdersAPI(RECS, page_size=2)
    r1 = api.get("/orders", {"limit": 2})
    assert [x["id"] for x in r1.json()["items"]] == [1, 2]
    r2 = api.get("/orders", {"limit": 2, "cursor": r1.json()["next_cursor"]})
    r3 = api.get("/orders", {"limit": 2, "cursor": r2.json()["next_cursor"]})
    assert [x["id"] for x in r3.json()["items"]] == [5] and r3.json()["next_cursor"] is None


def test_scripted_failures():
    api = FakeOrdersAPI(RECS, script={1: "429:3", 2: "500", 3: "timeout"})
    r = api.get("/orders")
    assert r.status == 429 and r.headers == {"Retry-After": "3"}
    assert api.get("/orders").status == 500
    with pytest.raises(TimeoutError):
        api.get("/orders")
    assert api.get("/orders").status == 200


def test_repeat_page_and_since():
    api = FakeOrdersAPI(RECS, page_size=2, repeat_page=1)
    r1 = api.get("/orders", {"limit": 2})
    assert r1.json()["next_cursor"] == "c0"
    api2 = FakeOrdersAPI(RECS)
    ids = [x["id"] for x in api2.get("/orders", {"limit": 10, "updated_since": "2026-01-03T00:00:00Z"}).json()["items"]]
    assert ids == [4, 5]


def test_clock():
    c = FakeClock()
    c.sleep(1.5)
    assert c.time() == 1.5 and c.sleeps == [1.5]
