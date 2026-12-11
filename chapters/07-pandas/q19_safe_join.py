"""Left-join orders to customers without multiplying rows."""

import pandas as pd


def find_duplicate_keys(df: pd.DataFrame, key: str) -> list:
    """Sorted key values that appear more than once in df.

    Repeated null keys are counted too and reported last as None.
    """
    counts = df[key].value_counts(dropna=False)
    dups = counts[counts > 1].index.tolist()
    out = sorted(v for v in dups if pd.notna(v))
    if any(pd.isna(v) for v in dups):
        out.append(None)
    return out


def safe_join(orders, customers,
              key="customer_id") -> pd.DataFrame:
    """Left join that fails loudly on duplicate customer keys."""
    # pandas matches null keys to each other; SQL never does.
    known = customers[customers[key].notna()]
    try:
        out = orders.merge(
            known,
            how="left",
            on=key,
            validate="many_to_one",
            indicator=True,
        )
    except pd.errors.MergeError:
        dups = find_duplicate_keys(known, key)
        raise ValueError(
            f"duplicate {key} values in customers: {dups}"
        )
    out["matched"] = out.pop("_merge") == "both"
    return out


ORDERS = pd.DataFrame({
    "order_id": [1, 2, 3],
    "customer_id": ["c1", "c2", "c9"],
})

CUSTOMERS = pd.DataFrame({
    "customer_id": ["c1", "c2"],
    "name": ["Ana", "Ben"],
})

if __name__ == "__main__":
    print(safe_join(ORDERS, CUSTOMERS).to_string(index=False))
    dup = pd.concat([CUSTOMERS, CUSTOMERS.iloc[[1]]])
    try:
        safe_join(ORDERS, dup)
    except ValueError as err:
        print(err)
