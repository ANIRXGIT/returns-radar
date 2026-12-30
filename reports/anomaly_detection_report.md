# Returns Radar — Multi-Dimensional Anomaly Detection Report

**Phase:** 08 — Multi-Dimensional Anomaly Detection Engine  
**Config:** `config/anomaly_config.json` (zero hardcoded entity/scenario names)  
**Engine:** `src/anomaly_detection.py`  
**Independent Validator:** `src/validate_anomaly_coverage.py`  
**Outputs:** `data/processed/anomaly_detections.csv`, `data/processed/anomaly_signals.csv`, `data/processed/rolling_anomaly_metrics.csv`, `data/processed/anomaly_validation.csv`

> **Synthetic Data Disclaimer:** Every result below is computed from **synthetic, anonymised e-commerce data** and does **not** represent actual Myntra data or real company findings. Return-reason shares are observed patterns only, not confirmed root causes.

---

## A. Detection Methodology

Four complementary, scenario-independent methods evaluate **mature eligible delivered cohorts** (`delivered_date > 2026-10-09`, `observation_window_days = 30` loaded dynamically from `dataset_metadata`):

1. **Threshold-based detection:** Flags evaluated segments where `current_rate_pct - historical_baseline_pct >= 3.0 pp` (`n0 >= 30`, `n1 >= 30`).
2. **Statistical Z-score detection:** Pooled two-proportion Z-test comparing current vs historical return proportions; two-sided p-value via `math.erfc(abs(z) / sqrt(2))` (no SciPy dependency).
3. **Weighted 7-day rolling cohort rate:** Daily time series grouped by `delivered_date` (`rolling_7d_sum(returns) / rolling_7d_sum(mature_delivered) × 100`, `min n = 30`), compared against the platform historical baseline.
4. **14-day period-over-period change:** Latest 14-day mature delivered window (`2026-11-17` to `2026-11-30`, `n = 1,374`) vs preceding 14 days (`2026-11-03` to `2026-11-16`, `n = 1,376`), requiring `>= +3.0 pp` **and** `>= +20%` relative increase (`n >= 30` each).

All methods exclude `Cancelled`, `RTO`, `Immature` cohorts, and return initiations outside the 30-day window.

---

## B. Historical Baseline

| Parameter | Value |
| --- | --- |
| Historical reference window (`delivered_date`) | `2026-09-04` to `2026-10-09` (`3,438` mature items) |
| Platform weighted historical baseline | **`14.81%`** (`509 / 3,438`) |
| Current monitoring window (`delivered_date`) | `2026-10-10` to `2026-11-30` (`5,070` mature items, `52` days) |
| `data_as_of_date` / `observation_window_days` | `2026-12-30` / `30` days (from `dataset_metadata`) |

---

## C. Detection Configuration (`config/anomaly_config.json`)

- Minimum samples: `minimum_current_sample_size = 30`, `minimum_baseline_sample_size = 30`
- Threshold method: `minimum_rate_difference_pp = 3.0`
- Z-score cutoffs: `watchlist = 2.0`, `high_priority = 3.0`, `critical = 4.0`
- Priority classification: `Critical` (`>= 10 pp, z >= 4.0, n1 >= 100`), `High Priority` (`>= 5 pp, z >= 3.0, n1 >= 50`), `Watchlist` (`>= 3 pp, z >= 2.0, n1 >= 30`)
- Rolling average: `window_days = 7`, `minimum_window_sample = 30`
- Period comparison: `comparison_window_days = 14`, `minimum_sample_size = 30`, `minimum_rate_increase_pp = 3.0`, `minimum_relative_increase_pct = 20.0`

*(All parameters are illustrative project assumptions, not actual Myntra thresholds.)*

---

## D. Threshold Detection Results

- **Total `threshold` signals (`>= +3.0 pp`, `n0 >= 30`, `n1 >= 30`):** **`146`** across evaluated dimensions (`brand: 3`, `brand_city: 33`, `brand_pincode: 10`, `brand_sku: 33`, `brand_warehouse: 11`, `business_type: 1`, `category: 1`, `city: 5`, `pincode: 15`, `sku: 33`, `warehouse: 1`).

---

## E. Statistical Detection Results

- **Total `z_score` signals (`z >= 2.0`):** **`32`** (`brand: 1`, `brand_city: 6`, `brand_pincode: 3`, `brand_sku: 5`, `brand_warehouse: 6`, `business_type: 1`, `category: 1`, `city: 1`, `pincode: 2`, `sku: 5`, `warehouse: 1`).

---

## F. Rolling Average Results (`rolling_anomaly_metrics.csv`)

- **Total calendar days covered:** `88` (`2026-09-04` to `2026-11-30`)
- **Flagged monitoring days (`diff >= 3.0 pp` & `z >= 2.0`):** **`21`** (`2026-11-08` through `2026-11-30`, peaking at **`20.69%`, `z = 3.81`** on `2026-11-17` and **`20.61%`, `z = 3.82`** on `2026-11-25`).

---

## G. Period Comparison Results (`period_change_14d`)

- **Windows:** `2026-11-03..2026-11-16` (`n = 1,376`) vs `2026-11-17..2026-11-30` (`n = 1,374`)
- **Total `period_change_14d` signals:** **`17`** (`brand: 3`, `brand_warehouse: 3`, `category: 1`, `city: 3`, `pincode: 6`, `warehouse: 1`).

---

## H. Brand-Level Findings

| Brand | Hist. n0 | Hist. (%) | Curr. n1 | Curr. (%) | Diff (pp) | Z-Score | p-value | Priority | Top Observed Reason | Methods |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| VerveThread | 390 | 11.28 | 538 | 20.26 | +8.98 | 3.6382 | 0.000275 | High Priority | Product Quality | `threshold, z_score` |
| NorthLoom | 343 | 11.08 | 501 | 15.37 | +4.29 | 1.7846 | 0.074329 | Normal | Other | `threshold` |
| PulseFit | 276 | 10.51 | 421 | 14.49 | +3.98 | 1.5332 | 0.125221 | Normal | Other | `period_change_14d, threshold` |
| SolStride | 475 | 17.89 | 754 | 20.16 | +2.26 | 0.9798 | 0.327188 | Normal | Other | — |
| KalaWeave | 384 | 16.67 | 572 | 18.18 | +1.52 | 0.6034 | 0.546219 | Normal | Image Mismatch | `period_change_14d` |
| MonsoonCraft | 316 | 14.24 | 420 | 14.29 | +0.05 | 0.0174 | 0.986151 | Normal | Size/Fit | — |
| Aarambh Apparel | 384 | 19.79 | 566 | 19.26 | -0.53 | -0.2039 | 0.838464 | Normal | Size/Fit | — |
| UrbanPebble | 295 | 13.90 | 418 | 12.68 | -1.22 | -0.4738 | 0.635642 | Normal | Other | `period_change_14d` |
| SaffronDrape | 341 | 16.42 | 502 | 14.94 | -1.48 | -0.5829 | 0.559929 | Normal | Other | — |
| TerraLuxe | 234 | 13.25 | 378 | 10.58 | -2.67 | -1.0008 | 0.316934 | Normal | Size/Fit | — |

---

## I. SKU-Level Findings (Top 10 by `diff_pp`, Evaluated SKUs)

| SKU | Hist. n0 | Hist. (%) | Curr. n1 | Curr. (%) | Diff (pp) | Z-Score | Priority | Top Observed Reason |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `SKU-KLW-001` | 50 | 12.00 | 72 | 31.94 | +19.94 | 2.5451 | Watchlist | Image Mismatch |
| `SKU-VRT-003` | 45 | 11.11 | 55 | 30.91 | +19.80 | 2.3777 | Watchlist | Product Quality |
| `SKU-KLW-002` | 56 | 14.29 | 79 | 31.65 | +17.36 | 2.3124 | Watchlist | Image Mismatch |
| `SKU-VRT-004` | 46 | 4.35 | 78 | 19.23 | +14.88 | 2.3276 | Watchlist | Product Quality |
| `SKU-AAR-003` | 44 | 22.73 | 76 | 36.84 | +14.11 | 1.6018 | Normal | Size/Fit |
| `SKU-AAR-001` | 47 | 14.89 | 56 | 28.57 | +13.68 | 1.6602 | Normal | Size/Fit |
| `SKU-SLS-004` | 66 | 10.61 | 104 | 24.04 | +13.43 | 2.1835 | Watchlist | Damaged Product |
| `SKU-SFD-007` | 41 | 4.88 | 68 | 17.65 | +12.77 | 1.9301 | Normal | Other |
| `SKU-PLF-004` | 38 | 2.63 | 40 | 15.00 | +12.37 | 1.9103 | Normal | Other |
| `SKU-AAR-002` | 54 | 20.37 | 80 | 32.50 | +12.13 | 1.5405 | Normal | Size/Fit |

---

## J. Warehouse-Level Findings

| Warehouse | Hist. n0 | Hist. (%) | Curr. n1 | Curr. (%) | Diff (pp) | Z-Score | p-value | Priority | Top Observed Reason |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `WH-BLR-02` | 642 | 13.08 | 914 | 19.04 | +5.95 | 3.1084 | 0.001881 | High Priority | Product Quality |
| `WH-MUM-01` | 844 | 13.86 | 1,261 | 15.86 | +2.00 | 1.2561 | 0.209096 | Normal | Size/Fit |
| `WH-DEL-01` | 855 | 16.26 | 1,258 | 16.93 | +0.67 | 0.4083 | 0.683044 | Normal | Other |
| `WH-BLR-01` | 665 | 15.34 | 1,001 | 15.48 | +0.15 | 0.0809 | 0.935529 | Normal | Other |
| `WH-KOL-01` | 432 | 15.51 | 636 | 15.41 | -0.10 | -0.0446 | 0.964442 | Normal | Size/Fit |

**Notable `brand_warehouse` findings:** `VerveThread | WH-BLR-02` (`26.76%` vs `13.08%`, `+13.68 pp`, `z = 5.08`, **Critical**, `Product Quality`) and `SolStride | WH-DEL-01` (`27.02%` vs `16.26%`, `+10.76 pp`, `z = 4.01`, **Critical**, `Other` — regional hub fulfilling Jaipur/Lucknow).

---

## K. Geographic Findings (Cities)

| City | Hist. n0 | Hist. (%) | Curr. n1 | Curr. (%) | Diff (pp) | Z-Score | p-value | Priority | Top Observed Reason |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Ahmedabad | 201 | 11.94 | 309 | 19.09 | +7.15 | 2.1386 | 0.032467 | Watchlist | Size/Fit |
| Kochi | 168 | 10.12 | 213 | 15.96 | +5.84 | 1.6631 | 0.096283 | Normal | Other |
| Lucknow | 262 | 17.18 | 427 | 22.25 | +5.07 | 1.6064 | 0.108180 | Normal | Other |
| Chennai | 262 | 15.27 | 415 | 20.24 | +4.97 | 1.6296 | 0.103185 | Normal | Size/Fit |
| Jaipur | 295 | 15.59 | 365 | 18.90 | +3.31 | 1.1149 | 0.264903 | Normal | Other |
| Bengaluru | 427 | 14.52 | 591 | 17.26 | +2.74 | 1.1731 | 0.240773 | Normal | Other |
| Hyderabad | 293 | 14.33 | 447 | 15.66 | +1.33 | 0.4920 | 0.622700 | Normal | Size/Fit |
| Mumbai | 476 | 13.24 | 718 | 14.48 | +1.25 | 0.6094 | 0.542242 | Normal | Other |
| Kolkata | 228 | 14.04 | 338 | 14.79 | +0.76 | 0.2512 | 0.801639 | Normal | Size/Fit |
| Guwahati | 143 | 16.08 | 214 | 14.95 | -1.13 | -0.2900 | 0.771841 | Normal | Size/Fit |

*(At the `brand_city` grain, `SolStride | Jaipur` [`33.33%`, `+17.74 pp`, `z = 3.78`] and `SolStride | Lucknow` [`34.04%`, `+16.87 pp`, `z = 3.83`] both trigger **High Priority**.)*

---

## L. Return Reason Patterns

Every segment row in `anomaly_detections.csv` includes counts and percentage shares across all six standardised categories (`Size/Fit`, `Product Quality`, `Image Mismatch`, `Wrong Product Delivered`, `Damaged Product`, `Other`) plus `top_observed_return_reason`. These are descriptive patterns supporting subsequent root cause analysis — **not** confirmed causes.

---

## M. Consolidated Anomaly Register (`anomaly_detections.csv`)

- **Total segments tracked across 11 dimensions:** **`764`**
- **Flagged anomaly records (`is_anomaly_flagged = True`):** **`32`** (`ANOM-0001` through `ANOM-0032`)
- **Total method-level audit signals (`anomaly_signals.csv`):** **`216`** (`threshold: 146`, `z_score: 32`, `rolling_7d: 21`, `period_change_14d: 17`)
- *(Note: `sku` and `brand_sku` represent the same physical grain in this catalog — `80` rows each — so `5` SKU anomalies appear in both `sku` and `brand_sku` listings for complete dimensional auditability.)*

---

## N. Priority Classification

| Priority | Count | Share of 764 |
| --- | ---: | ---: |
| **Critical** | **2** | 0.26% |
| **High Priority** | **5** | 0.65% |
| **Watchlist** | **25** | 3.27% |
| Normal | 329 | 43.06% |
| Not Evaluated | 403 | 52.75% |

*(Majority of `Not Evaluated` rows are sparse `brand_pincode` cells: `348 / 360` below `n = 30`. Insufficient samples are never classified `Normal`.)*

---

## O. Independent Scenario Coverage Validation (`anomaly_validation.csv`)

Evaluated post-hoc by `src/validate_anomaly_coverage.py` (never imported into or used by `src/anomaly_detection.py`):

| Scenario | Expected Segment | Obs. (%) | Bench. (%) | Diff (pp) | Z-Score | Priority | Top Reason | Methods | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| **A** | `Aarambh Apparel \| SKU-AAR-001` | 28.57 | 14.89 | +13.68 | 1.6602 | Normal | Size/Fit | `threshold` | `SIGNAL_ONLY_BELOW_PRIORITY` |
| **A** | `Aarambh Apparel \| SKU-AAR-002` | 32.50 | 20.37 | +12.13 | 1.5405 | Normal | Size/Fit | `threshold` | `SIGNAL_ONLY_BELOW_PRIORITY` |
| **A** | `Aarambh Apparel \| SKU-AAR-003` | 36.84 | 22.73 | +14.11 | 1.6018 | Normal | Size/Fit | `threshold` | `SIGNAL_ONLY_BELOW_PRIORITY` |
| **B** | `VerveThread \| WH-BLR-02` | 26.76 | 13.08 | +13.68 | 5.0761 | **Critical** | Product Quality | `threshold, z_score` | `DETECTED` |
| **C** | `KalaWeave \| SKU-KLW-001` | 31.94 | 12.00 | +19.94 | 2.5451 | **Watchlist** | Image Mismatch | `threshold, z_score` | `DETECTED` |
| **C** | `KalaWeave \| SKU-KLW-002` | 31.65 | 14.29 | +17.36 | 2.3124 | **Watchlist** | Image Mismatch | `threshold, z_score` | `DETECTED` |
| **D** | `SolStride \| Jaipur` | 33.33 | 15.59 | +17.74 | 3.7781 | **High Priority** | Other | `threshold, z_score` | `DETECTED` |
| **D** | `SolStride \| Lucknow` | 34.04 | 17.18 | +16.87 | 3.8329 | **High Priority** | Other | `threshold, z_score` | `DETECTED` |

### Coverage Verdict & Root Cause of Scenario A Power Gap

- **Method-level signal coverage:** **`4 / 4` scenarios (`8 / 8` expected segments triggered `threshold`).**
- **Priority-flagged coverage (`Watchlist`+):** **`3 / 4` scenarios (`5 / 8` expected segments).** Do **not** claim 100% priority-flagged coverage.
- **Why Scenario A landed at `z = 1.54–1.66`:** Under the specified `brand_sku -> sku_historical` self-baseline rule, each affected SKU only has `n0 = 44–54` historical deliveries over 36 days, inflating the pooled Z-test standard error and letting random baseline variance push `SKU-AAR-002/003` baselines to `20.37%`/`22.73%`. No threshold was weakened and no hardcoding was added. As an independent diagnostic check, comparing the exact same current counts against the `Apparel` category historical baseline (`n0 = 727`, `15.68%`) yields `z = 2.50` (`SKU-AAR-001`), `z = 3.77` (`SKU-AAR-002`), and `z = 4.60` (`SKU-AAR-003`), with `Size/Fit` accounting for `75.0%`, `80.8%`, and `89.3%` of current returns respectively.

---

## P. Limitations

1. **Sparse single-SKU self-baselines:** 36-day SKU self-baselines (`n0 ≈ 44–54`) have low statistical power in pooled Z-tests (demonstrated by Scenario A).
2. **Multiple comparisons:** Evaluating `361` segments across 11 dimensions without FDR correction naturally yields some false-positive `Watchlist` flags (e.g., `SKU-VRT-003/004`, `Ahmedabad`).
3. **Normal approximation:** Two-proportion Z-test assumes moderate-to-large expected counts.
4. **Short 14-day period comparisons:** Subject to random variance and timing of injected surges.
5. **Overlapping `sku` & `brand_sku` grains:** Retained for explicit dimensional auditability; downstream dashboards should deduplicate by physical grain when summing alert counts.
6. **Synthetic data:** Simulated scenarios only — not actual Myntra data or confirmed root causes.

---

## Q. Validation Results

`src/anomaly_detection.py` internal checks: **`7 / 7 PASS`** (valid priorities, zero insufficient-sample misclassifications, unique `anomaly_id`s, all 11 dimensions evaluated, rolling flags computed, audit signals recorded, completed + open return reconciliation).

---

## R. Automated Testing

Executed via `.\.venv\Scripts\pytest.exe -v`:

| Suite | Executed | Passed | Failed | Runtime |
| --- | ---: | ---: | ---: | --- |
| `tests/test_anomaly_detection.py` (Phase 08) | 14 | 14 | 0 | — |
| `tests/test_baseline.py` (regression) | 13 | 13 | 0 | — |
| `tests/test_metrics.py` (regression) | 28 | 28 | 0 | — |
| `tests/test_sql_analytics.py` (regression) | 20 | 20 | 0 | — |
| `tests/test_database.py` (regression) | 14 | 14 | 0 | — |
| `tests/test_clean_data.py` (regression) | 13 | 13 | 0 | — |
| **Total** | **102** | **102** | **0** | *(zero warnings)* |

*(Includes source-code audit test `test_no_hardcoded_scenario_identities` confirming zero scenario names, SKU codes, warehouse IDs, or target city names appear in `src/anomaly_detection.py` or `config/anomaly_config.json`.)*
