# Returns Radar — Synthetic Data Generation Report

**Phase:** 02 — Environment Setup and Synthetic Data Generation  
**Script:** `src/generate_data.py`  
**Random Seed:** `42` (fixed, deterministic via `numpy.random.default_rng(42)`)  
**Dataset File:** `data/raw/orders.csv`  
**Data Dictionary:** `data/reference/data_dictionary.csv`

> **Synthetic Data Disclaimer:** All records, brands, SKUs, customers, orders, and injected anomaly scenarios in this dataset are **100% synthetic and simulated** for analytical demonstration. They do **not** represent actual Myntra data or any real company's operational results.

---

## 1. Dataset Summary

| Metric | Value |
| --- | ---: |
| Total generated records (order items) | 10,000 |
| Unique orders (`order_id`) | 6,981 |
| Unique order items (`order_item_id`) | 10,000 |
| Distinct brands (`brand`) | 10 |
| Distinct business types (`business_type`) | 4 |
| Distinct styles (`style_id`) | 40 |
| Distinct SKUs (`sku`) | 80 |
| Distinct cities (`city`) | 12 |
| Distinct pincodes (`pincode`) | 36 |
| Distinct warehouses (`warehouse_id`) | 5 |
| Distinct anonymised customers (`customer_id`) | 3,258 |
| Order date range (`order_date`) | `2026-09-01` to `2026-11-29` (90 days) |
| Total columns | 28 |

---

## 2. Delivery-Status Distribution

| delivery_status | Count | Share (%) |
| --- | ---: | ---: |
| Delivered | 8,916 | 89.16% |
| RTO | 577 | 5.77% |
| Cancelled | 507 | 5.07% |

---

## 3. Return-Status Distribution

| return_status | Count | Share (%) |
| --- | ---: | ---: |
| Not Returned | 7,507 | 75.07% |
| Returned | 1,239 | 12.39% |
| Not Applicable | 1,084 | 10.84% |
| Return Initiated | 170 | 1.70% |

---

## 4. Return-Reason Distribution (All Records)

| return_reason | Count | Share (%) |
| --- | ---: | ---: |
| (null / blank) | 8,591 | 85.91% |
| Size / Fit Issue | 418 | 4.18% |
| Changed Mind | 253 | 2.53% |
| Product Quality Issue | 233 | 2.33% |
| Image / Description Mismatch | 200 | 2.00% |
| Damaged Product | 129 | 1.29% |
| Late Delivery / Logistics | 119 | 1.19% |
| Wrong Product Delivered | 57 | 0.57% |

---

## 5. Controlled Anomaly Injection Summary

Four simulated business scenarios were deliberately injected into distinct fictional brands so downstream analytical phases can detect and diagnose them against normal operating slices. (Formal return-rate calculations, baseline modeling, and anomaly-detection algorithms are intentionally deferred to later phases.)

| Scenario | Type | Target Brand | Concentrated Scope | Active Window | Configured Return Prob. | Dominant Simulated Driver |
| --- | --- | --- | --- | --- | ---: | --- |
| **A** | Size / Fit Anomaly | `Aarambh Apparel` | SKUs `SKU-AAR-001, SKU-AAR-002, SKU-AAR-003` | `2026-10-16` to `2026-11-29` | 40% | `Size / Fit Issue` (`Inconsistent Size Chart`, `Too Small`) |
| **B** | Product Quality Anomaly | `VerveThread` | Warehouse `WH-BLR-02` | `2026-10-20` to `2026-11-29` | 38% | `Product Quality Issue` (`Stitching / Seam Failure`, `Fabric / Material Defect`) |
| **C** | Image Mismatch Anomaly | `KalaWeave` | SKUs `SKU-KLW-001, SKU-KLW-002` | `2026-10-10` to `2026-11-29` | 39% | `Image / Description Mismatch` (`Color Different from Photo`, `Fabric Appearance Mismatch`) |
| **D** | Geographic Anomaly | `SolStride` | Cities `Jaipur, Lucknow` | `2026-10-25` to `2026-11-29` | 40% | `Damaged Product` & `Late Delivery / Logistics` (`Damaged on Arrival`, `Delayed Delivery`) |

### Affected Slice Volumes (for downstream statistical power)

| Scenario & Affected Slice (Delivered) | Eligible Delivered Items | Returned / Initiated Count |
| --- | ---: | ---: |
| A — Aarambh Apparel (SKU-AAR-001, SKU-AAR-002, SKU-AAR-003, 2026-10-16 to 2026-11-29) | 176 | 69 |
| B — VerveThread (WH `WH-BLR-02`, 2026-10-20 to 2026-11-29) | 206 | 73 |
| C — KalaWeave (SKU-KLW-001, SKU-KLW-002, 2026-10-10 to 2026-11-29) | 146 | 49 |
| D — SolStride (Jaipur, Lucknow, 2026-10-25 to 2026-11-29) | 171 | 76 |

---

## 6. Dataset Generation Assumptions

1. **Synthetic fictional catalog:** All 10 brands (`Aarambh Apparel`, `VerveThread`, `KalaWeave`, `SolStride`, `NorthLoom`, `SaffronDrape`, `UrbanPebble`, `MonsoonCraft`, `TerraLuxe`, `PulseFit`) and 80 SKUs are fictional and independent of any real retailer.
2. **Line-item grain:** Each row represents one `order_item_id`. Multi-item orders share order-level attributes (`order_date`, `customer_id`, `customer_cohort`, `customer_return_band`, `city`, `pincode`, `payment_mode`).
3. **Calendar window:** Fixed 90-day window (`2026-09-01` to `2026-11-29`) with a modest weekend volume uplift (`1.22x`). Post-order shipping, delivery, and return timestamps remain on or before `2026-12-26`.
4. **Pricing & quantity:** `item_value` represents gross line-item value in INR (`unit_price × quantity`). `discount` is always non-negative and strictly less than `item_value`. `quantity` is fixed at `1` for every record under the Phase 03 MVP single-unit grain revision.
5. **Fulfillment & status rules:**
   - `Cancelled` orders are treated as pre-shipment cancellations (no `shipped_date`, `delivered_date`, or return dates; `return_status = Not Applicable`).
   - `RTO` orders have `shipped_date` populated but no `delivered_date` or return dates (`return_status = Not Applicable`); COD orders carry a higher RTO probability (`9.5%` vs `3.2%` prepaid).
   - `Delivered` items transition to `Not Returned`, `Return Initiated` (open; no `return_completed_date`), or `Returned` (closed; both return dates present).
6. **Anonymised customers:** `customer_id` uses the synthetic format `CUST-00001` through `CUST-04200`. No names, emails, phone numbers, or street addresses exist.
7. **Controlled noise & baselines:** Non-anomalous items follow brand-level base return probabilities (`11.0%`–`15.5%`) modulated by `customer_return_band` (`Low: 0.80x`, `Medium: 1.10x`, `High: 1.55x`) and payment mode (`COD: 1.08x`).
8. **Phase 03 generator revision:** Updated from the initial Phase 02 run to (a) enforce `quantity = 1` consistently for the MVP grain and (b) elevate `Damaged Product` and `Wrong Product Delivered` to top-level primary `return_reason` categories so all six standardised categories are represented while keeping Scenarios A–D intact.
9. **Scope boundary:** Generator produces raw synthetic data only; cleaning, SQL loading, metric calculation, baseline modeling, anomaly detection, root cause analysis, and dashboarding are handled in separate phases.

---

## 7. Validation Results

| # | Validation Check | Result | Details |
| --- | --- | --- | --- |
| 1 | Exactly 10,000 order-item records | PASS | `count=10000` |
| 2 | No duplicate order_item_id values | PASS | `duplicates=0` |
| 3 | Exactly 10 brands | PASS | `brands=10` |
| 4 | Exactly 4 business types | PASS | `business_types=4` |
| 5 | Between 50 and 100 SKUs | PASS | `skus=80` |
| 6 | Between 10 and 15 cities | PASS | `cities=12` |
| 7 | Multiple warehouses | PASS | `warehouses=5` |
| 8 | Valid chronological date sequences | PASS | `violations=0` |
| 9 | Valid transaction values and MVP quantity=1 | PASS | `violations=0` |
| 10 | Correct return-status relationships | PASS | `violations=0` |
| 11 | No return reasons for non-returned items | PASS | `violations=0` |
| 12 | Cancelled and RTO distinguishable | PASS | `cancelled=507, rto=577, violations=0` |
| 13 | Fixed random seed reproducibility | PASS | `seed=42, exact_match=True` |
| 14 | All required columns exist | PASS | `column_count=28` |
| 15 | No personally identifiable information | PASS | `pii_cols=0, cust_anonymised=True, emails=False, phones=False` |
| 16 | All primary return-reason categories represented | PASS | `present=7/7, missing=[]` |
