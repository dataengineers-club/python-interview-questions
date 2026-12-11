"""Explode nested arrays into one row per item."""
from pprint import pprint


def explode(orders, list_field="items",
            keep=("order_id", "customer_id")) -> list[dict]:
    """One flat row per item; orders with no items keep one."""
    rows = []
    for order_pos, order in enumerate(orders):
        parent = {name: order.get(name) for name in keep}
        items = order.get(list_field) or []
        if not isinstance(items, list):
            raise ValueError(
                f"order {order_pos}: {list_field} is not a list"
            )
        if not items:
            parent["item_index"] = None
            rows.append(parent)
            continue
        for item_index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValueError(
                    f"order {order_pos}, item {item_index}"
                    " is not a dict"
                )
            row = dict(parent)
            row["item_index"] = item_index
            for name, value in item.items():
                if name in parent or name == "item_index":
                    name = "item_" + name
                    if name in item or name in parent:
                        raise ValueError(
                            f"order {order_pos}, item "
                            f"{item_index}: {name} collides"
                        )
                row[name] = value
            rows.append(row)
    return rows


ORDERS = [
    {"order_id": 1, "customer_id": "c1",
     "items": [{"sku": "A1", "qty": 2},
               {"sku": "B2", "qty": 1}]},
    {"order_id": 2, "customer_id": "c2", "items": []},
    {"order_id": 3, "items": [{"sku": "C3", "qty": 5,
                               "order_id": 99}]},
]

if __name__ == "__main__":
    rows = explode(ORDERS)
    for row in rows:
        # one key per line once a row is too wide for the page
        pprint(row, width=64, sort_dicts=False)
    print(f"rows: {len(rows)}")
