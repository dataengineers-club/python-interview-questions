"""Pull every record from a cursor-paginated /orders endpoint."""


def fetch_all(api, limit=2, max_pages=1000):
    """Yield every record from /orders once, lazily."""
    params = {"limit": limit}
    seen = set()
    for _ in range(max_pages):
        resp = api.get("/orders", params)
        if resp.status != 200:
            raise RuntimeError(f"/orders returned {resp.status}")
        page = resp.json()
        for rec in page["items"]:
            if rec["id"] in seen:
                continue
            seen.add(rec["id"])
            yield rec
        if page["next_cursor"] is None:
            return
        params = {"limit": limit, "cursor": page["next_cursor"]}
    raise RuntimeError(f"no end after {max_pages} pages")


RECORDS = [
    {"id": i, "updated_at": f"2026-03-01T10:0{i}:00Z"}
    for i in range(1, 6)
]

if __name__ == "__main__":
    import pathlib
    import sys

    root = pathlib.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from mock_api.fake_api import FakeOrdersAPI

    api = FakeOrdersAPI(RECORDS, page_size=2, repeat_page=2)
    ids = [rec["id"] for rec in fetch_all(api)]
    print(ids)
    print(f"requests: {len(api.calls)}")
