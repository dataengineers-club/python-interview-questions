"""Flatten one nested JSON record into dotted columns."""

import json


def _store(out, column, value):
    """Add one leaf column, or raise on a duplicate path."""
    if column in out:
        raise ValueError(f"duplicate column: {column}")
    out[column] = value


def flatten(record, sep=".") -> dict:
    """Flatten nested dicts into dotted columns, depth first."""
    out = {}
    stack = list(reversed(record.items()))
    while stack:
        column, value = stack.pop()
        if isinstance(value, dict):
            if value:
                children = [
                    (f"{column}{sep}{key}", child)
                    for key, child in value.items()
                ]
                stack.extend(reversed(children))
            else:
                _store(out, column, None)
        elif isinstance(value, list):
            packed = json.dumps(
                value, sort_keys=True, separators=(",", ":")
            )
            _store(out, column, packed)
        else:
            _store(out, column, value)
    return out


RECORD = {
    "id": 7,
    "user": {
        "name": "Ana",
        "address": {"city": "Porto", "zip": None},
    },
    "tags": ["new", "vip"],
    "items": [{"sku": "A1", "qty": 2}],
    "meta": {},
}

if __name__ == "__main__":
    for column, value in flatten(RECORD).items():
        print(f"{column} = {value!r}")
