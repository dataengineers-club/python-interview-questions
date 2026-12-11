"""A deterministic, in-process fake of a small orders API.

Nothing here touches the network. Every behaviour is scripted, so tests are repeatable:

- cursor pagination: GET /orders?cursor=...&limit=... returns
  {"items": [...], "next_cursor": "<opaque>" or None}
- scripted failures by call number (1-based): "429" (with Retry-After), "500", "503",
  "400", "404", "timeout" (raises TimeoutError), "conn" (raises ConnectionError)
- an optional repeated page (the server sends the same page twice), to test de-duplication
- `updated_since` filtering for incremental extracts

Example:
    api = FakeOrdersAPI(records, page_size=2, script={1: "429:3", 2: "500"})
    resp = api.get("/orders", {"limit": 2})
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field


@dataclass
class Response:
    status: int
    body: dict | None = None
    headers: dict = field(default_factory=dict)

    def json(self) -> dict:
        if self.body is None:
            raise ValueError("response has no JSON body")
        return copy.deepcopy(self.body)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


class FakeClock:
    """A clock you control. `sleep` records the delay and advances time instead of waiting."""

    def __init__(self, start: float = 0.0):
        self.now = start
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeOrdersAPI:
    def __init__(self, records, page_size=2, script=None, repeat_page=None):
        """records: list of dicts with at least "id" and "updated_at" (ISO 8601 string).
        script: {call_number: "429" | "429:<seconds>" | "500" | "503" | "400" | "404" | "timeout" | "conn"}.
        repeat_page: page number (1-based, counted over successful pages) that is served twice.
        """
        self.records = [dict(r) for r in records]
        self.page_size = page_size
        self.script = dict(script or {})
        self.repeat_page = repeat_page
        self.calls: list[tuple[str, dict]] = []
        self._pages_served = 0
        self._repeated = False

    def get(self, path: str, params: dict | None = None) -> Response:
        params = dict(params or {})
        self.calls.append((path, params))
        n = len(self.calls)
        action = self.script.get(n)
        if action:
            kind, _, arg = action.partition(":")
            if kind == "timeout":
                raise TimeoutError(f"call {n}: read timed out")
            if kind == "conn":
                raise ConnectionError(f"call {n}: connection reset")
            status = int(kind)
            headers = {"Retry-After": arg} if (status == 429 and arg) else {}
            return Response(status, {"error": f"scripted {status}"}, headers)
        if path != "/orders":
            return Response(404, {"error": "not found"})
        limit = int(params.get("limit", self.page_size))
        if limit < 1 or limit > 100:
            return Response(400, {"error": "limit must be 1..100"})
        rows = self.records
        since = params.get("updated_since")
        if since:
            rows = [r for r in rows if r["updated_at"] > since]
        rows = sorted(rows, key=lambda r: (r["updated_at"], r["id"]))
        cursor = params.get("cursor")
        try:
            start = int(cursor[1:]) if cursor else 0
        except (TypeError, ValueError):
            return Response(400, {"error": "bad cursor"})
        page = rows[start : start + limit]
        nxt = start + limit
        self._pages_served += 1
        if self.repeat_page and self._pages_served == self.repeat_page and not self._repeated:
            # serve this page, but hand back the *same* cursor so the client asks for it again
            self._repeated = True
            nxt = start
        body = {"items": copy.deepcopy(page), "next_cursor": f"c{nxt}" if nxt < len(rows) else None}
        return Response(200, body)
