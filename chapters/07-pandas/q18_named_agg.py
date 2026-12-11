"""Summarize paid orders per customer with named aggregations."""

import pandas as pd


def summarize_orders(df: pd.DataFrame) -> pd.DataFrame:
    """One row per customer: orders, revenue, largest order."""
    paid = df[df["status"] == "paid"]
    out = paid.groupby("customer_id", as_index=False).agg(
        orders=("order_id", "count"),
        revenue=("amount", "sum"),
        max_order=("amount", "max"),
    )
    out["revenue"] = out["revenue"].round(2)
    return out.sort_values(
        ["revenue", "customer_id"],
        ascending=[False, True],
        ignore_index=True,
    )


ORDERS = pd.DataFrame({
    "order_id": [1, 2, 3, 4, 5],
    "customer_id": ["c2", "c1", "c2", "c3", "c1"],
    "status": ["paid", "paid", "paid", "refunded", "paid"],
    "amount": [10.0, 5.5, 2.25, 99.0, 6.75],
})

if __name__ == "__main__":
    print(summarize_orders(ORDERS).to_string(index=False))
