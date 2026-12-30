# Returns Radar — Historical Baseline & Benchmarking Report

**Phase:** 07 — Historical Baseline Calculation and Benchmarking  
**Config:** `config/baseline_config.json`  
**Engine:** `src/baseline.py`  
**Outputs:** `data/processed/baseline_metrics.csv`, `data/processed/baseline_comparisons.csv`, `data/processed/baseline_weekly_metrics.csv`

> **Synthetic Data Disclaimer:** All figures reflect **synthetic, anonymised e-commerce data** and do **not** represent actual Myntra data. Post-baseline comparisons are strictly descriptive — formal anomaly detection belongs to Phase 08.

---

## SECTION A: Baseline Methodology

- **Benchmark method:** `weighted_return_rate` (`sum(returned_in_window) / sum(mature_delivered_items) × 100`). Unweighted averages of brand percentages are **never** used.
- **Eligibility:** `is_eligible_delivered = 1`, `cohort_maturity_status = 'Mature'`, valid `delivered_date` within the historical window, and return initiation (if present) on or before `delivered_date + observation_window_days`. Both completed (`Returned`) and open (`Return Initiated`) requests are included in the numerator and also reported separately.
- **Exclusions:** `Cancelled`, `RTO`, `Immature` cohorts, invalid dates, and return initiations beyond day 30.
- **Peer-group benchmark:** For each brand, computed as the weighted historical return rate of **other brands in the same `business_type`** (`peer_group_exclude_self = true`).
- **Minimum sample size:** `30` mature delivered items (illustrative project assumption, not an actual Myntra threshold).
- **Scenario independence:** `config/baseline_config.json` and `src/baseline.py` contain zero anomalous brand names or scenario labels.

---

## SECTION B: Baseline Date Selection

Direct inspection of `src/generate_data.py` confirmed that injected anomaly windows are applied by **`order_date`**, not `delivered_date`:

- Earliest injected scenario start (`order_date`): **`2026-10-10`** (`Scenario C` in `src/generate_data.py`; followed by `2026-10-16`, `2026-10-20`, `2026-10-25`).
- Minimum `ship_lag + transit_days` in generator: **`3` days** (`1 + 2`).
- Earliest actual `delivered_date` for any order with `order_date >= 2026-10-10`: **`2026-10-13`**.
- Orders with `order_date >= 2026-10-10` and `delivered_date <= 2026-10-09`: **`0`**.
- **Selected historical reference window:** **`2026-09-04` to `2026-10-09`** (`delivered_date`, inclusive — `3,438` mature eligible delivered items; strictly excludes all anomaly-affected cohorts).

---

## SECTION C: Observation Window

| Parameter | Source | Value |
| --- | --- | --- |
| `data_as_of_date` | `dataset_metadata` | `2026-12-30` |
| `observation_window_days` | `dataset_metadata` | `30` |
| Refresh policy | `config/baseline_config.json` | `recalculate_on_dataset_refresh` |

---

## SECTION D: Platform Baseline

| Metric | Value |
| --- | ---: |
| Historical mature delivered items | `3,438` |
| Completed returns (30d window) | `461` |
| Open return requests (30d window) | `48` |
| Total return initiations (30d window) | `509` |
| **Weighted platform baseline (%)** | **`14.81%`** |
| Sample-size status | `Sufficient Sample` |

---

## SECTION E: Brand-Level Baselines (All 10 Brands)

| brand | business_type | mature_delivered_items | completed_returns_in_window | open_returns_in_window | returned_in_window | baseline_return_rate_pct | diff_from_platform_pp | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Aarambh Apparel | Private Label | 384 | 68 | 8 | 76 | 19.79 | 4.99 | Sufficient Sample |
| SolStride | Wholesale / Retail | 475 | 77 | 8 | 85 | 17.89 | 3.09 | Sufficient Sample |
| KalaWeave | Licensed Brand | 384 | 62 | 2 | 64 | 16.67 | 1.86 | Sufficient Sample |
| SaffronDrape | Licensed Brand | 341 | 46 | 10 | 56 | 16.42 | 1.62 | Sufficient Sample |
| MonsoonCraft | Wholesale / Retail | 316 | 41 | 4 | 45 | 14.24 | -0.56 | Sufficient Sample |
| UrbanPebble | Marketplace | 295 | 38 | 3 | 41 | 13.90 | -0.91 | Sufficient Sample |
| TerraLuxe | Private Label | 234 | 28 | 3 | 31 | 13.25 | -1.56 | Sufficient Sample |
| VerveThread | Marketplace | 390 | 41 | 3 | 44 | 11.28 | -3.52 | Sufficient Sample |
| NorthLoom | Private Label | 343 | 31 | 7 | 38 | 11.08 | -3.73 | Sufficient Sample |
| PulseFit | Marketplace | 276 | 29 | 0 | 29 | 10.51 | -4.30 | Sufficient Sample |

---

## SECTION F: Business-Type Baselines

| business_type | mature_delivered_items | completed_returns_in_window | open_returns_in_window | returned_in_window | baseline_return_rate_pct | diff_from_platform_pp | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Licensed Brand | 725 | 108 | 12 | 120 | 16.55 | 1.75 | Sufficient Sample |
| Wholesale / Retail | 791 | 118 | 12 | 130 | 16.43 | 1.63 | Sufficient Sample |
| Private Label | 961 | 127 | 18 | 145 | 15.09 | 0.28 | Sufficient Sample |
| Marketplace | 961 | 108 | 6 | 114 | 11.86 | -2.94 | Sufficient Sample |

---

## SECTION G: Category Baselines

| category | mature_delivered_items | completed_returns_in_window | open_returns_in_window | returned_in_window | baseline_return_rate_pct | diff_from_platform_pp | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Footwear | 475 | 77 | 8 | 85 | 17.89 | 3.09 | Sufficient Sample |
| Ethnic Wear | 725 | 108 | 12 | 120 | 16.55 | 1.75 | Sufficient Sample |
| Apparel | 727 | 99 | 15 | 114 | 15.68 | 0.88 | Sufficient Sample |
| Outerwear | 316 | 41 | 4 | 45 | 14.24 | -0.56 | Sufficient Sample |
| Kids Wear | 295 | 38 | 3 | 41 | 13.90 | -0.91 | Sufficient Sample |
| Accessories | 234 | 28 | 3 | 31 | 13.25 | -1.56 | Sufficient Sample |
| Activewear | 666 | 70 | 3 | 73 | 10.96 | -3.84 | Sufficient Sample |

---

## SECTION H: SKU Baselines (80 SKUs)

- **Total SKUs:** `80`
- **Sufficient Sample (`>= 30`):** `72` SKUs
- **Insufficient Sample (`< 30`):** **`8` SKUs** *(retained and flagged, never deleted)*

### Top 10 SKUs by Historical Return Rate

| brand | sku | subcategory | mature_delivered_items | returned_in_window | baseline_return_rate_pct | diff_from_platform_pp | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Aarambh Apparel | SKU-AAR-006 | Slim Fit Shirts | 48 | 12 | 25.00 | 10.19 | Sufficient Sample |
| SaffronDrape | SKU-SFD-008 | Straight Kurtis | 37 | 9 | 24.32 | 9.52 | Sufficient Sample |
| KalaWeave | SKU-KLW-007 | Festive Sets | 54 | 13 | 24.07 | 9.27 | Sufficient Sample |
| SolStride | SKU-SLS-005 | Casual Sneakers | 73 | 17 | 23.29 | 8.48 | Sufficient Sample |
| Aarambh Apparel | SKU-AAR-003 | Chino Trousers | 44 | 10 | 22.73 | 7.92 | Sufficient Sample |
| SolStride | SKU-SLS-003 | Comfort Sandals | 53 | 12 | 22.64 | 7.84 | Sufficient Sample |
| Aarambh Apparel | SKU-AAR-008 | Chino Trousers | 45 | 10 | 22.22 | 7.42 | Sufficient Sample |
| Aarambh Apparel | SKU-AAR-004 | Chino Trousers | 46 | 10 | 21.74 | 6.93 | Sufficient Sample |
| MonsoonCraft | SKU-MNC-003 | Light Jackets | 28 | 6 | 21.43 | 6.62 | Insufficient Sample |
| SaffronDrape | SKU-SFD-001 | Printed Sarees | 39 | 8 | 20.51 | 5.71 | Sufficient Sample |

### Insufficient-Sample SKUs (`< 30` mature delivered items)

| brand | sku | subcategory | mature_delivered_items | returned_in_window | baseline_return_rate_pct | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- |
| MonsoonCraft | SKU-MNC-003 | Light Jackets | 28 | 6 | 21.43 | Insufficient Sample |
| TerraLuxe | SKU-TRL-001 | Tote Bags | 28 | 5 | 17.86 | Insufficient Sample |
| TerraLuxe | SKU-TRL-002 | Tote Bags | 28 | 4 | 14.29 | Insufficient Sample |
| TerraLuxe | SKU-TRL-007 | Crossbody Bags | 29 | 4 | 13.79 | Insufficient Sample |
| PulseFit | SKU-PLF-008 | Gym Tanks | 26 | 3 | 11.54 | Insufficient Sample |
| UrbanPebble | SKU-UPB-006 | Graphic Tees | 26 | 3 | 11.54 | Insufficient Sample |
| TerraLuxe | SKU-TRL-005 | Tote Bags | 27 | 3 | 11.11 | Insufficient Sample |
| TerraLuxe | SKU-TRL-006 | Tote Bags | 29 | 2 | 6.90 | Insufficient Sample |

---

## SECTION I: Peer-Group Benchmarks (Target Brand Excluded)

| brand | business_type | brand_delivered_items | brand_returned_in_window | brand_baseline_rate_pct | peer_delivered_items | peer_returned_in_window | peer_group_baseline_pct | diff_vs_peer_pp | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| KalaWeave | Licensed Brand | 384 | 64 | 16.67 | 341 | 56 | 16.42 | 0.24 | Sufficient Sample |
| SaffronDrape | Licensed Brand | 341 | 56 | 16.42 | 384 | 64 | 16.67 | -0.24 | Sufficient Sample |
| PulseFit | Marketplace | 276 | 29 | 10.51 | 685 | 85 | 12.41 | -1.90 | Sufficient Sample |
| UrbanPebble | Marketplace | 295 | 41 | 13.90 | 666 | 73 | 10.96 | 2.94 | Sufficient Sample |
| VerveThread | Marketplace | 390 | 44 | 11.28 | 571 | 70 | 12.26 | -0.98 | Sufficient Sample |
| Aarambh Apparel | Private Label | 384 | 76 | 19.79 | 577 | 69 | 11.96 | 7.83 | Sufficient Sample |
| NorthLoom | Private Label | 343 | 38 | 11.08 | 618 | 107 | 17.31 | -6.24 | Sufficient Sample |
| TerraLuxe | Private Label | 234 | 31 | 13.25 | 727 | 114 | 15.68 | -2.43 | Sufficient Sample |
| MonsoonCraft | Wholesale / Retail | 316 | 45 | 14.24 | 475 | 85 | 17.89 | -3.65 | Sufficient Sample |
| SolStride | Wholesale / Retail | 475 | 85 | 17.89 | 316 | 45 | 14.24 | 3.65 | Sufficient Sample |

---

## SECTION J: Weekly Historical Trends (by `delivered_date` Cohort)

| week_start_date | week_end_date | days_in_baseline_window | is_partial_week | mature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | weekly_cohort_return_rate_pct | sample_size_status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-08-31 | 2026-09-06 | 3 | True | 98 | 21 | 21 | 0 | 21.43 | Sufficient Sample |
| 2026-09-07 | 2026-09-13 | 7 | False | 723 | 105 | 96 | 9 | 14.52 | Sufficient Sample |
| 2026-09-14 | 2026-09-20 | 7 | False | 638 | 89 | 80 | 9 | 13.95 | Sufficient Sample |
| 2026-09-21 | 2026-09-27 | 7 | False | 749 | 106 | 94 | 12 | 14.15 | Sufficient Sample |
| 2026-09-28 | 2026-10-04 | 7 | False | 694 | 118 | 106 | 12 | 17.00 | Sufficient Sample |
| 2026-10-05 | 2026-10-11 | 5 | True | 536 | 70 | 64 | 6 | 13.06 | Sufficient Sample |

*(Partial weeks at the boundaries of the `2026-09-04` to `2026-10-09` window are explicitly flagged `is_partial_week = True`. These are cohort return rates, not daily/weekly return-initiation activity.)*

---

## SECTION K: Post-Baseline Comparisons (`delivered_date > 2026-10-09`, Mature Only)

*(Strictly descriptive — no anomaly verdicts, watchlists, or priority labels are assigned in Phase 07.)*

### Platform

| segment_key | baseline_delivered_items | baseline_returned_in_window | baseline_return_rate_pct | post_delivered_items | post_returned_in_window | post_return_rate_pct | diff_pp | relative_change_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL_PLATFORM | 3438 | 509 | 14.81 | 5070 | 840 | 16.57 | 1.76 | 11.91 |

### Brands

| segment_key | parent_group | baseline_delivered_items | baseline_return_rate_pct | post_delivered_items | post_return_rate_pct | diff_pp | relative_change_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VerveThread | Marketplace | 390 | 11.28 | 538 | 20.26 | 8.98 | 79.58 |
| NorthLoom | Private Label | 343 | 11.08 | 501 | 15.37 | 4.29 | 38.73 |
| PulseFit | Marketplace | 276 | 10.51 | 421 | 14.49 | 3.98 | 37.90 |
| SolStride | Wholesale / Retail | 475 | 17.89 | 754 | 20.16 | 2.26 | 12.65 |
| KalaWeave | Licensed Brand | 384 | 16.67 | 572 | 18.18 | 1.52 | 9.09 |
| MonsoonCraft | Wholesale / Retail | 316 | 14.24 | 420 | 14.29 | 0.05 | 0.32 |
| Aarambh Apparel | Private Label | 384 | 19.79 | 566 | 19.26 | -0.53 | -2.70 |
| UrbanPebble | Marketplace | 295 | 13.90 | 418 | 12.68 | -1.22 | -8.77 |
| SaffronDrape | Licensed Brand | 341 | 16.42 | 502 | 14.94 | -1.48 | -9.02 |
| TerraLuxe | Private Label | 234 | 13.25 | 378 | 10.58 | -2.67 | -20.12 |

### Business Types

| segment_key | baseline_delivered_items | baseline_return_rate_pct | post_delivered_items | post_return_rate_pct | diff_pp | relative_change_pct |
| --- | --- | --- | --- | --- | --- | --- |
| Marketplace | 961 | 11.86 | 1377 | 16.19 | 4.33 | 36.52 |
| Wholesale / Retail | 791 | 16.43 | 1174 | 18.06 | 1.62 | 9.88 |
| Private Label | 961 | 15.09 | 1445 | 15.64 | 0.55 | 3.66 |
| Licensed Brand | 725 | 16.55 | 1074 | 16.67 | 0.11 | 0.69 |

### Top 10 Sufficient-Sample SKUs by Descriptive Change (pp)

| segment_key | parent_group | baseline_delivered_items | baseline_return_rate_pct | post_delivered_items | post_return_rate_pct | diff_pp | relative_change_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SKU-KLW-001 | KalaWeave | 50 | 12.00 | 72 | 31.94 | 19.94 | 166.20 |
| SKU-VRT-003 | VerveThread | 45 | 11.11 | 55 | 30.91 | 19.80 | 178.18 |
| SKU-KLW-002 | KalaWeave | 56 | 14.29 | 79 | 31.65 | 17.36 | 121.52 |
| SKU-VRT-004 | VerveThread | 46 | 4.35 | 78 | 19.23 | 14.88 | 342.31 |
| SKU-AAR-003 | Aarambh Apparel | 44 | 22.73 | 76 | 36.84 | 14.11 | 62.11 |
| SKU-AAR-001 | Aarambh Apparel | 47 | 14.89 | 56 | 28.57 | 13.68 | 91.84 |
| SKU-SLS-004 | SolStride | 66 | 10.61 | 104 | 24.04 | 13.43 | 126.65 |
| SKU-SFD-007 | SaffronDrape | 41 | 4.88 | 68 | 17.65 | 12.77 | 261.76 |
| SKU-PLF-004 | PulseFit | 38 | 2.63 | 40 | 15.00 | 12.37 | 470.00 |
| SKU-AAR-002 | Aarambh Apparel | 54 | 20.37 | 80 | 32.50 | 12.13 | 59.55 |

---

## SECTION L: Sample-Size Assessment

- **Platform:** `Sufficient Sample` (`3,438` items)
- **Brands (10):** `10/10` sufficient (min `234`, max `475`)
- **Business types (4):** `4/4` sufficient
- **Categories (7):** `7/7` sufficient
- **Peer groups (10):** `10/10` sufficient
- **SKUs (80):** `72/80` sufficient; **`8`** insufficient (min `26`, max `73`)
- **Weekly cohorts (`6`):** `6/6` sufficient; `2` partial boundary weeks

---

## SECTION M: Limitations

1. **Short synthetic history:** 36 calendar days (`2026-09-04` to `2026-10-09`) do not capture multi-seasonality or major festive peaks.
2. **Illustrative sample threshold:** `minimum_sample_size = 30` is a project convention, not a universal statistical standard or actual Myntra threshold.
3. **SKU sparsity:** `8` of `80` SKUs fall below 30 historical mature deliveries and should not be interpreted as statistically reliable standalone baselines.
4. **No statistical significance testing yet:** Descriptive `diff_pp` and `relative_change_pct` values do not imply statistical anomaly verdicts (Phase 08).

---

## SECTION N: Validation Results

| # | Validation Check | Result | Details |
| ---: | --- | --- | --- |
| 1 | Historical cohort contains only eligible Mature delivered items | PASS | `rows=3438` |
| 2 | Baseline excludes orders dated >= 2026-10-10 | PASS | `max_order_date=2026-10-06, max_delivered_date=2026-10-09` |
| 3 | Completed + open returns equal total in-window returns | PASS | `461 + 48 == 509` |
| 4 | Brand totals reconcile with platform baseline | PASS | `delivered=3438, returned=509` |
| 5 | Business-type totals reconcile with platform baseline | PASS | `delivered=3438, returned=509` |
| 6 | Category totals reconcile with platform baseline | PASS | `delivered=3438, returned=509` |
| 7 | SKU totals reconcile with platform baseline | PASS | `skus=80, delivered=3438` |
| 8 | Peer-group benchmarks exclude target brand | PASS | `brands_checked=10` |
| 9 | Weekly baseline totals reconcile with platform baseline | PASS | `weeks=6, delivered=3438` |
| 10 | Baseline + post-baseline mature delivered reconcile with total mature | PASS | `3438 + 5070 == 8508` |
| 11 | Insufficient-sample SKUs retained and flagged | PASS | `insufficient_skus=8/80` |

### Automated Tests (`tests/test_baseline.py`)

Executed via `.\.venv\Scripts\pytest.exe -v`:

| Suite | Executed | Passed | Failed | Runtime |
| --- | ---: | ---: | ---: | --- |
| `tests/test_baseline.py` (Phase 07) | 13 | 13 | 0 | — |
| `tests/test_metrics.py` (regression) | 28 | 28 | 0 | — |
| `tests/test_sql_analytics.py` (regression) | 20 | 20 | 0 | — |
| `tests/test_database.py` (regression) | 14 | 14 | 0 | — |
| `tests/test_clean_data.py` (regression) | 13 | 13 | 0 | — |
| **Total** | **88** | **88** | **0** | `4.04s` |
