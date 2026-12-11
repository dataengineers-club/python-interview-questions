import subprocess
import sys
from pathlib import Path

import pandas as pd

from conftest import load

mod = load("chapters/07-pandas/q22_dtypes.py")

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "q22_customers.csv"
CSV_DTYPE = "datetime64[us, UTC]"


def test_rule1_zip_keeps_its_leading_zero():
    df = mod.load_customers(SAMPLE)
    assert df["zip"].tolist() == ["02134", "94105", "00501"]


def test_rule1_missing_age_stays_missing():
    df = mod.load_customers(SAMPLE)
    assert df["age"].isna().tolist() == [False, True, False]
    assert df["age"].dropna().tolist() == [34, 51]


def test_rule1_signup_offsets_become_utc_instants():
    df = mod.load_customers(SAMPLE)
    utc = df["signup"].tolist()
    assert utc[0] == pd.Timestamp("2026-01-02 10:00:00Z")
    assert utc[1] == pd.Timestamp("2026-01-03 08:00:00Z")
    assert utc[2] == pd.Timestamp("2026-01-04 09:30:00Z")


def test_rule2_load_customers_declares_every_dtype():
    df = mod.load_customers(SAMPLE)
    assert str(df["customer_id"].dtype) == "str"
    assert str(df["zip"].dtype) == "str"
    assert str(df["age"].dtype) == "Int64"
    assert str(df["signup"].dtype) == CSV_DTYPE


def test_rule3_a_plain_read_casts_silently():
    plain = pd.read_csv(SAMPLE)
    assert str(plain["zip"].dtype) == "int64"
    assert plain["zip"].iloc[0] == 2134
    assert str(plain["age"].dtype) == "float64"
    assert plain["age"].isna().tolist() == [False, True, False]


def test_rule4_roundtrip_maps_columns_in_order(tmp_path):
    df = mod.load_customers(SAMPLE)
    out = mod.roundtrip_dtypes(df, tmp_path)
    assert list(out) == ["csv", "parquet"]
    columns = ["customer_id", "age", "zip", "signup"]
    for fmt in out:
        assert list(out[fmt]) == columns
        assert all(isinstance(v, str) for v in out[fmt].values())


def test_rule4_csv_roundtrip_loses_the_dtypes(tmp_path):
    df = mod.load_customers(SAMPLE)
    out = mod.roundtrip_dtypes(df, tmp_path)
    assert out["csv"]["customer_id"] == "str"
    assert out["csv"]["age"] == "float64"
    assert out["csv"]["zip"] == "int64"
    assert out["csv"]["signup"] == "str"


def test_rule5_parquet_roundtrip_keeps_the_dtypes(tmp_path):
    df = mod.load_customers(SAMPLE)
    out = mod.roundtrip_dtypes(df, tmp_path)
    assert out["parquet"]["customer_id"] == "str"
    assert out["parquet"]["age"] == "Int64"
    assert out["parquet"]["zip"] == "str"
    assert out["parquet"]["signup"] == CSV_DTYPE


def test_edge_csv_roundtrip_strips_leading_zeros(tmp_path):
    df = mod.load_customers(SAMPLE)
    mod.roundtrip_dtypes(df, tmp_path)
    back = pd.read_csv(tmp_path / "customers.csv")
    assert back["zip"].tolist() == [2134, 94105, 501]


def test_edge_parquet_keeps_the_missing_age(tmp_path):
    df = mod.load_customers(SAMPLE)
    mod.roundtrip_dtypes(df, tmp_path)
    back = pd.read_parquet(tmp_path / "customers.parquet")
    assert str(back["age"].dtype) == "Int64"
    assert back["age"].isna().tolist() == [False, True, False]


def test_c1_pyarrow_backend_does_not_fix_the_zip_read():
    """C1: dtype_backend changes the backing, not the inference."""
    df = pd.read_csv(mod.SAMPLE, dtype_backend="pyarrow")
    assert str(df["zip"].dtype) == "int64[pyarrow]"
    assert str(df["age"].dtype) == "int64[pyarrow]"
    declared = mod.load_customers(mod.SAMPLE)
    assert declared["zip"].str.startswith("0").any()


def test_demo_stdout_matches_expected_file():
    script = ROOT / "chapters/07-pandas" / "q22_dtypes.py"
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = ROOT / "tests" / "expected" / "q22.txt"
    assert done.stdout == expected.read_bytes()
