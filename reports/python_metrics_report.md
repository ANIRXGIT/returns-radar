# Returns Radar — Python Business Metrics & Reconciliation Report

**Phase:** 06 — Python Business Metrics and Independent Validation  
**Module:** `src/metrics.py`  
**Runner:** `src/run_metrics.py`  
**Source CSV (read-only):** `data/processed/cleaned_orders.csv` (SHA-256: `7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8`)  
**Database (metadata & reconciliation):** `database/returns_radar.db`

> **Synthetic Data Disclaimer:** All metrics represent **synthetic, anonymised e-commerce data** generated for Returns Radar. They do **not** represent actual Myntra data or real operational outcomes.

---

## A. Dataset Overview

| Field | Value |
| --- | --- |
| `dataset_name` | `orders_cleaned` |
| `total_records` | `10,000` |
| `total_columns` | `31` |
| `data_as_of_date` | `2026-12-30` |
| `observation_window_days` | `30` (retrieved from `dataset_metadata`) |
| `database_schema_version` | `1.0.0` |

---

## B. Executive KPIs (`calculate_executive_metrics`)

| Metric | Value |
| --- | ---: |
| `total_orders` | `6981` |
| `total_order_items` | `10000` |
| `eligible_delivered_items` | `8916` |
| `mature_delivered_items` | `8508` |
| `immature_delivered_items` | `408` |
| `cancelled_items` | `507` |
| `rto_items` | `577` |
| `return_initiations_all` | `1409` |
| `completed_returns_all` | `1239` |
| `open_return_requests_all` | `170` |
| `not_returned_delivered_items` | `7507` |
| `returned_in_window` | `1349` |
| `completed_returns_in_window` | `1191` |
| `open_returns_in_window` | `158` |
| `overall_cohort_return_rate_pct` | `15.86` |
| `data_as_of_date` | `2026-12-30` |
| `observation_window_days` | `30` |

---

## C. Brand Performance (`calculate_brand_performance`)

| brand | business_type | mature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | cohort_return_rate_pct | return_rate_diff_pp | rate_rank | volume_rank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Aarambh Apparel | Private Label | 950 | 185 | 160 | 25 | 19.47 | 3.62 | 1 | 2 |
| SolStride | Wholesale / Retail | 1229 | 237 | 209 | 28 | 19.28 | 3.43 | 2 | 1 |
| KalaWeave | Licensed Brand | 956 | 168 | 148 | 20 | 17.57 | 1.72 | 3 | 3 |
| VerveThread | Marketplace | 928 | 153 | 137 | 16 | 16.49 | 0.63 | 4 | 4 |
| SaffronDrape | Licensed Brand | 843 | 131 | 111 | 20 | 15.54 | -0.32 | 5 | 5 |
| MonsoonCraft | Wholesale / Retail | 736 | 105 | 91 | 14 | 14.27 | -1.59 | 6 | 7 |
| NorthLoom | Private Label | 844 | 115 | 103 | 12 | 13.63 | -2.23 | 7 | 6 |
| UrbanPebble | Marketplace | 713 | 94 | 86 | 8 | 13.18 | -2.67 | 8 | 8 |
| PulseFit | Marketplace | 697 | 90 | 84 | 6 | 12.91 | -2.94 | 9 | 9 |
| TerraLuxe | Private Label | 612 | 71 | 62 | 9 | 11.60 | -4.25 | 10 | 10 |

---

## D. Business Type Performance (`calculate_business_type_performance`)

| business_type | brand_count | eligible_delivered_items | mature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | cohort_return_rate_pct | return_rate_diff_pp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Wholesale / Retail | 2 | 2053 | 1965 | 342 | 300 | 42 | 17.40 | 1.55 |
| Licensed Brand | 2 | 1871 | 1799 | 299 | 259 | 40 | 16.62 | 0.76 |
| Private Label | 3 | 2533 | 2406 | 371 | 325 | 46 | 15.42 | -0.44 |
| Marketplace | 3 | 2459 | 2338 | 337 | 307 | 30 | 14.41 | -1.44 |

---

## E. Return Reason Distribution (`calculate_return_reason_distribution`)

| return_reason | returned_in_window | completed_returns_in_window | open_returns_in_window | return_reason_pct | returned_items_all_cohorts | reason_rank |
| --- | --- | --- | --- | --- | --- | --- |
| Size/Fit | 402 | 356 | 46 | 29.80 | 418 | 1 |
| Other | 359 | 327 | 32 | 26.61 | 372 | 2 |
| Product Quality | 222 | 191 | 31 | 16.46 | 233 | 3 |
| Image Mismatch | 194 | 172 | 22 | 14.38 | 200 | 4 |
| Damaged Product | 121 | 106 | 15 | 8.97 | 129 | 5 |
| Wrong Product Delivered | 51 | 39 | 12 | 3.78 | 57 | 6 |

---

## F. Product Analysis (`calculate_product_performance`)

### Category

| category | brand_count | sku_count | mature_delivered_items | returned_in_window | cohort_return_rate_pct |
| --- | --- | --- | --- | --- | --- |
| Footwear | 1 | 8 | 1229 | 237 | 19.28 |
| Apparel | 2 | 16 | 1794 | 300 | 16.72 |
| Ethnic Wear | 2 | 16 | 1799 | 299 | 16.62 |
| Activewear | 2 | 16 | 1625 | 243 | 14.95 |
| Outerwear | 1 | 8 | 736 | 105 | 14.27 |
| Kids Wear | 1 | 8 | 713 | 94 | 13.18 |
| Accessories | 1 | 8 | 612 | 71 | 11.60 |

### Top 10 SKUs by Cohort Return Rate (80 SKUs total; sample sizes shown)

| brand | sku | subcategory | mature_delivered_items | returned_in_window | cohort_return_rate_pct | return_rate_diff_pp |
| --- | --- | --- | --- | --- | --- | --- |
| Aarambh Apparel | SKU-AAR-003 | Chino Trousers | 120 | 38 | 31.67 | 15.81 |
| Aarambh Apparel | SKU-AAR-002 | Slim Fit Shirts | 134 | 37 | 27.61 | 11.76 |
| VerveThread | SKU-VRT-001 | Performance Tees | 122 | 30 | 24.59 | 8.73 |
| KalaWeave | SKU-KLW-002 | Embroidered Kurtas | 135 | 33 | 24.44 | 8.59 |
| KalaWeave | SKU-KLW-001 | Embroidered Kurtas | 122 | 29 | 23.77 | 7.91 |
| SaffronDrape | SKU-SFD-005 | Printed Sarees | 105 | 24 | 22.86 | 7.00 |
| Aarambh Apparel | SKU-AAR-001 | Slim Fit Shirts | 103 | 23 | 22.33 | 6.47 |
| VerveThread | SKU-VRT-003 | Training Shorts | 100 | 22 | 22.00 | 6.14 |
| SolStride | SKU-SLS-001 | Casual Sneakers | 155 | 34 | 21.94 | 6.08 |
| SolStride | SKU-SLS-005 | Casual Sneakers | 160 | 34 | 21.25 | 5.39 |

---

## G. Geographic Analysis (`calculate_geographic_performance`)

### City Level (12 Cities)

| city | pincode_count | eligible_delivered_items | mature_delivered_items | returned_in_window | cohort_return_rate_pct | return_rate_diff_pp |
| --- | --- | --- | --- | --- | --- | --- |
| Lucknow | 3 | 720 | 689 | 140 | 20.32 | 4.46 |
| Chennai | 3 | 718 | 677 | 124 | 18.32 | 2.46 |
| Jaipur | 3 | 693 | 660 | 115 | 17.42 | 1.57 |
| Ahmedabad | 3 | 532 | 510 | 83 | 16.27 | 0.42 |
| Bengaluru | 3 | 1059 | 1018 | 164 | 16.11 | 0.25 |
| Guwahati | 3 | 379 | 357 | 55 | 15.41 | -0.45 |
| Hyderabad | 3 | 781 | 740 | 112 | 15.14 | -0.72 |
| Delhi | 3 | 1068 | 1015 | 153 | 15.07 | -0.78 |
| Pune | 3 | 731 | 701 | 103 | 14.69 | -1.16 |
| Kolkata | 3 | 591 | 566 | 82 | 14.49 | -1.37 |
| Mumbai | 3 | 1243 | 1194 | 167 | 13.99 | -1.87 |
| Kochi | 3 | 401 | 381 | 51 | 13.39 | -2.47 |

### Top 10 Pincodes (36 Pincodes total; sample sizes shown)

| city | pincode | mature_delivered_items | returned_in_window | cohort_return_rate_pct |
| --- | --- | --- | --- | --- |
| Lucknow | 226016 | 240 | 59 | 24.58 |
| Lucknow | 226001 | 191 | 43 | 22.51 |
| Ahmedabad | 380001 | 149 | 33 | 22.15 |
| Chennai | 600097 | 224 | 46 | 20.54 |
| Jaipur | 302021 | 205 | 38 | 18.54 |
| Chennai | 600001 | 214 | 39 | 18.22 |
| Delhi | 110019 | 335 | 58 | 17.31 |
| Jaipur | 302015 | 232 | 40 | 17.24 |
| Jaipur | 302001 | 223 | 37 | 16.59 |
| Bengaluru | 560001 | 350 | 58 | 16.57 |

---

## H. Customer Analysis (`calculate_customer_performance`)

| segment_dimension | segment_value | distinct_customers | eligible_delivered_items | mature_delivered_items | returned_in_window | cohort_return_rate_pct |
| --- | --- | --- | --- | --- | --- | --- |
| customer_cohort | Repeat | 2139 | 6661 | 6362 | 1010 | 15.88 |
| customer_cohort | New | 1119 | 2255 | 2146 | 339 | 15.80 |
| customer_return_band | High | 317 | 857 | 819 | 195 | 23.81 |
| customer_return_band | Medium | 967 | 2707 | 2570 | 431 | 16.77 |
| customer_return_band | Low | 1974 | 5352 | 5119 | 723 | 14.12 |

*(Descriptive behavioural bands only — no customer group is labelled fraudulent.)*

---

## I. Payment Mode Analysis (`calculate_payment_performance`)

| payment_mode | total_orders | cancelled_items | rto_items | mature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | cohort_return_rate_pct | return_rate_diff_pp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COD | 2584 | 172 | 362 | 2969 | 485 | 429 | 56 | 16.34 | 0.48 |
| Prepaid | 4397 | 335 | 215 | 5539 | 864 | 762 | 102 | 15.60 | -0.26 |

---

## J. Warehouse Analysis (`calculate_warehouse_performance`)

| warehouse_id | eligible_delivered_items | mature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | cohort_return_rate_pct | return_rate_diff_pp |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WH-DEL-01 | 2209 | 2113 | 352 | 315 | 37 | 16.66 | 0.80 |
| WH-BLR-02 | 1641 | 1556 | 258 | 226 | 32 | 16.58 | 0.73 |
| WH-KOL-01 | 1116 | 1068 | 165 | 147 | 18 | 15.45 | -0.41 |
| WH-BLR-01 | 1745 | 1666 | 257 | 227 | 30 | 15.43 | -0.43 |
| WH-MUM-01 | 2205 | 2105 | 317 | 276 | 41 | 15.06 | -0.80 |

---

## K. Time-Series Analysis (`calculate_return_activity` & `calculate_monthly_performance`)

### Daily / Weekly Activity Summary (Operational — NOT Cohort Return Rate)

- Active return-initiation dates: `101` (`2026-09-06` to `2026-12-15`)
- Total initiations: `1,409` (min `1`, max `25`, mean `13.95`/day)
- Weekly buckets (`%Y-W%W`): `16` weeks

### Monthly Cohort Performance vs. Return-Initiation Activity

| year_month | delivered_items | mature_delivered_items | immature_delivered_items | returned_in_window | completed_returns_in_window | open_returns_in_window | cohort_return_rate_pct | return_initiations_activity | completed_returns_activity | open_returns_activity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-09 | 2485 | 2485 | 0 | 369 | 337 | 32 | 14.85 | 294 | 267 | 27 |
| 2026-10 | 3097 | 3097 | 0 | 436 | 384 | 52 | 14.08 | 443 | 396 | 47 |
| 2026-11 | 2926 | 2926 | 0 | 544 | 470 | 74 | 18.59 | 523 | 446 | 77 |
| 2026-12 | 408 | 0 | 408 | 0 | 0 | 0 | NULL | 149 | 130 | 19 |

*(In `2026-12`, all `408` deliveries are immature; `cohort_return_rate_pct` safely returns `NULL`.)*

---

## L. SQL–Python Reconciliation (All 12 Views)

**Overall status:** `PASS`  
**Integer counts:** Exact equality required.  
**Floating-point percentages:** Tolerance `<= 0.01` percentage points.

| view | rows | status | max_pct_diff | issues |
| --- | --- | --- | --- | --- |
| vw_overall_metrics | 1 | PASS | 0.00 | 0 |
| vw_brand_performance | 10 | PASS | 0.00 | 0 |
| vw_business_type_performance | 4 | PASS | 0.00 | 0 |
| vw_return_reason_distribution | 6 | PASS | 0.00 | 0 |
| vw_category_performance | 7 | PASS | 0.00 | 0 |
| vw_sku_performance | 80 | PASS | 0.00 | 0 |
| vw_geographic_performance | 12 | PASS | 0.00 | 0 |
| vw_customer_performance | 5 | PASS | 0.00 | 0 |
| vw_payment_mode_performance | 2 | PASS | 0.00 | 0 |
| vw_warehouse_performance | 5 | PASS | 0.00 | 0 |
| vw_daily_return_activity | 101 | PASS | 0.00 | 0 |
| vw_monthly_return_performance | 4 | PASS | 0.00 | 0 |

**Discrepancies:** None (`0` discrepancies across all `12` views; exact integer equality and float tolerance `<= 0.01`).

---

## M. Test Results

Executed via `.\.venv\Scripts\pytest.exe -v`:

| Suite | Executed | Passed | Failed | Runtime |
| --- | ---: | ---: | ---: | --- |
| `tests/test_metrics.py` (Phase 06) | 28 | 28 | 0 | — |
| `tests/test_sql_analytics.py` (regression) | 20 | 20 | 0 | — |
| `tests/test_database.py` (regression) | 14 | 14 | 0 | — |
| `tests/test_clean_data.py` (regression) | 13 | 13 | 0 | — |
| **Total** | **75** | **75** | **0** | `3.93s` |

All 28 Phase 06 tests passed, including synthetic boundary fixtures for day-30 inclusion, day-31 exclusion, immature/Cancelled/RTO exclusion, zero-count return-reason preservation, empty-DataFrame division-by-zero handling, before/after percentage-point and relative-change utilities, exact 12-view SQL–Python reconciliation (`max_pct_diff = 0.0`), and reproducibility.

---

## N. Analytical Limitations

1. **Synthetic dataset:** Results reflect simulated distributions and four injected scenarios, not real Myntra records.
2. **Observation-window edge cases:** Maximum `return_initiated_date - delivered_date` in the live dataset is `10` days; day-30 inclusion and day-31 exclusion are additionally covered via synthetic unit-test fixtures in `tests/test_metrics.py`.
3. **Descriptive comparators only:** `return_rate_diff_pp` compares slices against the overall `15.86%` mature rate; formal historical baseline modelling and anomaly detection are deferred to Phases 07+.
4. **Rounding convention note:** Python `round()` uses round-half-to-even while SQLite `ROUND()` uses round-half-away-from-zero; tolerance `0.01` safely accounts for theoretical `.xx5` ties (actual `max_pct_diff` reported above).
