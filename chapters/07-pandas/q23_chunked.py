"""Aggregate a too-large orders CSV, chunk by chunk."""

import csv
import tempfile
from pathlib import Path

import pandas as pd

USECOLS = ["country", "status", "amount"]
DTYPES = {"country": "str", "status": "str", "amount": "float64"}


def revenue_by_country_chunked(
    path, chunksize=10_000
) -> pd.DataFrame:
    """Per country: paid orders, revenue, average order."""

    out = None  # running total: one row per country
    with pd.read_csv(
        path, chunksize=chunksize, usecols=USECOLS, dtype=DTYPES
    ) as reader:
        for chunk in reader:
            paid = chunk[chunk["status"] == "paid"]
            partial = paid.groupby("country", as_index=False)
            partial = partial.agg(
                orders=("amount", "size"),
                revenue=("amount", "sum"),
            )
            if out is not None:
                both = pd.concat([out, partial])
                partial = both.groupby(
                    "country", as_index=False
                ).sum()
            out = partial
    out["avg_order"] = out["revenue"] / out["orders"]
    out["revenue"] = out["revenue"].round(2)
    out["avg_order"] = out["avg_order"].round(2)
    return out.sort_values(
        ["revenue", "country"],
        ascending=[False, True],
        ignore_index=True,
    )


def fee_slow(df: pd.DataFrame) -> pd.Series:
    """Fee per row with apply: 2% of amount, at least 0.30."""

    def fee(row):
        if row["status"] == "paid":
            # 2% in cents is amount * 2 (exact); // 1 is floor
            cents = (row["amount"] * 2 + 0.5) // 1
            return max(cents / 100, 0.30)
        return 0.0

    return df.apply(fee, axis=1)


def fee_fast(df: pd.DataFrame) -> pd.Series:
    """Same fee as fee_slow, without apply or a Python loop."""
    paid = df["status"] == "paid"
    cents = (df["amount"] * 2 + 0.5) // 1  # half up, as above
    fee = (cents / 100).clip(lower=0.30)
    return fee.where(paid, 0.0)


def _write_demo_orders(path, rows):
    """Write the demo CSV: row i follows the fixed rule."""
    countries = ["BR", "DE", "MX", "US"]
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["order_id", "country", "status", "amount"]
        )
        for i in range(rows):
            if i % 10 == 0:
                status = "refunded"
            else:
                status = "paid"
            writer.writerow(
                [i, countries[i % 4], status, (i % 97) + 0.5]
            )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "orders.csv"
        _write_demo_orders(path, 50_000)
        out = revenue_by_country_chunked(path)
        print(out.to_string(index=False))
        whole = revenue_by_country_chunked(path, 100_000)
        print("same as full load:", out.equals(whole))
        df = pd.read_csv(path)
        same = fee_fast(df).equals(fee_slow(df))
        print("vectorized equals apply:", same)
