"""Read the customers CSV with declared dtypes."""

import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[2]
SAMPLE = HERE / "data" / "q22_customers.csv"


def load_customers(path) -> pd.DataFrame:
    """Read the file with declared dtypes, signup as UTC."""
    dtypes = {"customer_id": "str", "zip": "str", "age": "Int64"}
    df = pd.read_csv(path, dtype=dtypes)
    df["signup"] = pd.to_datetime(
        df["signup"], utc=True, format="ISO8601"
    )
    return df


def roundtrip_dtypes(df, folder) -> dict[str, dict[str, str]]:
    """Write as CSV and Parquet, read back, report dtypes."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "customers.csv", index=False)
    df.to_parquet(folder / "customers.parquet", index=False)
    back = {
        "csv": pd.read_csv(folder / "customers.csv"),
        "parquet": pd.read_parquet(folder / "customers.parquet"),
    }
    return {
        fmt: {col: str(dt) for col, dt in frame.dtypes.items()}
        for fmt, frame in back.items()
    }


if __name__ == "__main__":
    df = load_customers(SAMPLE)
    for name, dtype in df.dtypes.items():
        print(name, dtype)
    with tempfile.TemporaryDirectory() as folder:
        roundtrip = roundtrip_dtypes(df, folder)
        shown = ("age", "zip", "signup")
        for fmt, dtypes in roundtrip.items():
            cells = [f"{col}={dtypes[col]}" for col in shown]
            print(fmt + ": " + ", ".join(cells))
