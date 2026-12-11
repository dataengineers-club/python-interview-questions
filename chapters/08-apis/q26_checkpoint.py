"""Resume a paged sync from a checkpoint; dead-letter bad rows."""

import json
import os
import sys
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path


def load_checkpoint(path) -> dict:
    """Return the saved state, or a fresh one if there is none."""
    if not os.path.exists(path):
        return {"cursor": None, "done": False}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_checkpoint(path, state) -> None:
    """Write a temp file, then swap it in with one atomic step."""
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())  # on disk before the rename
    os.replace(tmp, path)


def _valid_amount(record) -> bool:
    amount = record.get("amount")
    if not isinstance(amount, str):
        return False
    try:
        return Decimal(amount).is_finite()
    except InvalidOperation:
        return False


def sync(api, store, dead, checkpoint_path, limit=2) -> dict:
    """Upsert every record, resuming from the saved cursor."""
    state = load_checkpoint(checkpoint_path)
    stats = {"pages": 0, "records": 0, "dead": 0}
    while not state["done"]:
        params = {"limit": limit}
        if state["cursor"] is not None:
            params["cursor"] = state["cursor"]
        response = api.get("/orders", params)
        if response.status != 200:
            raise RuntimeError(f"status {response.status}")
        page = response.json()
        for record in page["items"]:
            stats["records"] += 1
            if _valid_amount(record):
                store[record["id"]] = record
            else:
                dead[record["id"]] = "bad amount"
                stats["dead"] += 1
        stats["pages"] += 1
        cursor = page["next_cursor"]
        state = {"cursor": cursor, "done": cursor is None}
        save_checkpoint(checkpoint_path, state)
    return stats


COMPANION = Path(__file__).resolve().parents[2]


if __name__ == "__main__":
    sys.path.insert(0, str(COMPANION))
    from mock_api import FakeOrdersAPI

    RECORDS = []
    for i in range(1, 7):
        amount = "10.00"
        if i == 4:
            amount = "n/a"
        RECORDS.append({"id": i, "amount": amount,
                        "updated_at": f"2026-03-01T10:0{i}:00Z"})
    store, dead = {}, {}
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "checkpoint.json")
        crash = {3: "500"}
        api = FakeOrdersAPI(RECORDS, page_size=2, script=crash)
        try:
            sync(api, store, dead, path)
        except RuntimeError as exc:
            print(f"crash: {exc}")
        print(f"checkpoint: {load_checkpoint(path)}")
        api = FakeOrdersAPI(RECORDS, page_size=2)
        print(f"result: {sync(api, store, dead, path)}")
        print(f"first params: {api.calls[0][1]}")
    print(f"store: {sorted(store)}")
    print(f"dead: {dead}")
