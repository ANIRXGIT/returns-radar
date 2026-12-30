# Methodology

*Status: Updated in Phase 13 (Complete End-to-End Methodology Summary)*

> **Synthetic Data Disclaimer:** All analytical steps operate on **synthetic, simulated, anonymised e-commerce data** generated deterministically (`SEED = 42`). Nothing represents actual Myntra operations.

## 1. Synthetic Data Generation (`src/generate_data.py`)

Generates `10,000` order-item records across `6,981` orders, `10` fictional brands, `4` business types, `80` SKUs, `12` Indian cities (`36` pincodes), `5` warehouses, and `90` order days (`2026-09-01`–`2026-11-29`). Four controlled anomalies (Size/Fit, Product Quality, Image Mismatch, Geographic) are injected on `order_date >= 2026-10-10` while maintaining realistic normal variation across unaffected brands.

## 2. Data Cleaning & Cohort Governance (`src/clean_data.py`)

Preserves `data/raw/orders.csv` untouched. Validates duplicates, missing values, chronological date ordering, positive financials (`discount < item_value`), MVP single-unit `quantity = 1`, cross-entity consistency, and delivery/return status pairing. Maps primary return reasons into six standard categories (`Size/Fit`, `Product Quality`, `Image Mismatch`, `Wrong Product Delivered`, `Damaged Product`, `Other`) while preserving `return_reason_original` and `return_subreason`. Assigns `cohort_maturity_status` using a fixed `DATA_AS_OF_DATE = 2026-12-30` and `30`-day observation window (`delivered_date + 30 days <= 2026-12-30`).

## 3. Relational Storage & Dual-Layer Metrics (`src/load_database.py`, `sql/`, `src/metrics.py`)

Loads cleaned records atomically into `database/returns_radar.db` (`order_items`, `dataset_metadata`, `15` single-column indexes, `CHECK` constraints). Twelve SQLite views and an independent Pandas/NumPy engine compute identical cohort return rates using dynamic `observation_window_days` from `dataset_metadata`, excluding `Cancelled`, `RTO`, and `Immature` items and keeping completed vs open returns separate.

## 4. Historical Baseline Calculation (`src/baseline.py`, `config/baseline_config.json`)

Computes weighted historical return rates across `delivered_date` `2026-09-04`–`2026-10-09` (verified `0` overlap with `order_date >= 2026-10-10` injected orders). Calculates platform, brand, business-type, category, SKU, and self-excluded peer-group baselines plus weekly baseline cohorts and post-baseline descriptive comparisons. Retains and flags sparse segments (`n < 30`) as `Insufficient Sample`.

## 5. Multi-Dimensional Anomaly Detection (`src/anomaly_detection.py`, `config/anomaly_config.json`)

Runs four configurable, entity-agnostic methods across `11` dimensions: threshold deviation (`>= +3.0 pp`), pooled two-proportion Z-test (`math.erfc`), weighted 7-day rolling cohort rate, and 14-day period-over-period change. Prioritises segments using combined rate-difference, Z-score, and sample-size thresholds, classifying sparse slices (`n0 < 30` or `n1 < 30`) as `Not Evaluated`. Scenario coverage validation runs separately in `src/validate_anomaly_coverage.py`.

## 6. Root Cause Analysis & Recommendations (`src/root_cause_analysis.py`, `config/root_cause_config.json`)

Consolidates duplicate `sku`/`brand_sku` findings into canonical business issues while preserving all original `anomaly_id`s and signal-only findings. Calculates expected and excess returns within non-overlapping partitions, evaluates `return_reason`, `return_reason_original`, and `return_subreason`, ranks SKU/style/size/warehouse/city/pincode/customer/payment contributors, classifies evidence strength, and outputs functional-owner recommendations with `confirmed_root_cause` kept `Unverified`.

## 7. Action Tracking & Impact Measurement (`src/action_tracker.py`, `src/impact_measurement.py`)

Uses `tracker/brand_action_tracker.xlsx` as the single human-editable source of truth seeded with `89` `Pending Review` / `Proposed` actions (`ACT-0001`–`ACT-0089`), enforcing workflow transitions, ISO dates, and append-only audit logs via `src/sync_action_tracker.py`. Phase 12 evaluates only `Approved`, `Resolved` actions carrying a human-confirmed `intervention_effective_date` across non-overlapping mature pre/post `30`-day windows, flagging overlapping same-issue/same-segment windows as `Attribution Confounded` and reporting `Unavailable` whenever eligible data is absent.
