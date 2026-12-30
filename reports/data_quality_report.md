# Returns Radar — Data Quality Report

**Phase:** 03 — Data Cleaning and Preprocessing  
**Pipeline Script:** `src/clean_data.py`  
**Raw Input (read-only):** `data/raw/orders.csv` (SHA-256: `63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB`)  
**Cleaned Output:** `data/processed/cleaned_orders.csv`  
**Quarantined Output:** `data/processed/quarantined_records.csv`  
**Data Dictionary:** `data/reference/data_dictionary.csv`

> **Phase 03 Pre-Cleaning Inspection Note:** Before cleaning, Phase 02 outputs (`SHA-256: 2248CC646B32EBABEAE5CBBF347576276742003E3ACD693D87F7CE70F70F88A2`) were independently audited and two spec discrepancies were identified: (1) `quantity` took values `{1, 2, 3}` (`1,021` non-unit rows) instead of the MVP rule `quantity = 1`, and (2) `Wrong Product Delivered` and `Damaged Product` were nested as subreasons rather than top-level `return_reason` values. Per Phase 03 instructions, `src/generate_data.py` was minimally updated, Phase 02 outputs were regenerated and re-validated (16/16 checks PASS), and the resulting `data/raw/orders.csv` snapshot above was frozen read-only before running `src/clean_data.py`.

---

## A. Dataset Overview

| Metric | Value |
| --- | ---: |
| Original record count | 10,000 |
| Unique orders (`order_id`) | 6,981 |
| Unique order items (`order_item_id`) | 10,000 |
| Order date range (`order_date`) | `2026-09-01` to `2026-11-29` |
| Delivered date range (`delivered_date`) | `2026-09-04` to `2026-12-08` |
| Latest `return_completed_date` | `2026-12-23` |
| Number of brands | 10 |
| Number of SKUs | 80 |
| Total columns (cleaned dataset) | 31 |

---

## B. Data Quality Inspection

| Check Category | Finding |
| --- | ---: |
| Exact duplicate rows | 0 |
| Duplicate `order_item_id` (extra occurrences) | 0 |
| Conflicting records sharing `order_item_id` | 0 |
| Rows missing mandatory fields | 0 |
| Invalid / out-of-order / future dates | 0 |
| Invalid financial values (incl. non-unit quantity) | 0 |
| Rows with `quantity != 1` (MVP check) | 0 |
| Invalid delivery/return status or field pairing | 0 |
| Relationship inconsistency rows | 0 |
| Whitespace-trimmed cells | 0 |

### Missing Values (Raw Snapshot)

| Column | Missing Count | Note |
| --- | ---: | --- |
| `shipped_date` | 507 | Legitimate null for pre-shipment `Cancelled` orders |
| `delivered_date` | 1,084 | Legitimate null for `Cancelled` and `RTO` orders |
| `return_initiated_date` | 8,591 | Legitimate null for non-returned / non-delivered items |
| `return_completed_date` | 8,761 | Legitimate null for `Return Initiated`, non-returned, and non-delivered items |
| `return_reason` | 8,591 | Legitimate null for non-returned / non-delivered items |
| `return_subreason` | 8,591 | Legitimate null for non-returned / non-delivered items |

### Relationship Consistency Checks

| Relationship | Conflicting Keys |
| --- | ---: |
| `sku->brand` | 0 |
| `sku->style_id` | 0 |
| `brand->business_type` | 0 |
| `pincode->city` | 0 |
| `customer_id->customer_cohort` | 0 |
| `customer_id->customer_return_band` | 0 |
| `order_id->order_date` | 0 |
| `order_id->customer_id` | 0 |
| `order_id->city` | 0 |
| `order_id->pincode` | 0 |
| `order_id->payment_mode` | 0 |

---

## C. Cleaning Summary

| Metric | Count |
| --- | ---: |
| Records read from `data/raw/orders.csv` | 10,000 |
| Records corrected (e.g., whitespace trimming) | 0 |
| Records excluded | 0 |
| Records quarantined (`data/processed/quarantined_records.csv`) | 0 |
| Final usable records (`data/processed/cleaned_orders.csv`) | 10,000 |

*(No records were silently dropped. Quarantined CSV preserves the full header including `exclusion_reason`.)*

---

## D. Return Data Validation

| Classification | Count | Notes |
| --- | ---: | --- |
| Eligible delivered items (`is_eligible_delivered = True`) | 8,916 | Excludes `Cancelled` and `RTO` |
| Completed returns (`return_status = Returned`) | 1,239 | Has both `return_initiated_date` and `return_completed_date` |
| Return-initiated items (`return_status = Return Initiated`) | 170 | Open; kept separate from completed returns |
| Non-returned delivered items (`return_status = Not Returned`) | 7,507 | No return dates or reasons |
| Cancelled items (`delivery_status = Cancelled`) | 507 | Pre-shipment; `return_status = Not Applicable` |
| RTO items (`delivery_status = RTO`) | 577 | Shipped, not delivered; `return_status = Not Applicable` |

---

## E. Standardised Return Reasons

### Category Distribution (All Cleaned Records)

| return_reason | Count | Share (%) |
| --- | ---: | ---: |
| (null / blank) | 8,591 | 85.91% |
| Size/Fit | 418 | 4.18% |
| Other | 372 | 3.72% |
| Product Quality | 233 | 2.33% |
| Image Mismatch | 200 | 2.00% |
| Damaged Product | 129 | 1.29% |
| Wrong Product Delivered | 57 | 0.57% |

### Transparent Mapping Table

| Source (`return_reason_original`) | Standardised (`return_reason`) | Count |
| --- | --- | ---: |
| `Size / Fit Issue` | `Size/Fit` | 418 |
| `Product Quality Issue` | `Product Quality` | 233 |
| `Image / Description Mismatch` | `Image Mismatch` | 200 |
| `Wrong Product Delivered` | `Wrong Product Delivered` | 57 |
| `Damaged Product` | `Damaged Product` | 129 |
| `Changed Mind` | `Other` | 253 |
| `Late Delivery / Logistics` | `Other` | 119 |

**Unmapped values:** None (`0` unmapped values).

*(Original values are preserved in `return_reason_original`; detailed explanations remain in `return_subreason`.)*

---

## F. Observation Window & Cohort Maturity

| Parameter | Value |
| --- | --- |
| Fixed `DATA_AS_OF_DATE` | `2026-12-30` |
| Return observation window | `30` days |
| Mature cohort rule | `delivered_date + 30 days <= 2026-12-30` (i.e., `delivered_date <= 2026-11-30`) |
| Rationale | Uses the fixed project snapshot date (`2026-12-30`), **not** `max(return_completed_date)` (`2026-12-23`), so recent late-November/early-December deliveries whose 30-day window has not closed are properly flagged `Immature`. |

| `cohort_maturity_status` | Count | Scope |
| --- | ---: | --- |
| `Mature` | 8,508 | Eligible delivered items (`delivered_date <= 2026-11-30`) |
| `Immature` | 408 | Eligible delivered items (`delivered_date > 2026-11-30`) — exclude from mature cohort calculations |
| `Not Applicable` | 1,084 | Non-delivered (`Cancelled` and `RTO`) records |

*(Formal return-rate KPI calculations, baselines, and anomaly detection are deferred to subsequent phases.)*

---

## G. Final Validation Results

| # | Validation Check | Result | Details |
| --- | --- | --- | --- |
| 1 | Required cleaned columns present | PASS | `columns=31` |
| 2 | Unique order_item_id | PASS | `duplicates=0` |
| 3 | Valid conditional date sequences | PASS | `violations=0` |
| 4 | Valid transaction values | PASS | `violations=0` |
| 5 | MVP quantity strictly 1 | PASS | `non_unit_rows=0` |
| 6 | Eligible delivered flag excludes Cancelled and RTO | PASS | `violations=0` |
| 7 | Valid return-status and null-reason separation | PASS | `violations=0` |
| 8 | All 6 standardised return reasons valid and represented | PASS | `present=['Damaged Product', 'Image Mismatch', 'Other', 'Product Quality', 'Size/Fit', 'Wrong Product Delivered']` |
| 9 | Accurate 30-day cohort maturity classification | PASS | `cutoff=2026-11-30, mature=8508, immature=408` |
| 10 | Raw dataset unchanged during cleaning | PASS | `sha256=63A82C3CB053413C...` |
