# Architecture

*Status: Updated in Phase 12 (Intervention Impact Measurement Layer)*

## 1. End-to-End Pipeline Overview

```text
data/raw/orders.csv (frozen, synthetic)
        │  src/clean_data.py
        ▼
data/processed/cleaned_orders.csv (+ quarantined_records.csv)
        │  src/load_database.py + sql/schema.sql
        ▼
database/returns_radar.db (SQLite 3.45.3)
        │  src/build_analytical_views.py + sql/analytical_views.sql
        ▼
12 Reusable Analytical Views + sql/analysis_queries.sql
        ▲  reconcile_with_sql()
        │  src/metrics.py + src/run_metrics.py
data/processed/cleaned_orders.csv (independent Pandas/NumPy computation)
        │  (Future phases: baseline modelling, anomaly detection, Power BI)
```

*(All data is synthetic and anonymised; it does not represent actual Myntra data.)*

## 2. Role of the SQLite Database

`database/returns_radar.db` serves as the single structured analytical store for Returns Radar. It enforces schema types, conditional lifecycle invariants, and provenance metadata so downstream SQL analytics, Python scripts, and Power BI dashboards read from one consistent source without duplicating cleaning logic.

## 3. Database Creation & Atomic Ingestion Workflow

1. **Schema definition (`sql/schema.sql`):** Defines tables, `PRIMARY KEY`, column-level and cross-column `CHECK` constraints, and 15 single-column analytical indexes.
2. **Ingestion (`src/load_database.py`):**
   - Computes the SHA-256 checksum of `data/processed/cleaned_orders.csv` (read-only).
   - Creates a temporary database inside `database/`, enables `PRAGMA foreign_keys = ON`, and executes `sql/schema.sql`.
   - Converts missing values to SQL `NULL` (never placeholder strings) and `is_eligible_delivered` to `INTEGER` (`0`/`1`), preserving `pincode` as 6-digit `TEXT` and dates as ISO `YYYY-MM-DD` `TEXT`.
   - Inserts all records using **parameterised** `executemany` statements inside a single transaction, then inserts provenance into `dataset_metadata`.
   - Verifies row count, `PRAGMA integrity_check`, and `PRAGMA foreign_key_check`, closes the connection, and atomically replaces `database/returns_radar.db` via `os.replace()`. Any failure removes the temporary file so no partial database is ever left behind.
3. **Re-run safety:** Repeated invocations atomically rebuild the database from `cleaned_orders.csv`, preventing duplicate rows.

## 4. Main Table Structure

- **`order_items` (31 columns, `PRIMARY KEY: order_item_id`):** Exact cleaned order-item schema preserving `order_id`, 5 ISO date fields, product hierarchy (`brand`, `business_type`, `category`, `subcategory`, `style_id`, `sku`, `size`), anonymised customer fields (`customer_id`, `customer_cohort`, `customer_return_band`), geography (`city`, `pincode`), operations (`payment_mode`, `warehouse_id`), financials (`item_value`, `discount`, `quantity`), delivery/return lifecycle (`delivery_status`, `return_status`, `return_reason`, `return_reason_original`, `return_subreason`), and analytical flags (`is_eligible_delivered`, `cohort_maturity_status`).
- **`dataset_metadata` (9 columns, `PRIMARY KEY: dataset_name`):** Tracks `source_file`, `source_sha256`, `total_records`, `total_columns`, `data_as_of_date`, `observation_window_days`, `database_schema_version`, and `loaded_at_utc`.

## 5. Indexing Approach

Fifteen single-column B-tree indexes are created on `order_items` covering core slicing, grouping, and time-window columns: `brand`, `business_type`, `order_date`, `delivered_date`, `return_initiated_date`, `sku`, `style_id`, `customer_id`, `city`, `pincode`, `payment_mode`, `warehouse_id`, `delivery_status`, `return_status`, and `cohort_maturity_status`.

## 6. Data Integrity Strategy

- **Database-level enforcement:** `PRIMARY KEY` uniqueness, strict `CHECK` constraints (positive values, `discount < item_value`, `quantity = 1`, enum domains, ISO date formats, chronological ordering, delivery/return pairing, and cohort maturity alignment).
- **SQL audit suite (`sql/data_quality.sql`):** 14 standalone SQL checks verifying table contents directly against invariants and `dataset_metadata`.
- **Automated pytest verification (`tests/test_database.py`):** Tests schema parity, exact CSV-to-DB cell matching, metadata accuracy, index presence, constraint rejection, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and reproducible atomic reloads.

## 7. Analytical SQL Layer & Reusable Views (Phase 05)

- **View installer (`src/build_analytical_views.py` + `sql/analytical_views.sql`):** Idempotently creates/rebuilds 12 reusable SQLite views (`vw_overall_metrics`, `vw_brand_performance`, `vw_business_type_performance`, `vw_return_reason_distribution`, `vw_daily_return_activity`, `vw_monthly_return_performance`, `vw_category_performance`, `vw_sku_performance`, `vw_geographic_performance`, `vw_customer_performance`, `vw_payment_mode_performance`, `vw_warehouse_performance`) without altering base tables or source CSVs.
- **Query library (`sql/analysis_queries.sql`):** 12 organised analytical sections covering executive KPIs, brand/business-type performance, return reasons, daily/weekly/monthly time series, product hierarchy, geography (`city`/`pincode`), customer segments, payment mode, warehouses, data distributions, and descriptive business exploration.
- **Dynamic window governance:** All cohort return-rate calculations join `dataset_metadata` for `observation_window_days` (`30`), restrict denominators to `Mature` eligible delivered items (`is_eligible_delivered = 1`), keep completed (`Returned`) and open (`Return Initiated`) counts separate, guard division by zero via `NULLIF(..., 0)`, and separate daily return-initiation activity from cohort rates.

## 8. Python Analytics & Independent Reconciliation Layer (Phase 06)

- **Metrics engine (`src/metrics.py`):** Re-implements every SQL analytical view independently using Pandas and NumPy, reading `observation_window_days` and `data_as_of_date` dynamically from `dataset_metadata`. Includes reusable zero-safe mathematical utilities for percentage-point differences, relative percentage changes, return-rate reduction, and fix implementation percentage.
- **Execution & reconciliation (`src/run_metrics.py`):** Runs all Python metric functions, compares all 12 views against SQLite (`reconcile_with_sql()`, requiring exact integer equality and float tolerance `<= 0.01`), generates `reports/python_metrics_report.md`, and exits non-zero on critical reconciliation failures.
- **Dual-source validation (`tests/test_metrics.py`):** Verifies production totals, synthetic boundary fixtures (day-30 inclusion, day-31 exclusion, immature/Cancelled/RTO exclusion, zero-count categories, division-by-zero), and full 12-view SQL–Python parity.

## 9. Historical Baseline & Benchmarking Layer (Phase 07)

- **Configuration (`config/baseline_config.json`):** Stores scenario-independent window cutoff (`2026-10-09`), `minimum_sample_size` (`30`), `weighted_return_rate` method, `peer_group_exclude_self`, metadata-driven observation window, and refresh policy.
- **Baseline engine (`src/baseline.py`):** Reuses zero-safe math helpers from `src/metrics.py` and reads `dataset_metadata` directly from SQLite. Produces weighted baselines for platform, brand, business type, category, SKU, self-excluded peer groups, weekly historical cohorts (`baseline_weekly_metrics.csv`), and descriptive post-baseline comparisons (`baseline_comparisons.csv`), plus `reports/baseline_report.md`.
- **Validation (`tests/test_baseline.py`):** Verifies cutoff hygiene, day-30/31 window boundaries, weighted vs unweighted behavior, self-exclusion in peer benchmarks, sample-size flags, empty/zero-denominator safety, post-baseline comparisons, reproducibility, and immutability of raw/cleaned CSVs.

## 10. Multi-Dimensional Anomaly Detection Layer (Phase 08)

- **Configuration (`config/anomaly_config.json`):** Externalizes all thresholds, Z-score cutoffs, priority sample rules, 7-day rolling window, and 14-day period-comparison parameters with zero hardcoded entity or scenario names.
- **Detection engine (`src/anomaly_detection.py`):** Runs four complementary methods (threshold deviation, pooled two-proportion Z-test via `math.erfc`, weighted 7-day rolling cohort rate, and 14-day period-over-period change) across 11 dimensions (`brand`, `sku`, `brand_sku`, `warehouse`, `brand_warehouse`, `city`, `brand_city`, `pincode`, `brand_pincode`, `category`, `business_type`). Consolidates signals into `anomaly_detections.csv` alongside method-level audit file `anomaly_signals.csv` and daily rolling series `rolling_anomaly_metrics.csv`.
- **Independent validation harness (`src/validate_anomaly_coverage.py`):** Kept strictly separate from the detection engine; reads generated outputs to evaluate detection coverage against documented synthetic scenarios (`anomaly_validation.csv`).

## 11. Root Cause Analysis & Recommendations Layer (Phase 09)

- **Configuration (`config/root_cause_config.json`):** Stores generic evidence-strength thresholds, signal-only inclusion flag, supplemental parent-benchmark trigger (`n0 < 100`), and `Unverified` confirmed-root-cause policy with zero hardcoded entity/scenario names.
- **Engine (`src/root_cause_analysis.py`):** Consolidates priority-flagged and threshold/method signal-only records (deduplicating `sku` + `brand_sku` into `sku_canonical` while preserving all original `anomaly_id`s), computes expected/excess returns within non-overlapping partitions, evaluates `return_reason`, `return_reason_original` (separating `Late Delivery / Logistics` from `Changed Mind`), and `return_subreason`, ranks SKU/style/size/geo/warehouse/customer/payment contributors, classifies evidence strength, and produces functional-owner recommendations.
- **Outputs:** `root_cause_findings.csv`, `root_cause_contributors.csv`, `root_cause_evidence.csv`, `business_recommendations.csv`, and `reports/root_cause_analysis.md`.

## 12. Power BI Presentation Layer (Phase 10)

- **Data preparation (`src/prepare_dashboard_data.py`):** Produces 15 curated star-schema CSV tables (`6` dimensions, `9` facts) inside `dashboard/data/` with validated surrogate/natural keys, referential integrity, dynamic 30d window flags, zero PII, and exact KPI reconciliation against SQLite and Python.
- **Theme & specifications:** `dashboard/returns_radar_theme.json`, `docs/powerbi_data_model.md` (single-direction `1:*` relationships, inactive role-playing date links, intentionally disconnected heterogeneous tables), and `docs/powerbi_measures.md` (34 analytical DAX measures + 6 honest Page 5 placeholder measures).
- **Authoring status:** `dashboard/Returns_Radar.pbix` and `dashboard/screenshots/*.png` are marked **BLOCKED** pending local installation of Microsoft Power BI Desktop.

## 13. Brand Intervention & Action Tracker Layer (Phase 11)

- **Single source of truth (`tracker/brand_action_tracker.xlsx`):** 3-sheet Excel workbook (`Action Register`, formula-driven `Dashboard Summary`, `Instructions`; zero VBA macros) seeded from `data/processed/business_recommendations.csv` (`89` records starting strictly as `Pending Review` / `Proposed`, stable `ACT-XXXX` IDs keyed by `recommendation_id`).
- **Action tracker engine (`src/action_tracker.py`):** Enforces approval workflow, status transitions, ISO date chronology, append-only `tracker/action_history.csv` audit logging for Python-driven updates, edit preservation across regeneration, and atomic Excel replacement.
- **CSV & Power BI synchronisation (`src/sync_action_tracker.py`):** Validates the Excel master and exports `tracker/brand_action_tracker.csv`, `tracker/action_tracker_summary.csv`, `dashboard/data/FactActions.csv`, and `dashboard/data/FactActionSummary.csv`.

## 14. Intervention Impact Measurement Layer (Phase 12)

- **Configuration (`config/impact_config.json`):** Externalises `measurement_window_days` (`30`), `wash_in_days` (`0`), minimum pre/post samples (`30`/`30`), metadata-driven `data_snapshot_date` and `return_observation_window_days`, eligibility flags, and `benchmark_method` (`comparable_pre_post_cohort_rate`).
- **Action-tracker schema extension (`42 → 45` columns):** Adds human-entered `intervention_effective_date` (kept blank until confirmed) and system-maintained `impact_measurement_status` and `impact_last_calculated_date`.
- **Measurement engine (`src/impact_measurement.py`):** Evaluates eligibility, resolves structured segments without platform fallbacks, constructs non-overlapping pre `[D - W, D - 1]` and post `[D + wash_in, D + wash_in + W - 1]` windows, checks post-cohort maturity (`post_end + obs_days <= data_as_of_date`), flags overlapping same-issue/same-segment windows as `Attribution Confounded`, reuses zero-safe comparison helpers from `src/metrics.py`, and keeps `Implementation Rate = Unavailable` when zero actions are approved.
- **Runner & tracker sync (`src/run_impact_measurement.py`):** Produces `data/processed/intervention_impact.csv`, `data/processed/impact_summary.csv`, `data/processed/impact_measurement_details.csv`, `dashboard/data/FactInterventionImpact.csv`, `dashboard/data/FactImpactSummary.csv`, and `reports/impact_measurement_report.md`, updates only system-maintained impact fields inside `tracker/brand_action_tracker.xlsx`, and invokes `src/sync_action_tracker.py`. Exits `0` cleanly when zero interventions are eligible.
