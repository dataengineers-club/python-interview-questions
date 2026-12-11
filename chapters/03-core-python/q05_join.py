def join(left, right, key, how="inner") -> list[dict]:
    """Return the SQL-style join of two lists of dict rows."""
    if how not in ("inner", "left"):
        raise ValueError(f"how must be inner or left: {how!r}")
    index, right_names = index_right(right, key)
    rows = []
    for left_row in left:
        matches = index.get(left_row[key], [])
        if matches:
            for right_row in matches:
                rows.append(merge(left_row, right_row, key))
        elif how == "left":
            blank = dict.fromkeys(right_names)
            rows.append(merge(left_row, blank, key))
    return rows


def index_right(right, key):
    """Map each key value to its right rows, in right order."""
    index = {}
    names = {}
    for row in right:
        index.setdefault(row[key], []).append(row)
        for name in row:
            if name != key:
                names[name] = None
    return index, list(names)


def merge(left_row, right_row, key):
    """One output row: left fields, then right fields."""
    row = dict(left_row)
    for name, value in right_row.items():
        if name == key:
            continue
        out = name + "_right" if name in left_row else name
        if out in row:
            raise ValueError(f"output name collides: {out!r}")
        row[out] = value
    return row


if __name__ == "__main__":
    ORDERS = [
        {"order_id": 1, "customer_id": "c1", "status": "paid"},
        {"order_id": 2, "customer_id": "c2", "status": "paid"},
        {"order_id": 3, "customer_id": "c9", "status": "new"},
    ]
    CUSTOMERS = [
        {"customer_id": "c1", "name": "Ana", "status": "active"},
        {"customer_id": "c2", "name": "Ben", "status": "active"},
        {"customer_id": "c2", "name": "Ben B.",
         "status": "closed"},
    ]
    rows = join(ORDERS, CUSTOMERS, "customer_id", "left")
    print(list(rows[0]))
    for row in rows:
        print(list(row.values()))
