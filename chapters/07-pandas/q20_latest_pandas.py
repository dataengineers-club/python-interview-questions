"""Keep the latest row per key in a pandas frame."""

import pandas as pd


def latest_per_key(df, key="customer_id", ts="updated_at",
                   tie="ingest_id") -> pd.DataFrame:
    """One row per key: latest instant, ties to the larger tie."""
    out = df.copy()
    out[ts] = pd.to_datetime(out[ts], utc=True, format="ISO8601")
    out = out[out[ts].notna()]
    # a null or repeated tie would let row order pick the winner
    bad = out[tie].isna() | out.duplicated([key, tie], keep=False)
    if bad.any():
        n = int(bad.sum())
        raise ValueError(f"{n} row(s) with a null or repeated {tie}")
    out = out.sort_values([key, ts, tie])
    out = out.drop_duplicates(key, keep="last")
    return out.reset_index(drop=True)


UPDATES = pd.DataFrame({
    "ingest_id": [1, 2, 3, 4, 5],
    "customer_id": [101, 101, 102, 101, 102],
    "city": ["Lisbon", "Porto", "Paris", "Braga", None],
    "updated_at": [
        "2026-03-05T14:30:00+01:00",
        "2026-03-05T13:30:00Z",
        "2026-03-04T08:00:00",
        "2026-03-05T13:30:00+00:00",
        None,
    ],
})

if __name__ == "__main__":
    print(latest_per_key(UPDATES).to_string(index=False))
