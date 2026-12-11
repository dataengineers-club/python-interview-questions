import collections
from datetime import datetime, timezone
from decimal import Decimal


def revenue_by_category_month(
    orders,
) -> list[tuple[str, str, Decimal]]:
    """Group paid orders into (month, category, revenue) rows."""
    totals = collections.defaultdict(Decimal)
    for order in orders:
        if order["status"] != "paid":
            continue
        when = datetime.fromisoformat(order["ts"])
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        month = when.astimezone(timezone.utc).strftime("%Y-%m")
        key = (month, order["category"])
        totals[key] += Decimal(order["amount"])
    ordered = sorted(
        totals.items(), key=by_month_revenue_category
    )
    return [
        (month, category, revenue)
        for (month, category), revenue in ordered
    ]


def by_month_revenue_category(row):
    """Order key: month up, revenue down, category up."""
    (month, category), revenue = row
    return (month, -revenue, category)


if __name__ == "__main__":
    ORDERS = [
        {"category": "books", "ts": "2026-01-31T23:30:00-01:00",
         "amount": "10.00", "status": "paid"},
        {"category": "games", "ts": "2026-01-15T10:00:00Z",
         "amount": "20.00", "status": "paid"},
        {"category": "books", "ts": "2026-01-10T10:00:00Z",
         "amount": "20.00", "status": "paid"},
        {"category": "toys", "ts": "2026-01-20T10:00:00Z",
         "amount": "99.00", "status": "refunded"},
        {"category": "toys", "ts": "2026-02-01T09:00:00Z",
         "amount": "5.50", "status": "paid"},
        {"category": "games", "ts": "2026-02-02T09:00:00",
         "amount": "5.50", "status": "paid"},
    ]
    ROWS = revenue_by_category_month(ORDERS)
    for month, category, revenue in ROWS:
        print(month, category, revenue)
