"""Step 1.2: deterministic cleaning of NF-ToN-IoT-v2.

Reads data/raw/ton_v2.csv, drops identifier columns, removes exact duplicates
and rows whose features appear with conflicting labels, and saves the result
as data/interim/ton_clean.parquet.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "raw" / "ton_v2.csv"
OUT_PATH = ROOT / "data" / "interim" / "ton_clean.parquet"
TABLES = ROOT / "results" / "tables"

DROP_ID = ["IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT", "DNS_QUERY_ID"]
LABELS = ["Label", "Attack"]

OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
TABLES.mkdir(parents=True, exist_ok=True)

# 1. load without identifier columns
header = pd.read_csv(CSV_PATH, nrows=0).columns
usecols = [c for c in header if c not in DROP_ID]
df = pd.read_csv(CSV_PATH, usecols=usecols, dtype={"Attack": "category"})
for c in df.columns:
    if pd.api.types.is_integer_dtype(df[c]):
        df[c] = pd.to_numeric(df[c], downcast="integer")
feat = [c for c in df.columns if c not in LABELS]
n0 = len(df)
print("loaded:", n0)

# 1b. wrapped duration: stored value = 4294967 - true duration (2^32 us in ms)
WRAP_MS = 4_294_967
col = "FLOW_DURATION_MILLISECONDS"
wrapped = df[col] > 4_000_000
assert (df.loc[~wrapped, col] == 0).all(), "non-wrapped durations are not all 0"
df.loc[wrapped, col] = WRAP_MS - df.loc[wrapped, col]
assert df[col].between(0, 4_000_000).all()
print("wrapped durations fixed:", int(wrapped.sum()))

# 2. exact duplicates (same features and same label)
df = df.drop_duplicates(subset=feat + ["Attack"], keep="first")
n1 = len(df)
print("after exact dedup:", n1)

# 3. conflicts: same features, different labels (all versions removed)
conflict = df.duplicated(subset=feat, keep=False)
df = df.loc[~conflict]
n2 = len(df)
print("after removing conflicts:", n2, "| conflicting rows removed:", int(conflict.sum()))

# 4. constant columns
constant = [c for c in feat if df[c].nunique() == 1]
print("constant columns:", constant)
df = df.drop(columns=constant)

# 5. save
df["Attack"] = df["Attack"].cat.remove_unused_categories()
df = df.reset_index(drop=True)
df.to_parquet(OUT_PATH, index=False)

summary = pd.Series({"loaded": n0, "after_exact_dedup": n1, "after_conflicts": n2,
                     "constant_columns_dropped": len(constant), "final_columns": df.shape[1]})
summary.to_csv(TABLES / "cleaning_summary.csv", header=["value"])
df["Attack"].value_counts().to_csv(TABLES / "attack_counts_clean.csv", header=["n"])
print(df["Attack"].value_counts())
print("saved:", OUT_PATH)