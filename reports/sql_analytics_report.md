# Returns Radar — SQL Business Analytics Report

**Phase:** 05 — SQL Business Analytics  
**Database:** `database/returns_radar.db` (SQLite `3.45.3`, schema `1.0.0`)  
**Query Library:** `sql/analysis_queries.sql` (`31` executable `SELECT` statements across `12` sections)  
**Reusable Views:** `sql/analytical_views.sql` (installed via `src/build_analytical_views.py`)  
**Test Suite:** `tests/test_sql_analytics.py`

> **Synthetic Data Disclaimer:** Every number in this report comes from **synthetic, simulated, anonymised e-commerce data** generated for Returns Radar. Nothing here represents actual Myntra data or real company performance.

---

## A. Database Overview

| Field | Value |
| --- | --- |
| Dataset name | `orders_cleaned` |
| Source CSV | `data/processed/cleaned_orders.csv` |
| Source SHA-256 | `7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8` |
| Total records / columns | `10,000` rows / `31` columns |
| `data_as_of_date` | `2026-12-30` |
| `observation_window_days` | `30` (read dynamically from `dataset_metadata`) |
| Loaded at (UTC) | `2026-12-30T04:17:54Z` |
| Database size (with 12 views) | `5,644,288` bytes (`5.38 MB`) |

---

## B. Metric Definitions

All metrics follow `docs/metric_dictionary.md`:

- **Total Orders:** `COUNT(DISTINCT order_id)`
- **Eligible Delivered Items:** `is_eligible_delivered = 1` (excludes `Cancelled` and `RTO`).
- **Mature Delivered Items:** `is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature'` (`delivered_date <= 2026-11-30`).
- **Returned Items Within 30-Day Window:** Eligible delivered, `Mature`, `return_initiated_date IS NOT NULL`, and `date(return_initiated_date) <= date(delivered_date, '+' || observation_window_days || ' days')`. Includes both `Returned` (completed) and `Return Initiated` (open).
- **Cohort Return Rate (%):** `ROUND(100.0 * returned_in_window / NULLIF(mature_delivered_items, 0), 2)`
- **Return Reason Share (%):** `ROUND(100.0 * reason_returned_in_window / NULLIF(total_returned_in_window, 0), 2)`
- **Return Rate Difference (pp):** Descriptive comparator `slice_rate_pct - overall_platform_rate_pct` (formal historical baseline modelling is deferred to Phase 07).
- **Daily / Weekly / Monthly Activity:** Counts by `return_initiated_date`; strictly distinct from delivered-cohort return rates.

---

## C. Executive Business Metrics (`vw_overall_metrics`)

| Metric | Value |
| --- | ---: |
| Total unique orders | `6,981` |
| Total order items | `10,000` |
| Eligible delivered items | `8,916` |
| Mature eligible delivered items | `8,508` |
| Immature delivered items (excluded from cohort rate) | `408` |
| Cancelled items (excluded) | `507` |
| RTO items (excluded) | `577` |
| Not-returned delivered items | `7,507` |
| Return initiations (all delivered cohorts) | `1,409` |
| Completed returns (all delivered cohorts) | `1,239` |
| Open return requests (all delivered cohorts) | `170` |
| Returned items within 30-day window (mature) | `1,349` |
| — Completed returns in 30-day window | `1,191` |
| — Open return requests in 30-day window | `158` |
| **Overall cohort return rate (%)** | **`15.86%`** |

---

## D. Brand Performance (`vw_brand_performance`)

| Brand | Business Type | Mature Delivered | Returned (30d) | Completed (30d) | Open (30d) | Cohort Rate (%) | Diff vs Platform (pp) | Rate Rank | Volume Rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Aarambh Apparel | Private Label | 950 | 185 | 160 | 25 | 19.47% | +3.62 | 1 | 2 |
| SolStride | Wholesale / Retail | 1,229 | 237 | 209 | 28 | 19.28% | +3.43 | 2 | 1 |
| KalaWeave | Licensed Brand | 956 | 168 | 148 | 20 | 17.57% | +1.72 | 3 | 3 |
| VerveThread | Marketplace | 928 | 153 | 137 | 16 | 16.49% | +0.63 | 4 | 4 |
| SaffronDrape | Licensed Brand | 843 | 131 | 111 | 20 | 15.54% | -0.32 | 5 | 5 |
| MonsoonCraft | Wholesale / Retail | 736 | 105 | 91 | 14 | 14.27% | -1.59 | 6 | 7 |
| NorthLoom | Private Label | 844 | 115 | 103 | 12 | 13.63% | -2.23 | 7 | 6 |
| UrbanPebble | Marketplace | 713 | 94 | 86 | 8 | 13.18% | -2.67 | 8 | 8 |
| PulseFit | Marketplace | 697 | 90 | 84 | 6 | 12.91% | -2.94 | 9 | 9 |
| TerraLuxe | Private Label | 612 | 71 | 62 | 9 | 11.60% | -4.25 | 10 | 10 |

*(Note: `return_rate_diff_pp` is computed from unrounded ratios before rounding to 2 decimals.)*

---

## E. Business Type Performance (`vw_business_type_performance`)

| Business Type | Brands | Eligible Delivered | Mature Delivered | Returned (30d) | Completed (30d) | Open (30d) | Cohort Rate (%) | Diff (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wholesale / Retail | 2 | 2,053 | 1,965 | 342 | 300 | 42 | 17.40% | +1.55 |
| Licensed Brand | 2 | 1,871 | 1,799 | 299 | 259 | 40 | 16.62% | +0.76 |
| Private Label | 3 | 2,533 | 2,406 | 371 | 325 | 46 | 15.42% | -0.44 |
| Marketplace | 3 | 2,459 | 2,338 | 337 | 307 | 30 | 14.41% | -1.44 |

---

## F. Return Reason Distribution (`vw_return_reason_distribution`)

| Return Reason (Standardised) | Returned (30d) | Completed (30d) | Open (30d) | Share of 30d Returns (%) | All-Cohort Initiations |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Size/Fit` *(most common)* | 402 | 356 | 46 | 29.80% | 418 |
| `Other` | 359 | 327 | 32 | 26.61% | 372 |
| `Product Quality` | 222 | 191 | 31 | 16.46% | 233 |
| `Image Mismatch` | 194 | 172 | 22 | 14.38% | 200 |
| `Damaged Product` | 121 | 106 | 15 | 8.97% | 129 |
| `Wrong Product Delivered` | 51 | 39 | 12 | 3.78% | 57 |
| **Total** | **1,349** | **1,191** | **158** | **100.00%** | **1,409** |

---

## G. Daily and Monthly Return Trends

### Daily Return Initiation Activity (`vw_daily_return_activity`, Operational Only)

- **Active span:** `2026-09-06` to `2026-12-15` (`101` active days, `1,409` total initiations)
- **Daily range / mean:** min `1`, max `25`, average `13.95` initiations/day
- **Top 5 busiest initiation dates:**

| Activity Date | Initiations | Completed | Open | Orders Affected | Brands Affected |
| --- | ---: | ---: | ---: | ---: | ---: |
| `2026-11-28` | 25 | 21 | 4 | 25 | 10 |
| `2026-11-03` | 24 | 18 | 6 | 23 | 8 |
| `2026-11-24` | 24 | 21 | 3 | 24 | 9 |
| `2026-11-16` | 23 | 18 | 5 | 22 | 8 |
| `2026-11-27` | 23 | 19 | 4 | 23 | 9 |

### Monthly Cohort Performance vs. Return Activity (`vw_monthly_return_performance`)

| Month | Delivered Items | Mature Delivered | Immature Delivered | Returned (30d) | Completed (30d) | Open (30d) | Cohort Rate (%) | Initiation Activity (All) | Completed Activity | Open Activity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-09` | 2,485 | 2,485 | 0 | 369 | 337 | 32 | 14.85% | 294 | 267 | 27 |
| `2026-10` | 3,097 | 3,097 | 0 | 436 | 384 | 52 | 14.08% | 443 | 396 | 47 |
| `2026-11` | 2,926 | 2,926 | 0 | 544 | 470 | 74 | 18.59% | 523 | 446 | 77 |
| `2026-12` | 408 | 0 | 408 | 0 | 0 | 0 | `NULL` | 149 | 130 | 19 |

*(In `2026-12`, all 408 deliveries are immature; `cohort_return_rate_pct` safely returns `NULL` rather than dividing by zero or conflating activity with cohort rate.)*

---

## H. Product Analysis (`vw_category_performance`, `vw_sku_performance`, Size)

### By Category

| Category | Brands | SKUs | Mature Delivered | Returned (30d) | Cohort Rate (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Footwear | 1 | 8 | 1,229 | 237 | 19.28% |
| Apparel | 2 | 16 | 1,794 | 300 | 16.72% |
| Ethnic Wear | 2 | 16 | 1,799 | 299 | 16.62% |
| Activewear | 2 | 16 | 1,625 | 243 | 14.95% |
| Outerwear | 1 | 8 | 736 | 105 | 14.27% |
| Kids Wear | 1 | 8 | 713 | 94 | 13.18% |
| Accessories | 1 | 8 | 612 | 71 | 11.60% |

### Top 10 SKUs by Cohort Return Rate (`vw_sku_performance`, 80 SKUs total)

| Brand | SKU | Subcategory | Mature Delivered | Returned (30d) | Cohort Rate (%) | Diff (pp) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Aarambh Apparel | `SKU-AAR-003` | Chino Trousers | 120 | 38 | 31.67% | +15.81 |
| Aarambh Apparel | `SKU-AAR-002` | Slim Fit Shirts | 134 | 37 | 27.61% | +11.76 |
| VerveThread | `SKU-VRT-001` | Performance Tees | 122 | 30 | 24.59% | +8.73 |
| KalaWeave | `SKU-KLW-002` | Embroidered Kurtas | 135 | 33 | 24.44% | +8.59 |
| KalaWeave | `SKU-KLW-001` | Embroidered Kurtas | 122 | 29 | 23.77% | +7.91 |
| SaffronDrape | `SKU-SFD-005` | Printed Sarees | 105 | 24 | 22.86% | +7.00 |
| Aarambh Apparel | `SKU-AAR-001` | Slim Fit Shirts | 103 | 23 | 22.33% | +6.47 |
| VerveThread | `SKU-VRT-003` | Training Shorts | 100 | 22 | 22.00% | +6.14 |
| SolStride | `SKU-SLS-001` | Casual Sneakers | 155 | 34 | 21.94% | +6.08 |
| SolStride | `SKU-SLS-005` | Casual Sneakers | 160 | 34 | 21.25% | +5.39 |

### Top 5 Sizes (Descriptive)

| Size | Mature Delivered | Returned (30d) | Cohort Rate (%) |
| --- | ---: | ---: | ---: |
| `UK9` | 223 | 48 | 21.52% |
| `UK6` | 193 | 41 | 21.24% |
| `UK11` | 195 | 39 | 20.00% |
| `UK10` | 218 | 43 | 19.72% |
| `XXL` | 655 | 126 | 19.24% |

*(Full subcategory, style, and size queries are available in `sql/analysis_queries.sql` Section 6.)*

---

## I. Geographic Analysis (`vw_geographic_performance` & Pincode)

| City | Pincodes | Eligible Delivered | Mature Delivered | Returned (30d) | Cohort Rate (%) | Diff (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lucknow | 3 | 720 | 689 | 140 | 20.32% | +4.46 |
| Chennai | 3 | 718 | 677 | 124 | 18.32% | +2.46 |
| Jaipur | 3 | 693 | 660 | 115 | 17.42% | +1.57 |
| Ahmedabad | 3 | 532 | 510 | 83 | 16.27% | +0.42 |
| Bengaluru | 3 | 1,059 | 1,018 | 164 | 16.11% | +0.25 |
| Guwahati | 3 | 379 | 357 | 55 | 15.41% | -0.45 |
| Hyderabad | 3 | 781 | 740 | 112 | 15.14% | -0.72 |
| Delhi | 3 | 1,068 | 1,015 | 153 | 15.07% | -0.78 |
| Pune | 3 | 731 | 701 | 103 | 14.69% | -1.16 |
| Kolkata | 3 | 591 | 566 | 82 | 14.49% | -1.37 |
| Mumbai | 3 | 1,243 | 1,194 | 167 | 13.99% | -1.87 |
| Kochi | 3 | 401 | 381 | 51 | 13.39% | -2.47 |

**Top 5 Pincodes (of 36):** `226016` Lucknow (`24.58%`, `n=240`), `226001` Lucknow (`22.51%`, `n=191`), `380001` Ahmedabad (`22.15%`, `n=149`), `600097` Chennai (`20.54%`, `n=224`), `302021` Jaipur (`18.54%`, `n=205`).

---

## J. Customer Analysis (`vw_customer_performance`)

| Segment Dimension | Segment Value | Distinct Customers | Eligible Delivered | Mature Delivered | Returned (30d) | Cohort Rate (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `customer_cohort` | Repeat | 2,139 | 6,661 | 6,362 | 1,010 | 15.88% |
| `customer_cohort` | New | 1,119 | 2,255 | 2,146 | 339 | 15.80% |
| `customer_return_band` | High | 317 | 857 | 819 | 195 | 23.81% |
| `customer_return_band` | Medium | 967 | 2,707 | 2,570 | 431 | 16.77% |
| `customer_return_band` | Low | 1,974 | 5,352 | 5,119 | 723 | 14.12% |

*(Segments are descriptive behavioural bands only — no customer group is labelled fraudulent.)*

---

## K. Payment Mode Analysis (`vw_payment_mode_performance`)

| Payment Mode | Orders | Cancelled | RTO | Eligible Delivered | Mature Delivered | Returned (30d) | Cohort Rate (%) | Diff (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| COD | 2,584 | 172 | 362 | 3,106 | 2,969 | 485 | 16.34% | +0.48 |
| Prepaid | 4,397 | 335 | 215 | 5,810 | 5,539 | 864 | 15.60% | -0.26 |

---

## L. Warehouse Analysis (`vw_warehouse_performance`)

| Warehouse | Eligible Delivered | Mature Delivered | Returned (30d) | Completed (30d) | Open (30d) | Completed (All) | Open (All) | Cohort Rate (%) | Diff (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `WH-DEL-01` | 2,209 | 2,113 | 352 | 315 | 37 | 322 | 42 | 16.66% | +0.80 |
| `WH-BLR-02` | 1,641 | 1,556 | 258 | 226 | 32 | 238 | 35 | 16.58% | +0.73 |
| `WH-KOL-01` | 1,116 | 1,068 | 165 | 147 | 18 | 152 | 20 | 15.45% | -0.41 |
| `WH-BLR-01` | 1,745 | 1,666 | 257 | 227 | 30 | 236 | 31 | 15.43% | -0.43 |
| `WH-MUM-01` | 2,205 | 2,105 | 317 | 276 | 41 | 291 | 42 | 15.06% | -0.80 |

---

## M. SQL Views Created (`sql/analytical_views.sql`)

| # | View Name | Rows |
| ---: | --- | ---: |
| 1 | `vw_overall_metrics` | 1 |
| 2 | `vw_brand_performance` | 10 |
| 3 | `vw_business_type_performance` | 4 |
| 4 | `vw_return_reason_distribution` | 6 |
| 5 | `vw_daily_return_activity` | 101 |
| 6 | `vw_monthly_return_performance` | 4 |
| 7 | `vw_category_performance` | 7 |
| 8 | `vw_sku_performance` | 80 |
| 9 | `vw_geographic_performance` | 12 |
| 10 | `vw_customer_performance` | 5 |
| 11 | `vw_payment_mode_performance` | 2 |
| 12 | `vw_warehouse_performance` | 5 |

---

## N. Test Results

- **`sql/analysis_queries.sql` execution:** `31 / 31` `SELECT` statements executed cleanly with zero errors.
- **Automated suite (`.\.venv\Scripts\pytest.exe -v`):** **`47 passed in 5.35s`** (`20/20` Phase 05 SQL analytics tests in `tests/test_sql_analytics.py`, plus `14/14` Phase 04 and `13/13` Phase 03 regression tests).
- Includes Pandas cross-reconciliation and a synthetic day-31 return-initiation injection test confirming out-of-window returns are excluded from `returned_in_window` while preserved in `return_initiations_all`.
- Idempotent view rebuilding verified across repeated runs of `src/build_analytical_views.py`.

---

## O. Analytical Observations (Descriptive, Synthetic Data)

- November (`18.59%`) is noticeably higher than September (`14.85%`) and October (`14.08%`), aligning temporally with the late-October simulated scenario windows.
- `Aarambh Apparel` (`19.47%`), `SolStride` (`19.28%`), `KalaWeave` (`17.57%`), and `VerveThread` (`16.49%`) lead both cohort return rate and return volume (`237` for `SolStride`, `185` for `Aarambh Apparel`).
- Selected SKUs (`SKU-AAR-003` at `31.67%`, `SKU-AAR-002` at `27.61%`, `SKU-KLW-002` at `24.44%`, `SKU-KLW-001` at `23.77%`) and cities (`Lucknow` at `20.32%`, `Jaipur` at `17.42%`) stand out descriptively above the `15.86%` platform rate.
- `COD` shows a higher share of `RTO` items (`362` vs `215` prepaid) alongside a slightly higher mature cohort return rate (`16.34%` vs `15.60%`).
- `New` (`15.80%`) and `Repeat` (`15.88%`) cohorts are nearly identical, while `High` historical return-band customers return at `23.81%` vs `14.12%` for `Low`.

*(These observations are descriptive SQL summaries only — formal statistical baseline modelling, anomaly detection, and root cause confirmation belong to subsequent phases.)*

---

## P. Limitations

1. **Synthetic data:** Simulated distributions and four injected scenarios do not represent real-world Myntra operations or customer behavior.
2. **Observation-window edge cases:** In the live synthetic dataset, maximum `return_initiated_date - delivered_date` is `10` days (`0` live rows exceed 30 days). Window exclusion was verified via a synthetic day-31 unit test in `tests/test_sql_analytics.py`.
3. **Unresolved local tooling (non-blocking):** Dedicated SQLite GUI/CLI and Microsoft Power BI Desktop remain not installed (noted since Phase 01).
4. **No statistical baseline / anomaly detection yet:** Comparisons against the overall `15.86%` rate are descriptive comparators only.
