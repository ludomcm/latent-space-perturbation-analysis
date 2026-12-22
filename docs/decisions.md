# Decision log

Working log of data and design decisions. Each entry: what was decided, why,
and where the evidence is. Numbers come from `results/tables/`.

## 2026-12-22 · Step 1 · Data audit and cleaning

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

### D6. Class sizes after cleaning (expected, verify with the script output)
| Class | Rows | Expected in test (~10%) |
| --- | --- | --- |
| Benign | 276,582 | ~27,700 |
| ddos | 216,529 | ~21,700 |
| xss | 201,363 | ~20,100 |
| password | 179,817 | ~18,000 |
| injection | 130,019 | ~13,000 |
| scanning | 23,041 | ~2,300 |
| dos | 3,243 | ~320 |
| mitm | 3,035 | ~300 |
| ransomware | 559 | ~56 |
| backdoor | 117 | ~12 |

- **Issue:** backdoor will have ~12 test samples → per-class metrics unreliable.
- **Tentative decision:** keep it, report it as "unreliable" (alternatives: merge into "other attacks"
  or exclude from per-class analyses).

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
- [ ] Check the pairs of conflicting classes in more detail (dos vs injection vs xss).

## Limits to discuss in the thesis
- Random split, no time information: near-duplicate flows from the same attack campaign may still be in
  train and test, so performance is probably optimistic.
- Cleaning changed the class proportions: classifier metrics do not describe real traffic.
- NetFlow has no payload: some attack classes overlap with benign traffic by construction.