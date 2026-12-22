# Decision log

Working log of data and design decisions. Each entry: what was decided, why,
and where the evidence is. Numbers come from `results/tables/`.

## 21-12-2026 · Step 1 · Data audit and cleaning

### D1. Dataset
- **Decision:** work only on NF-ToN-IoT-v2. CIC-2018 and UNSW-NB15 are an optional extension.
- **Why:** time constraint; the schema is shared, so the pipeline can be rerun later.
- **Evidence:** 16,940,496 flows, 45 columns (`ton_v2.csv`).

### D2. Dropped columns
- **Decision:** drop `IPV4_SRC_ADDR`, `IPV4_DST_ADDR`, `L4_SRC_PORT`, `L4_DST_PORT`, `DNS_QUERY_ID`.
- **Why:** identifiers / shortcut features. The model must learn traffic behaviour, not who the host is.
- **Note:** the file has no timestamp columns, so a temporal split is not possible.
- **Evidence:** `columns_template.csv`.

### D3. Audit findings (before cleaning)
- No NaN, inf or negative values in the 38 features (`value_problems.csv` is empty).
- `Label` and `Attack` are consistent: Benign only with `Label = 0`, all attacks only with `Label = 1`.
- Class distribution is very uneven: 36% benign, scanning 22%, xss 14.5%, ddos 12%, down to
  ransomware 0.02% (`attack_counts.csv`).
- `L7_PROTO` is a category, not a quantity: 213 distinct values, 1.9% have a decimal part
  (nDPI-style codes such as 7.178), value 0 covers 60.7% of flows and the top 10 values cover 97.4%
  (`l7_proto_counts.csv`).

### D4. Duplicates
- **Finding:** 16,940,496 flows → 1,054,278 unique (93.8% duplicates). Scanning (99.4%) and
  DoS (98.9%) are the most affected (`dedup_by_class.csv`).
- **Decision:** remove exact duplicates (same features and same label) before any split.
- **Why:** identical rows in train and test would inflate every metric (leakage).

### D5. Conflicting labels
- **Finding:** 19,973 rows share identical features with different labels (1.9% of unique rows).
  Mostly dos / injection / xss, often together with Benign (`label_conflict_pairs.csv`).
  Likely cause: NetFlow has no payload, so an application-layer attack can look like normal traffic.
- **Decision:** remove all rows involved in a conflict (every version).
- **Why:** a sample with two labels has no true class; evasion on it would be meaningless, and it
  would blur the class separation in the latent space.
- **Limit to state in the thesis:** removing ambiguous cases makes the dataset easier, especially for
  dos, xss, injection, mitm.

### D6. Class sizes after cleaning and split (verified)
Source: `attack_counts_clean.csv`, `split_counts.csv` (2026-12-22).

| Class | Rows | Train | Val | Test |
| --- | --- | --- | --- | --- |
| Benign | 276,582 | 221,266 | 27,658 | 27,658 |
| ddos | 216,529 | 173,223 | 21,653 | 21,653 |
| xss | 201,363 | 161,090 | 20,136 | 20,137 |
| password | 179,817 | 143,854 | 17,981 | 17,982 |
| injection | 130,019 | 104,015 | 13,002 | 13,002 |
| scanning | 23,041 | 18,433 | 2,304 | 2,304 |
| dos | 3,243 | 2,594 | 324 | 325 |
| mitm | 3,035 | 2,428 | 304 | 303 |
| ransomware | 559 | 447 | 56 | 56 |
| backdoor | 117 | 94 | 12 | 11 |
| **Total** | **1,034,305** | **827,444** | **103,430** | **103,431** |

- **Issue:** backdoor has only 11 test samples → per-class metrics are unreliable.
  Ransomware (56) is borderline; dos and mitm (~300) are usable.
- **Tentative decision:** keep backdoor and report it as "unreliable" (alternatives: merge into
  "other attacks" or exclude from per-class analyses).

### D7. Split and balancing
- **Decision:** stratified 80/10/10 split on `Attack`, on the full cleaned dataset. No balancing in the split.
- **Why:** validation and test must reflect the real (cleaned) distribution. Oversampling before the
  split would put copies in train and test.
- **Balancing:** only on the train set, with `WeightedRandomSampler` or class weights
  (weight ∝ 1/n or 1/√n, chosen on the validation set).
- **Evaluation:** macro-F1, per-class recall, PR-AUC, confusion matrix. Heavy analyses (UMAP,
  silhouette, Jacobian) use a per-class capped subset of the test set.

### D8. Environment
- WSL2 (Ubuntu) with 12 GB RAM, `torch` CPU build. Parquet used for cleaned data.

## Open questions
- [ ] `L7_PROTO` encoding: top-K one-hot (K chosen on train) vs. integer part as the category.
- [ ] TCP flags: decompose the bitmask into binary features (client, server, total).
- [ ] Final handling of backdoor (keep as unreliable / merge / exclude).
- [ ] Cap per class for the heavy analyses.
- [x] Check the pairs of conflicting classes (dos vs injection vs xss): done, see D5 and D11.
- [ ] Balancing weights for training: 1/n vs 1/sqrt(n), chosen on the validation set.
- [ ] Decide whether the classifier uses `y_binary`, `y_detailed`, or both.

## 22-12-2026 · Step 1 · Cleaning and split completed (tag `phase1`)

### D9. Cleaning verified
- `scripts/01_prepare_data.py`: 16,940,496 → 1,054,278 (exact dedup) → 1,034,305 rows
  (19,973 conflicting rows removed). No constant columns.
- Output: `data/interim/ton_clean.parquet` (38 features + `Label` + `Attack`).
- Class counts match the hand calculation (D6).

### D10. Split
- `scripts/02_split_data.py`, `SEED = 42`, stratified on `Attack`, two steps (80/20, then 50/50).
- Sizes: train 827,444 / val 103,430 / test 103,431. Per-class proportions are the same in
  the three sets (`split_counts.csv`).
- Targets: `y_detailed` is an integer, 0 = Benign, then attacks in alphabetical order (mapping in
  `data/splits/classes.json`). `y_binary` is asserted equal to `Label`.
- `split_indices.npz` stores row positions in `ton_clean.parquet`, plus `n_rows` to detect a
  mismatch. If script 01 changes, rerun script 02.
- `tests/test_splits.py`: no overlap, full coverage, stratification (3 tests passing).

### D11. Conflicting labels: classes involved
- The most frequent conflicts involve dos, injection and xss, often together with Benign
  (`label_conflict_pairs.csv`). They are not mainly dos vs ddos, as first assumed.
- Hypothesis (not verified): without payload, application-layer attacks look like benign HTTP traffic.
- Consequence to expect: strong overlap of dos / injection / xss in the latent space.

### Status
- Step 1 completed and merged into `main` with tag `phase1`.
- Next: EDA on the train set only (`01_eda_train`), then the preprocessing pipeline (Step 2).

## Limits to discuss in the thesis
- Random split, no time information: near-duplicate flows from the same attack campaign may still be in
  train and test, so performance is probably optimistic.
- Cleaning changed the class proportions: classifier metrics do not describe real traffic.
- NetFlow has no payload: some attack classes overlap with benign traffic by construction.