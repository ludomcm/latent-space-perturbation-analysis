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

## 2026-12-23 · Step 2 · EDA on train

### D12. Gap in the audit
- The audit looked for NaN, inf and negative values, but not for implausible finite values.
- The first look at the train overview showed `SRC_TO_DST_SECOND_BYTES` with a max of ~8.9e304 and
  `DST_TO_SRC_SECOND_BYTES` with ~1.9e219, which are physically impossible; skewness was NaN (overflow).
- Possible 32-bit caps to check: flow duration (max 4,294,966) and the two throughput columns (max ~4.29e9).
- Possible redundant columns to check: LONGEST_FLOW_PKT / MAX_IP_PKT_LEN, TCP_FLAGS vs client|server, ICMP_TYPE vs ICMP_IPV4_TYPE.
- Lesson: add quantile and range checks to the audit routine of any new dataset (CIC-2018, UNSW-NB15).

### D13. Redundant columns (verified on train, fraction = 1.0)
- `MAX_IP_PKT_LEN` == `LONGEST_FLOW_PKT` → drop `MAX_IP_PKT_LEN`.
- `TCP_FLAGS` == `CLIENT_TCP_FLAGS | SERVER_TCP_FLAGS` → drop `TCP_FLAGS`.
- `ICMP_IPV4_TYPE` == `ICMP_TYPE // 256` → drop `ICMP_IPV4_TYPE`.
- Features: 38 → 35.

### D14. Artifacts found in train
- `FLOW_DURATION_MILLISECONDS`: 70.8% of train rows are ≈ 4,294,967 ms (2^32 µs in ms), a probable
  32-bit wrap-around. The share depends on the class (ddos 95.6%, password 87.2%, ..., dos 26.3%), so
  it is a potential shortcut and breaks the meaning of "duration" for the perturbation experiment.
- **Verified:** on wrapped rows (585,856 in train) the reconstructed duration `4294967 - value` is >= max(DURATION_IN,
  DURATION_OUT) in 100% of rows and equal in 97.3% (99th percentile of the difference: 47 ms). Non-wrapped rows
  (241,588) all have duration 0. Encoding: 0 for flows < 1 ms, `4294967 - duration` otherwise.
- `SRC_TO_DST_SECOND_BYTES` / `DST_TO_SRC_SECOND_BYTES`: 612 rows above 1e12, only Benign (399) and
  mitm (213, i.e. 8.8% of mitm in train).
- Throughput columns: only 23 rows above 4e9, no action needed.

### D15. Duration fix
- **Decision:** in script 01, `duration = 4294967 - value` where value > 4e6, after asserting on the full dataset that
  all other values are 0 (so the mapping is one-to-one and row counts do not change).
- **Why:** the raw column mostly encoded "flow longer than 1 ms" and its share depends on the class (shortcut), and
  the duration is one of the features to perturb in Step 5.
- Not replaced with max(in, out): in ~2.6% of rows the flow duration is legitimately longer.
- Applied: 3,127,422 raw rows corrected; row counts unchanged after cleaning (1,034,305)

### D16. Implausible `*_SECOND_BYTES` values (decision pending the cap)
- 612 train rows above 1e12 (Benign 399 = 0.18% of Benign, mitm 213 = 8.8% of mitm), max ~8.9e304.
- Not explained by tiny durations (median 359 ms vs 156 ms on normal rows); these rows are heavier
  (median IN_BYTES 37,343 vs 974, IN_PKTS 153 vs 8), but a quarter have only 1-2 packets. Cause unknown.
- **Decision (working):** constant cap at 1e8 as the first pipeline step, before `log1p`. Not in script 01 (would change
  duplicates and the saved split). A fixed domain cap is not learned from data, so no leakage.
- **Evidence:** the main distribution ends at ~1e8 (per-decade count drops 23x for SRC, 90x for DST); above 1e8 there are
  4,968 (SRC) and 2,979 (DST) train rows. Above 1e8: mitm 12.8% / 11.7% of the class, backdoor 8.5%, Benign 1.7% / 0.33%,
  other classes < 1.2%. DST has a cluster of 1,127 injection rows in 1e9-1e10.
- **Column meaning:** the value exceeds the total bytes in ~31-32% of rows (median ratio = 1), so it is not "bytes in the busiest
  second". Check the official definition before describing it in the thesis.
- **Open check (Step 3):** ablation with and without these two columns, cap 1e8 vs 1e9.
- **Risk:** residual shortcut (mitm). Check in Step 3 by training the classifier with and without these two columns.
**Recomputation test:** with duration > 0, ratio = column / total bytes is exactly 1 in ~60% of rows and > 1 in ~40%,
  never < 1. With duration == 0, ratio > 1 only in ~10%. So the column is not bytes / duration in ms and cannot be
  reliably recomputed from bytes and duration.
- **Consequence for Step 5:** treat the two columns as a group with IN_BYTES / OUT_BYTES (same multiplicative factor)
  or drop them. Decide after the Step 3 ablation (with / without these two columns).

### D18. Column families (working decisions, train EDA, cap 1e8 applied)
- Dropped as redundant (D13): MAX_IP_PKT_LEN, TCP_FLAGS, ICMP_IPV4_TYPE → 35 features.
- Categorical (one-hot, `min_frequency=0.001`, unseen/rare → "infrequent"): PROTOCOL (6), DNS_QUERY_TYPE (12),
  FTP_COMMAND_RET_CODE (17, 99.56% zero), L7_PROTO (199; top 10 cover 96.9% of train).
- TCP flags: CLIENT/SERVER_TCP_FLAGS decomposed into bits; keep a bit if it is set in >= 0.1% of train rows
  (client: FIN, SYN, RST, PSH, ACK, URG; server: FIN, SYN, RST, PSH, ACK). URG is set in 8,402 client rows (1.0%) but
  only 4 server rows; ECE/CWR < 0.05% (dropped). (An earlier inference from max = 223 that URG is never set was wrong.)
- `log1p` + scaler: 23 non-negative magnitude columns with skew > 1.5 (bytes, packets, durations, rates, counts, SECOND_BYTES, DNS_TTL_ANSWER).
  Scaler only: MIN_IP_PKT_LEN, TCP_WIN_MAX_IN/OUT, MIN_TTL, MAX_TTL (bounded header fields; TTL skew 1.64/1.68 is not a long-tail effect).
- Rule: log1p iff skew > 1.5 (train, after cap) AND the column is a non-negative magnitude. Domain-guided exception stated in the thesis.
- Duration skew after the fix: 101.3 (was -0.92 before D15).
- **Anomaly:** ICMP_TYPE != 0 in 17.7% of rows while only 1.66% are ICMP/ICMPv6 flows; some values are not valid ICMP
  types (e.g. 32256, 37120). Decision after the crosstab by protocol and class. ICMP_TYPE anomaly resolved in D19.

### D19. ICMP_TYPE
- 17.72% of train rows have ICMP_TYPE != 0 but only 1.66% are ICMP/ICMPv6 flows. For ICMP (1) and ICMPv6 (58) the field is
  non-zero in 98.6% / 100%; for TCP it is non-zero in 18.1% (~133,000 rows, ~91% of all non-zero values); UDP and IGMP: 0%.
- The share of non-zero values depends on the class: password 35.9%, Benign 21.9%, ransomware 20.1%, ddos 10.7%, xss 10.7%,
  injection 10.1%, others <= 1.1% (backdoor, mitm, scanning, dos). Cause unknown; candidate shortcut.
- **Decision (working):** in the pipeline (not script 01), set ICMP_TYPE = 0 where PROTOCOL not in {1, 58}, then one-hot with
  `min_frequency=0.001`. Fixed domain rule, no learned parameter.
- **Open check (Step 3):** ablation with raw / masked / dropped ICMP_TYPE.
- DNS_QUERY_TYPE != 0: mitm 86.6%, dos 43.6%, Benign 29.6%, others < 1.2%: plausible (DNS spoofing in mitm), kept; included in the ablation.

### D20. Correlated features (train, 100,000-row subsample, Spearman, continuous columns)
- Pairs with |rho| >= 0.95: RETRANSMITTED_IN_BYTES / _PKTS (0.998), RETRANSMITTED_OUT_BYTES / _PKTS (0.997),
  MIN_TTL / MAX_TTL (0.993), FLOW_DURATION_MILLISECONDS / DURATION_IN (0.971).
- **Decision:** keep all features (none is an exact duplicate; a VAE tolerates correlated inputs).
- **Use:** correlated features define perturbation groups for Step 5 (perturb together, read the sensitivity ranking per group).
- Checks (train): MIN_TTL == MAX_TTL in 98.4% of rows; DURATION_IN == FLOW_DURATION in 88.7%, DURATION_OUT in 83.4%
  (29.2% of rows have duration 0, where all three are 0, so part of the equality is trivial). Retransmissions are zero in
  83.9% (IN) / 81.0% (OUT) of rows; among non-zero rows Spearman(bytes, pkts) = 0.833 / 0.821.
- 0.8 <= |rho| < 0.95: LONGEST_FLOW_PKT / NUM_PKTS_1024_TO_1514_BYTES (0.889), SHORTEST_FLOW_PKT / MIN_IP_PKT_LEN (0.885),
  FLOW_DURATION / DURATION_OUT (0.882), OUT_BYTES / OUT_PKTS (0.870), DURATION_IN / DURATION_OUT (0.857).
  IN_BYTES / IN_PKTS is below 0.8 (unexplained).

### D21. Perturbation groups for Step 5 (working, to refine)
- duration: FLOW_DURATION_MILLISECONDS, DURATION_IN, DURATION_OUT
- ttl: MIN_TTL, MAX_TTL
- retransmissions in / out: RETRANSMITTED_*_BYTES + RETRANSMITTED_*_PKTS
- volume in / out: IN_BYTES + IN_PKTS, OUT_BYTES + OUT_PKTS (physical link, even where rho < 0.95)
- large / small packets: LONGEST_FLOW_PKT + NUM_PKTS_1024_TO_1514_BYTES, SHORTEST_FLOW_PKT + MIN_IP_PKT_LEN
- rates (throughput, SECOND_BYTES): not recomputable (D16) → perturbed with the same factor as the volume group of the same direction.
- To check in Step 5: whether the NUM_PKTS_* bins sum to IN_PKTS + OUT_PKTS (coherence of the packet-size group).
- Sensitivity rankings are read per group, since correlated features give similar effects.

### Status
- Step 1 completed and merged into `main` with tag `phase1`.
- EDA on the train set completed (`01_eda_train`)
- Next: preprocessing pipeline (Step 2).

## Limits to discuss in the thesis
- Random split, no time information: near-duplicate flows from the same attack campaign may still be in
  train and test, so performance is probably optimistic.
- Cleaning changed the class proportions: classifier metrics do not describe real traffic.
- NetFlow has no payload: some attack classes overlap with benign traffic by construction.