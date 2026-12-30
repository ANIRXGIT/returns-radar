# Returns Radar — Root Cause Analysis & Business Recommendations Report

**Phase:** 09 — Root Cause Analysis and Business Recommendations  
**Config:** `config/root_cause_config.json` (zero hardcoded entity/scenario names)  
**Engine:** `src/root_cause_analysis.py`  
**Outputs:** `data/processed/root_cause_findings.csv`, `data/processed/root_cause_contributors.csv`, `data/processed/root_cause_evidence.csv`, `data/processed/business_recommendations.csv`

> **Synthetic Data & Causality Disclaimer:** All results come from **synthetic, anonymised e-commerce data** and do **not** represent actual Myntra data. Correlations, dominant return reasons, and probable operational explanations are **not confirmed root causes** (`confirmed_root_cause = Unverified` pending independent operational investigation).

---

## A. Executive Summary

- **Canonical business issues investigated:** **`124`** (`27` priority-flagged + `97` signal-only; `33` duplicate `sku`/`brand_sku` alerts consolidated while preserving all original `anomaly_id`s).
- **Evidence-linked recommendations generated:** **`89`** (functional owners only — zero invented employee names, zero punitive customer or COD restrictions).
- **Monitoring window:** `delivered_date > 2026-10-09` (`5,070` mature delivered items vs `3,438` historical baseline items; `observation_window_days = 30` from `dataset_metadata`).

---

## B. Methodology

- **Generic ingestion:** Consumes both priority-flagged Phase 08 anomalies (`Critical`, `High Priority`, `Watchlist`) and method signal-only findings without altering Phase 08 thresholds.
- **Physical-grain consolidation:** Deduplicates `sku` + `brand_sku` into `sku_canonical` while preserving all original `anomaly_id`s, dimensions, and detection methods.
- **Excess returns:** `expected = curr_delivered_n1 × benchmark_rate`, `excess = actual - expected`, `positive_excess = max(0, excess)`. Overlapping dimensions (`brand`, `sku`, `warehouse`, `city`) are **never summed together**.
- **Original-reason preservation:** Evaluates `return_reason` (6 categories), `return_reason_original` (separating `Late Delivery / Logistics` from `Changed Mind` inside `Other`), and `return_subreason`.

---

## C. Investigated Anomalies & D. Consolidated Business Issues

- Total Phase 08 priority-flagged rows consolidated: `32` → **`27`** canonical priority-flagged issues.
- Total signal-only rows consolidated: `125` → **`97`** canonical signal-only issues.

### Top 15 Canonical Issues Ranked by Positive Excess Returns

| issue_id | issue_type | priority | canonical_dimension | canonical_segment | curr_delivered_n1 | curr_returned_x1 | expected_returns | excess_returns | diff_pp | top_original_reason | evidence_strength |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ISSUE-0006 | priority_flagged | High Priority | category | Activewear | 959 | 170 | 105.11 | 64.89 | 6.77 | Product Quality Issue | Strong Supporting Evidence |
| ISSUE-0027 | priority_flagged | Watchlist | business_type | Marketplace | 1377 | 223 | 163.31 | 59.69 | 4.33 | Product Quality Issue | Moderate Supporting Evidence |
| ISSUE-0007 | priority_flagged | High Priority | warehouse | WH-BLR-02 | 914 | 174 | 119.55 | 54.45 | 5.96 | Product Quality Issue | Moderate Supporting Evidence |
| ISSUE-0005 | priority_flagged | High Priority | brand | VerveThread | 538 | 109 | 60.69 | 48.31 | 8.98 | Product Quality Issue | Strong Supporting Evidence |
| ISSUE-0001 | priority_flagged | Critical | brand_warehouse | VerveThread \| WH-BLR-02 | 284 | 76 | 37.15 | 38.85 | 13.68 | Product Quality Issue | Strong Supporting Evidence |
| ISSUE-0002 | priority_flagged | Critical | brand_warehouse | SolStride \| WH-DEL-01 | 285 | 77 | 46.34 | 30.66 | 10.76 | Late Delivery / Logistics | Strong Supporting Evidence |
| ISSUE-0004 | priority_flagged | High Priority | brand_city | SolStride \| Lucknow | 141 | 48 | 24.22 | 23.78 | 16.86 | Damaged Product | Strong Supporting Evidence |
| ISSUE-0025 | priority_flagged | Watchlist | city | Ahmedabad | 309 | 59 | 36.89 | 22.11 | 7.15 | Size / Fit Issue | Moderate Supporting Evidence |
| ISSUE-0087 | signal_only | Normal | city | Lucknow | 427 | 95 | 73.36 | 21.64 | 5.07 | Damaged Product | Moderate Supporting Evidence |
| ISSUE-0095 | signal_only | Normal | brand | NorthLoom | 501 | 77 | 55.51 | 21.49 | 4.29 | Size / Fit Issue | Moderate Supporting Evidence |
| ISSUE-0089 | signal_only | Normal | city | Chennai | 415 | 84 | 63.37 | 20.63 | 4.97 | Size / Fit Issue | Moderate Supporting Evidence |
| ISSUE-0003 | priority_flagged | High Priority | brand_city | SolStride \| Jaipur | 96 | 32 | 14.97 | 17.03 | 17.74 | Late Delivery / Logistics | Strong Supporting Evidence |
| ISSUE-0100 | signal_only | Normal | brand | PulseFit | 421 | 61 | 44.25 | 16.75 | 3.98 | Size / Fit Issue | Moderate Supporting Evidence |
| ISSUE-0022 | priority_flagged | Watchlist | pincode | 226010 | 159 | 29 | 14.45 | 14.55 | 9.15 | Size / Fit Issue | Moderate Supporting Evidence |
| ISSUE-0009 | priority_flagged | Watchlist | sku_canonical | KalaWeave \| SKU-KLW-001 | 72 | 23 | 8.64 | 14.36 | 19.94 | Image / Description Mismatch | Strong Supporting Evidence |

*(Note: Individual issues span overlapping dimensions; do NOT sum `excess_returns` across rows.)*

### Notable Signal-Only SKU Findings (Retained Without Upgrading Priority)

| issue_id | canonical_segment | hist_delivered_n0 | hist_return_rate_pct | curr_delivered_n1 | curr_return_rate_pct | excess_returns | z_score | top_original_reason | supplemental_note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ISSUE-0028 | Aarambh Apparel \| SKU-AAR-003 | 44 | 22.73 | 76 | 36.84 | 10.73 | 1.60 | Size / Fit Issue | Supplemental Apparel category baseline: 15.68% (n0=727), z_vs_category=4.6. |
| ISSUE-0033 | Aarambh Apparel \| SKU-AAR-002 | 54 | 20.37 | 80 | 32.50 | 9.70 | 1.54 | Size / Fit Issue | Supplemental Apparel category baseline: 15.68% (n0=727), z_vs_category=3.77. |
| ISSUE-0031 | SaffronDrape \| SKU-SFD-007 | 41 | 4.88 | 68 | 17.65 | 8.68 | 1.93 | Image / Description Mismatch | Supplemental Ethnic Wear category baseline: 16.55% (n0=725), z_vs_category=0.23. |
| ISSUE-0037 | VerveThread \| SKU-VRT-005 | 44 | 11.36 | 71 | 22.54 | 7.93 | 1.51 | Product Quality Issue | Supplemental Activewear category baseline: 10.96% (n0=666), z_vs_category=2.85. |
| ISSUE-0056 | SolStride \| SKU-SLS-008 | 50 | 14.00 | 101 | 21.78 | 7.86 | 1.14 | Damaged Product | Supplemental Footwear category baseline: 17.89% (n0=475), z_vs_category=0.91. |
| ISSUE-0036 | VerveThread \| SKU-VRT-001 | 55 | 18.18 | 67 | 29.85 | 7.82 | 1.49 | Product Quality Issue | Supplemental Activewear category baseline: 10.96% (n0=666), z_vs_category=4.43. |
| ISSUE-0029 | Aarambh Apparel \| SKU-AAR-001 | 47 | 14.89 | 56 | 28.57 | 7.66 | 1.66 | Size / Fit Issue | Supplemental Apparel category baseline: 15.68% (n0=727), z_vs_category=2.5. |
| ISSUE-0053 | SolStride \| SKU-SLS-006 | 53 | 15.09 | 85 | 23.53 | 7.17 | 1.20 | Damaged Product | Supplemental Footwear category baseline: 17.89% (n0=475), z_vs_category=1.23. |
| ISSUE-0049 | PulseFit \| SKU-PLF-002 | 38 | 13.16 | 72 | 22.22 | 6.52 | 1.15 | Size / Fit Issue | Supplemental Activewear category baseline: 10.96% (n0=666), z_vs_category=2.79. |
| ISSUE-0042 | SaffronDrape \| SKU-SFD-005 | 47 | 17.02 | 58 | 27.59 | 6.13 | 1.28 | Changed Mind | Supplemental Ethnic Wear category baseline: 16.55% (n0=725), z_vs_category=2.13. |

---

## E. SKU-Level Analysis (Monitoring Period vs Historical Baseline — Top 10 by Excess Returns)

| contributor_key | brand | style_id | hist_delivered_n0 | benchmark_rate_pct | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | expected_returns | positive_excess_returns | share_of_positive_excess_pct | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SKU-KLW-001 | KalaWeave | STY-009 | 50 | 12.00 | 72 | 23 | 31.94 | 8.64 | 14.36 | 6.67 | Image / Description Mismatch |
| SKU-SLS-004 | SolStride | STY-014 | 66 | 10.61 | 104 | 25 | 24.04 | 11.03 | 13.97 | 6.49 | Damaged Product |
| SKU-KLW-002 | KalaWeave | STY-009 | 56 | 14.29 | 79 | 25 | 31.65 | 11.29 | 13.71 | 6.37 | Image / Description Mismatch |
| SKU-VRT-004 | VerveThread | STY-006 | 46 | 4.35 | 78 | 15 | 19.23 | 3.39 | 11.61 | 5.39 | Product Quality Issue |
| SKU-VRT-003 | VerveThread | STY-006 | 45 | 11.11 | 55 | 17 | 30.91 | 6.11 | 10.89 | 5.06 | Product Quality Issue |
| SKU-AAR-003 | Aarambh Apparel | STY-002 | 44 | 22.73 | 76 | 28 | 36.84 | 17.27 | 10.73 | 4.99 | Size / Fit Issue |
| SKU-AAR-002 | Aarambh Apparel | STY-001 | 54 | 20.37 | 80 | 26 | 32.50 | 16.30 | 9.70 | 4.51 | Size / Fit Issue |
| SKU-SFD-007 | SaffronDrape | STY-024 | 41 | 4.88 | 68 | 12 | 17.65 | 3.32 | 8.68 | 4.03 | Image / Description Mismatch |
| SKU-VRT-005 | VerveThread | STY-007 | 44 | 11.36 | 71 | 16 | 22.54 | 8.07 | 7.93 | 3.68 | Product Quality Issue |
| SKU-SLS-008 | SolStride | STY-016 | 50 | 14.00 | 101 | 22 | 21.78 | 14.14 | 7.86 | 3.65 | Damaged Product |

---

## F. Style-Level Analysis (Top 10 by Positive Excess Returns)

| contributor_key | sku_count | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | expected_returns | positive_excess_returns | share_of_positive_excess_pct | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STY-009 | 2 | 151 | 48 | 31.79 | 19.94 | 28.06 | 15.91 | Image / Description Mismatch |
| STY-006 | 2 | 133 | 32 | 24.06 | 10.23 | 21.77 | 12.34 | Product Quality Issue |
| STY-001 | 2 | 136 | 42 | 30.88 | 24.24 | 17.76 | 10.07 | Size / Fit Issue |
| STY-007 | 2 | 136 | 26 | 19.12 | 13.91 | 12.09 | 6.85 | Product Quality Issue |
| STY-037 | 2 | 123 | 23 | 18.70 | 12.66 | 10.34 | 5.86 | Size / Fit Issue |
| STY-008 | 2 | 132 | 21 | 15.91 | 12.64 | 8.36 | 4.74 | Product Quality Issue |
| STY-014 | 2 | 199 | 40 | 20.10 | 31.77 | 8.23 | 4.67 | Damaged Product |
| STY-005 | 2 | 137 | 30 | 21.90 | 22.25 | 7.75 | 4.39 | Product Quality Issue |
| STY-020 | 2 | 112 | 21 | 18.75 | 13.69 | 7.31 | 4.14 | Size / Fit Issue |
| STY-017 | 2 | 123 | 20 | 16.26 | 13.98 | 6.02 | 3.41 | Changed Mind |

---

## G. Size-Level Analysis (Top 10 by Positive Excess Returns)

| contributor_key | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | positive_excess_returns | size_fit_reason_share_pct | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- |
| XS | 219 | 49 | 22.37 | 25.13 | 22.45 | Product Quality Issue |
| XXL | 391 | 84 | 21.48 | 21.80 | 44.05 | Size / Fit Issue |
| XL | 696 | 108 | 15.52 | 14.82 | 31.48 | Size / Fit Issue |
| M | 698 | 113 | 16.19 | 13.29 | 33.63 | Size / Fit Issue |
| UK6 | 113 | 29 | 25.66 | 12.05 | 13.79 | Damaged Product |
| S | 683 | 119 | 17.42 | 10.31 | 31.93 | Size / Fit Issue |
| UK11 | 117 | 27 | 23.08 | 9.00 | 29.63 | Size / Fit Issue |
| UK10 | 139 | 29 | 20.86 | 4.37 | 20.69 | Late Delivery / Logistics |
| UK7 | 119 | 22 | 18.49 | 4.31 | 13.64 | Late Delivery / Logistics |
| L | 728 | 107 | 14.70 | 1.93 | 35.51 | Size / Fit Issue |

---

## H. Return Reason Analysis (Standardised, Original & Subreasons — Monitoring Period)

### Standardised 6 Categories

| return_reason | returned_count | completed_returns | open_returns | share_pct |
| --- | --- | --- | --- | --- |
| Size/Fit | 259 | 224 | 35 | 30.83 |
| Other | 221 | 201 | 20 | 26.31 |
| Product Quality | 144 | 124 | 20 | 17.14 |
| Image Mismatch | 116 | 98 | 18 | 13.81 |
| Damaged Product | 76 | 66 | 10 | 9.05 |
| Wrong Product Delivered | 24 | 17 | 7 | 2.86 |

### Original Unmapped Categories (Surfacing `Late Delivery / Logistics` vs `Changed Mind`)

| return_reason_original | standardised_reason | returned_count | completed_returns | open_returns | share_pct |
| --- | --- | --- | --- | --- | --- |
| Size / Fit Issue | Size/Fit | 259 | 224 | 35 | 30.83 |
| Product Quality Issue | Product Quality | 144 | 124 | 20 | 17.14 |
| Changed Mind | Other | 140 | 130 | 10 | 16.67 |
| Image / Description Mismatch | Image Mismatch | 116 | 98 | 18 | 13.81 |
| Late Delivery / Logistics | Other | 81 | 71 | 10 | 9.64 |
| Damaged Product | Damaged Product | 76 | 66 | 10 | 9.05 |
| Wrong Product Delivered | Wrong Product Delivered | 24 | 17 | 7 | 2.86 |

### Top 10 Detailed Subreasons

| return_reason_original | return_subreason | returned_count | completed_returns | open_returns | share_pct |
| --- | --- | --- | --- | --- | --- |
| Size / Fit Issue | Too Small | 88 | 82 | 6 | 10.48 |
| Product Quality Issue | Stitching / Seam Failure | 72 | 59 | 13 | 8.57 |
| Size / Fit Issue | Inconsistent Size Chart | 62 | 52 | 10 | 7.38 |
| Changed Mind | No Longer Needed | 58 | 54 | 4 | 6.90 |
| Size / Fit Issue | Too Large | 57 | 50 | 7 | 6.79 |
| Changed Mind | Ordered Multiple Options | 54 | 50 | 4 | 6.43 |
| Size / Fit Issue | Poor Length / Proportion | 52 | 40 | 12 | 6.19 |
| Product Quality Issue | Fabric / Material Defect | 50 | 44 | 6 | 5.95 |
| Image / Description Mismatch | Color Different from Photo | 49 | 45 | 4 | 5.83 |
| Image / Description Mismatch | Fabric Appearance Mismatch | 44 | 33 | 11 | 5.24 |

---

## I. Geographic Analysis (Monitoring Period — Cities & Top Pincodes)

### Cities (12)

| contributor_key | hist_delivered_n0 | benchmark_rate_pct | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | positive_excess_returns | share_of_positive_excess_pct | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ahmedabad | 201 | 11.94 | 309 | 59 | 19.09 | 22.10 | 18.03 | Size / Fit Issue |
| Lucknow | 262 | 17.18 | 427 | 95 | 22.25 | 21.66 | 17.67 | Damaged Product |
| Chennai | 262 | 15.27 | 415 | 84 | 20.24 | 20.64 | 16.84 | Size / Fit Issue |
| Bengaluru | 427 | 14.52 | 591 | 102 | 17.26 | 16.19 | 13.21 | Size / Fit Issue |
| Kochi | 168 | 10.12 | 213 | 34 | 15.96 | 12.45 | 10.16 | Size / Fit Issue |
| Jaipur | 295 | 15.59 | 365 | 69 | 18.90 | 12.08 | 9.86 | Size / Fit Issue |
| Mumbai | 476 | 13.24 | 718 | 104 | 14.48 | 8.97 | 7.32 | Size / Fit Issue |
| Hyderabad | 293 | 14.33 | 447 | 70 | 15.66 | 5.92 | 4.83 | Size / Fit Issue |
| Kolkata | 228 | 14.04 | 338 | 50 | 14.79 | 2.56 | 2.09 | Size / Fit Issue |
| Delhi | 406 | 17.73 | 609 | 81 | 13.30 | 0.00 | 0.00 | Size / Fit Issue |
| Pune | 277 | 15.52 | 424 | 60 | 14.15 | 0.00 | 0.00 | Size / Fit Issue |
| Guwahati | 143 | 16.08 | 214 | 32 | 14.95 | 0.00 | 0.00 | Size / Fit Issue |

### Top 10 Pincodes by Positive Excess Returns

| contributor_key | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | positive_excess_returns | dominant_original_reason |
| --- | --- | --- | --- | --- | --- |
| 226010 | 159 | 29 | 18.24 | 14.55 | Size / Fit Issue |
| 600097 | 124 | 31 | 25.00 | 12.40 | Size / Fit Issue |
| 682016 | 79 | 16 | 20.25 | 11.35 | Size / Fit Issue |
| 380001 | 89 | 24 | 26.97 | 10.65 | Product Quality Issue |
| 302021 | 123 | 27 | 21.95 | 10.50 | Late Delivery / Logistics |
| 380009 | 100 | 18 | 18.00 | 9.67 | Size / Fit Issue |
| 302015 | 129 | 26 | 20.16 | 8.47 | Size / Fit Issue |
| 600001 | 132 | 27 | 20.45 | 7.68 | Size / Fit Issue |
| 560102 | 181 | 33 | 18.23 | 7.66 | Changed Mind |
| 682030 | 69 | 14 | 20.29 | 7.49 | Changed Mind |

---

## J. Warehouse Analysis (Monitoring Period — No Unverified Supplier Claims)

| contributor_key | hist_delivered_n0 | benchmark_rate_pct | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | positive_excess_returns | quality_returns | damaged_returns | wrong_product_returns | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WH-BLR-02 | 642 | 13.08 | 914 | 174 | 19.04 | 54.41 | 59 | 6 | 4 | Product Quality Issue |
| WH-MUM-01 | 844 | 13.86 | 1261 | 200 | 15.86 | 25.19 | 28 | 13 | 6 | Size / Fit Issue |
| WH-DEL-01 | 855 | 16.26 | 1258 | 213 | 16.93 | 8.48 | 26 | 35 | 5 | Size / Fit Issue |
| WH-BLR-01 | 665 | 15.34 | 1001 | 155 | 15.48 | 1.46 | 19 | 16 | 7 | Size / Fit Issue |
| WH-KOL-01 | 432 | 15.51 | 636 | 98 | 15.41 | 0.00 | 12 | 6 | 2 | Size / Fit Issue |

---

## K. Customer Analysis (Anonymised Segments Only — No Fraud Labels)

| dimension | contributor_key | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | benchmark_rate_pct | excess_returns | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| customer_cohort | Repeat | 3764 | 622 | 16.52 | 14.93 | 59.86 | Size / Fit Issue |
| customer_cohort | New | 1306 | 218 | 16.69 | 14.40 | 29.87 | Size / Fit Issue |
| customer_return_band | Low | 3059 | 455 | 14.87 | 13.01 | 57.03 | Size / Fit Issue |
| customer_return_band | Medium | 1527 | 271 | 17.75 | 15.34 | 36.75 | Size / Fit Issue |
| customer_return_band | High | 484 | 114 | 23.55 | 24.18 | -3.03 | Size / Fit Issue |

---

## L. Payment Mode Analysis (Descriptive — No Causal Claim or COD Restriction)

| contributor_key | hist_delivered_n0 | benchmark_rate_pct | curr_delivered_n1 | curr_returned_x1 | curr_return_rate_pct | excess_returns | diff_pp | dominant_original_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Prepaid | 2228 | 13.82 | 3311 | 556 | 16.79 | 98.29 | 2.97 | Size / Fit Issue |
| COD | 1210 | 16.61 | 1759 | 284 | 16.15 | -8.20 | -0.47 | Size / Fit Issue |

---

## M. Excess Return Contribution

Shares (`share_of_positive_excess_pct`) are calculated strictly **within each non-overlapping dimension partition** (`sku`, `style`, `size`, `city`, `pincode`, `warehouse`, `customer_cohort`, `customer_return_band`, `payment_mode`). Cross-dimension sums are intentionally prohibited to avoid double-counting identical physical returns.

---

## N. Probable Root Causes (Priority-Flagged Issues — Top 15)

| issue_id | priority | canonical_segment | concentration_pattern | top_original_reason | probable_driver | evidence_strength | confirmed_root_cause |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ISSUE-0001 | Critical | VerveThread \| WH-BLR-02 | SKU-concentrated (SKU-VRT-001) | Product Quality Issue | Product Quality / Defect Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0002 | Critical | SolStride \| WH-DEL-01 | Size-concentrated (UK7) | Late Delivery / Logistics | Logistics / Transit Delay Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0003 | High Priority | SolStride \| Jaipur | City-concentrated (Jaipur) | Late Delivery / Logistics | Logistics / Transit Delay Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0004 | High Priority | SolStride \| Lucknow | City-concentrated (Lucknow) | Damaged Product | Packaging / Transit Damage Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0005 | High Priority | VerveThread | Warehouse-concentrated (WH-BLR-02) | Product Quality Issue | Product Quality / Defect Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0006 | High Priority | Activewear | Warehouse-concentrated (WH-BLR-02) | Product Quality Issue | Product Quality / Defect Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0007 | High Priority | WH-BLR-02 | SKU-concentrated (SKU-VRT-001) | Product Quality Issue | Product Quality / Defect Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0008 | Watchlist | SolStride \| 226010 | Single-segment | Damaged Product | Packaging / Transit Damage Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0009 | Watchlist | KalaWeave \| SKU-KLW-001 | Single-segment | Image / Description Mismatch | Catalogue Representation Mismatch Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0010 | Watchlist | VerveThread \| SKU-VRT-003 | Single-segment | Product Quality Issue | Product Quality / Defect Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0011 | Watchlist | VerveThread \| Hyderabad | City-concentrated (Hyderabad) | Product Quality Issue | Product Quality / Defect Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0012 | Watchlist | SolStride \| 302015 | Single-segment | Damaged Product | Packaging / Transit Damage Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0013 | Watchlist | SolStride \| 302021 | Single-segment | Late Delivery / Logistics | Logistics / Transit Delay Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0014 | Watchlist | Aarambh Apparel \| Ahmedabad | Single-segment | Size / Fit Issue | Sizing / Fit Discrepancy Pattern | Moderate Supporting Evidence | Unverified (requires independent operational evidence) |
| ISSUE-0015 | Watchlist | KalaWeave \| SKU-KLW-002 | Single-segment | Image / Description Mismatch | Catalogue Representation Mismatch Pattern | Strong Supporting Evidence | Unverified (requires independent operational evidence) |

---

## O. Business Recommendations (Top 20 Evidence-Linked Actions)

| recommendation_id | issue_id | priority | evidence_strength | segment | recommended_action | functional_owner |
| --- | --- | --- | --- | --- | --- | --- |
| REC-0001 | ISSUE-0001 | Critical | Strong Supporting Evidence | VerveThread \| WH-BLR-02 | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Warehouse Operations |
| REC-0002 | ISSUE-0002 | Critical | Strong Supporting Evidence | SolStride \| WH-DEL-01 | Review affected delivery lanes and courier escalation procedures; examine delayed-delivery patterns. | Logistics Operations |
| REC-0003 | ISSUE-0003 | High Priority | Strong Supporting Evidence | SolStride \| Jaipur | Review affected delivery lanes and courier escalation procedures; examine delayed-delivery patterns. | Logistics Operations |
| REC-0004 | ISSUE-0004 | High Priority | Strong Supporting Evidence | SolStride \| Lucknow | Upgrade packaging integrity and inspect handling checkpoints along the fulfillment and delivery chain. | Logistics Operations |
| REC-0005 | ISSUE-0005 | High Priority | Strong Supporting Evidence | VerveThread | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0006 | ISSUE-0006 | High Priority | Strong Supporting Evidence | Activewear | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0007 | ISSUE-0007 | High Priority | Moderate Supporting Evidence | WH-BLR-02 | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Warehouse Operations |
| REC-0008 | ISSUE-0008 | Watchlist | Moderate Supporting Evidence | SolStride \| 226010 | Upgrade packaging integrity and inspect handling checkpoints along the fulfillment and delivery chain. | Logistics Operations |
| REC-0009 | ISSUE-0009 | Watchlist | Strong Supporting Evidence | KalaWeave \| SKU-KLW-001 | Update misleading catalogue photos and descriptions so online listings accurately reflect delivered items. | Catalogue Operations |
| REC-0010 | ISSUE-0010 | Watchlist | Strong Supporting Evidence | VerveThread \| SKU-VRT-003 | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0011 | ISSUE-0011 | Watchlist | Moderate Supporting Evidence | VerveThread \| Hyderabad | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0012 | ISSUE-0012 | Watchlist | Moderate Supporting Evidence | SolStride \| 302015 | Upgrade packaging integrity and inspect handling checkpoints along the fulfillment and delivery chain. | Logistics Operations |
| REC-0013 | ISSUE-0013 | Watchlist | Moderate Supporting Evidence | SolStride \| 302021 | Review affected delivery lanes and courier escalation procedures; examine delayed-delivery patterns. | Logistics Operations |
| REC-0014 | ISSUE-0014 | Watchlist | Moderate Supporting Evidence | Aarambh Apparel \| Ahmedabad | Review size charts, audit size descriptions, and reconcile physical garment measurements against listed specs. | Brand Management |
| REC-0015 | ISSUE-0015 | Watchlist | Strong Supporting Evidence | KalaWeave \| SKU-KLW-002 | Update misleading catalogue photos and descriptions so online listings accurately reflect delivered items. | Catalogue Operations |
| REC-0016 | ISSUE-0016 | Watchlist | Strong Supporting Evidence | KalaWeave \| Chennai | Update misleading catalogue photos and descriptions so online listings accurately reflect delivered items. | Catalogue Operations |
| REC-0017 | ISSUE-0017 | Watchlist | Moderate Supporting Evidence | VerveThread \| Kochi | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0018 | ISSUE-0018 | Watchlist | Strong Supporting Evidence | VerveThread \| SKU-VRT-004 | Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures. | Quality Assurance |
| REC-0019 | ISSUE-0019 | Watchlist | Moderate Supporting Evidence | 682016 | Review size charts, audit size descriptions, and reconcile physical garment measurements against listed specs. | Brand Management |
| REC-0020 | ISSUE-0020 | Watchlist | Strong Supporting Evidence | SolStride \| SKU-SLS-004 | Upgrade packaging integrity and inspect handling checkpoints along the fulfillment and delivery chain. | Warehouse Operations |

*(Full recommendation register saved to `data/processed/business_recommendations.csv`.)*

---

## P. Evidence Strength Assessment

| Evidence Strength | Canonical Issues |
| --- | ---: |
| `Moderate Supporting Evidence` | 98 |
| `Strong Supporting Evidence` | 15 |
| `Limited Supporting Evidence` | 7 |
| `Insufficient Evidence` | 4 |

---

## Q. Limitations

1. **Correlation vs causation:** Statistical concentration and dominant return reasons do not confirm operational root causes.
2. **No supplier data:** The dataset contains `warehouse_id` only; supplier-level hypotheses cannot be tested directly.
3. **Synthetic data:** Findings reflect simulated e-commerce records, not actual Myntra performance.
4. **Overlapping dimensions:** Excess returns across `brand`, `sku`, `warehouse`, and `city` represent overlapping slices of the same orders and cannot be summed.
5. **Sparse historical self-baselines:** Short 36-day SKU baselines reduce statistical power; supplemental parent-category z-scores are logged separately in `root_cause_evidence.csv`.

---

## R. Validation Results

| # | Check | Result | Details |
| ---: | --- | --- | --- |
| 1 | Canonical issue IDs unique | PASS | `issues=124` |
| 2 | All original flagged anomaly IDs preserved | PASS | `preserved=32/32` |
| 3 | Duplicate sku / brand_sku consolidated cleanly | PASS | `unique_skus=33` |
| 4 | Completed + open returns reconcile | PASS | `violations=0` |
| 5 | Confirmed root cause remains Unverified | PASS | `rows=124` |
| 6 | All recommendations linked to valid issue IDs | PASS | `recs=89, bad_links=0` |
| 7 | Non-overlapping contributor partition shares <= 100% | PASS | `partitions=1036, violations=0` |
| 8 | Recommendations avoid punitive/fraud overclaims | PASS | `checked=89` |

### Automated Tests (`tests/test_root_cause_analysis.py`)

Executed via `.\.venv\Scripts\pytest.exe -q`: **`110 passed in 29.82s`** (zero warnings; `8/8` Phase 09 RCA suite tests + `102/102` regression across Phases 03–08, including `test_no_hardcoded_anomaly_identities`, duplicate SKU consolidation, original-reason driver mapping for `Late Delivery / Logistics` and `Damaged Product`, supplemental parent-category notes for sparse SKUs, and non-overlapping partition checks).
