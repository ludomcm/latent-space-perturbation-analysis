"""Build targets and a stratified 80/10/10 split.

Reads only the label columns of data/interim/ton_clean.parquet and saves
row indices (not data), so the split is fixed and reproducible.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

SEED = 42
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "interim" / "ton_clean.parquet"
SPLITS = ROOT / "data" / "splits"
TABLES = ROOT / "results" / "tables"
SPLITS.mkdir(parents=True, exist_ok=True)
TABLES.mkdir(parents=True, exist_ok=True)

# 1. targets
lab = pd.read_parquet(DATA, columns=["Label", "Attack"])
attack = lab["Attack"].astype(str)

classes = ["Benign"] + sorted(c for c in attack.unique() if c != "Benign")
class_to_id = {c: i for i, c in enumerate(classes)}
y_detailed = attack.map(class_to_id).to_numpy()          # 0 = Benign, 1..9 = attacks
y_binary = (attack != "Benign").astype(int).to_numpy()   # 0 = benign, 1 = malicious

assert (y_binary == lab["Label"].to_numpy()).all(), "y_binary disagrees with Label"

# 2. stratified split on the detailed label
idx = np.arange(len(lab))
idx_train, idx_temp = train_test_split(
    idx, test_size=0.2, stratify=y_detailed, random_state=SEED)
idx_val, idx_test = train_test_split(
    idx_temp, test_size=0.5, stratify=y_detailed[idx_temp], random_state=SEED)

# 3. checks
assert len(set(idx_train) & set(idx_val)) == 0
assert len(set(idx_train) & set(idx_test)) == 0
assert len(set(idx_val) & set(idx_test)) == 0
assert len(idx_train) + len(idx_val) + len(idx_test) == len(idx)

# 4. save
np.savez(SPLITS / "split_indices.npz", train=np.sort(idx_train),
         val=np.sort(idx_val), test=np.sort(idx_test), n_rows=len(idx), seed=SEED)
np.save(SPLITS / "y_detailed.npy", y_detailed)
np.save(SPLITS / "y_binary.npy", y_binary)
(SPLITS / "classes.json").write_text(json.dumps(classes, indent=2))

# 5. report: counts and proportions per class and split
rows = []
for name, ids in [("train", idx_train), ("val", idx_val), ("test", idx_test)]:
    counts = np.bincount(y_detailed[ids], minlength=len(classes))
    rows.append(pd.Series(counts, index=classes, name=name))
report = pd.DataFrame(rows).T
report["total"] = report.sum(axis=1)
for s in ["train", "val", "test"]:
    report[f"{s}_pct"] = (report[s] / report[s].sum() * 100).round(3)
report.to_csv(TABLES / "split_counts.csv")
print(report)
print("sizes:", len(idx_train), len(idx_val), len(idx_test))