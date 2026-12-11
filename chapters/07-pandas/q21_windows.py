"""Window-style columns: rank, running total, 7-day sum."""

import pandas as pd


def add_windows(df: pd.DataFrame) -> pd.DataFrame:
    """Per user: amount rank, running total, 7-day rolling sum."""
    nulls = int(df["user_id"].isna().sum())
    if nulls:
        # groupby drops null keys; fail here, not in astype below
        raise ValueError(f"{nulls} row(s) with a null user_id")
    # a new frame whose index, named pos, is the input position
    out = df.reset_index(drop=True).rename_axis("pos")
    out["ts"] = pd.to_datetime(
        out["ts"], utc=True, format="ISO8601"
    )
    out = out.sort_values(
        ["user_id", "ts", "pos"], ignore_index=True
    )
    by_user = out.groupby("user_id")["amount"]
    out["rank"] = by_user.rank(ascending=False, method="min")
    out["rank"] = out["rank"].astype("int64")
    out["running_total"] = by_user.cumsum()
    roll = out.groupby("user_id").rolling("7D", on="ts")["amount"]
    out["rolling_7d"] = roll.sum().droplevel(0).to_numpy()
    return out


EVENTS = pd.DataFrame({
    "user_id": ["a", "a", "b", "a", "a"],
    "ts": ["2026-03-01T00:00:00Z", "2026-03-05T00:00:00Z",
           "2026-03-01T00:00:00Z", "2026-03-08T00:00:00Z",
           "2026-03-08T00:00:00+01:00"],
    "amount": [10.0, 20.0, 5.0, 20.0, 1.0],
})

if __name__ == "__main__":
    out = add_windows(EVENTS)
    # print the UTC instants without "+00:00" so the table fits
    out["ts"] = out["ts"].dt.strftime("%Y-%m-%d %H:%M")
    print(out.to_string(index=False))
