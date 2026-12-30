# Metric Dictionary

*Status: Updated in Phase 12 (Intervention Impact Measurement Definitions added)*

> **Synthetic Data Disclaimer:** All metrics operate on synthetic, anonymised e-commerce data (`database/returns_radar.db`) and do **not** represent actual Myntra data.

## 1. Foundational Data-Layer Definitions (Phase 03–04)

| Field / Concept | Grain | Definition / Rule | Data Source | Notes |
| --- | --- | --- | --- | --- |
| `is_eligible_delivered` | Order item | `1` when `delivery_status = 'Delivered'`; `0` for `Cancelled` and `RTO`. | `order_items` | Excludes pre-delivery cancellations and RTO shipments from delivered denominators. |
| `return_status` | Order item | `Returned` (completed), `Return Initiated` (open), `Not Returned`, `Not Applicable`. | `order_items` | Completed and open returns remain separate unless explicitly summed for in-window cohort rate. |
| `return_reason` | Order item | Standardised 6 categories: `Size/Fit`, `Product Quality`, `Image Mismatch`, `Wrong Product Delivered`, `Damaged Product`, `Other`. | `order_items` | Raw value preserved in `return_reason_original`; NULL for non-returned items. |
| `data_as_of_date` | Snapshot | Fixed `2026-12-30` (distinct from `max(return_completed_date)`). | `dataset_metadata` | Anchor date for cohort maturity. |
| `observation_window_days` | Snapshot | `30` days from `delivered_date`. | `dataset_metadata` | Retrieved dynamically in SQL views rather than hardcoded. |
| `cohort_maturity_status` | Order item | `Mature` if `is_eligible_delivered = 1` and `delivered_date + 30 days <= data_as_of_date`; `Immature` if `> data_as_of_date`; `Not Applicable` otherwise. | `order_items` | Separates mature cohort observation from daily return activity. |

## 2. SQL Analytical Metrics (Phase 05)

| Metric | SQL Formula | Denominator / Scope | View(s) | Notes |
| --- | --- | --- | --- | --- |
| Total Orders | `COUNT(DISTINCT order_id)` | All order items | `vw_overall_metrics`, `vw_payment_mode_performance` | Unique orders (multi-item orders counted once). |
| Eligible Delivered Items | `SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END)` | Delivered items only | All summary views | Excludes `Cancelled` and `RTO`. |
| Mature Delivered Items | `SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END)` | Mature delivered cohort (`delivered_date <= 2026-11-30`) | All summary views | Standard cohort return-rate denominator. |
| Return Initiations (All) | `COUNT(*)` where `is_eligible_delivered = 1 AND return_initiated_date IS NOT NULL` | All delivered cohorts | `vw_overall_metrics`, `vw_daily_return_activity`, `vw_monthly_return_performance` | Operational count — **not** a cohort return rate. |
| Completed Returns | `SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END)` | Separate lifecycle count | All summary views | Available both `*_in_window` and `*_all`. |
| Open Return Requests | `SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END)` | Separate lifecycle count | All summary views | Available both `*_in_window` and `*_all`. |
| Returned Items Within 30-Day Window | `is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' AND return_initiated_date IS NOT NULL AND date(return_initiated_date) <= date(delivered_date, '+' \|\| observation_window_days \|\| ' days')` | Mature delivered cohort | All cohort views | Includes both `Returned` and `Return Initiated`; excludes `Cancelled`, `RTO`, `Immature`, and >30-day initiations. |
| Cohort Return Rate (%) | `ROUND(100.0 * returned_in_window / NULLIF(mature_delivered_items, 0), 2)` | `mature_delivered_items` | All cohort views | Safe `NULLIF` returns `NULL` when denominator is `0` (e.g., `2026-12`). |
| Return Reason Share (%) | `ROUND(100.0 * reason_returned_in_window / NULLIF(total_returned_in_window, 0), 2)` | Total mature in-window returns | `vw_return_reason_distribution` | Calculated across the 6 standardised categories. |
| Return Rate Difference (pp) | `ROUND(slice_raw_rate_pct - platform_raw_rate_pct, 2)` | Percentage points vs overall mature platform rate | Brand, business type, SKU, city, payment, warehouse views | **Descriptive comparator only** — formal historical baseline modelling is deferred to Phase 07. |

*Formal historical baselines, anomaly thresholds/scores, and impact-measurement KPIs will be documented in Phases 07+.*

## 3. Python Metrics & Comparison Utilities (Phase 06 — `src/metrics.py`)

All Python analytical functions mirror the exact SQL definitions in Section 2 using `observation_window_days` loaded from `dataset_metadata`:

- **Core parity functions:** `calculate_executive_metrics`, `calculate_brand_performance`, `calculate_business_type_performance`, `calculate_return_reason_distribution`, `calculate_product_performance`, `calculate_geographic_performance`, `calculate_customer_performance`, `calculate_payment_performance`, `calculate_warehouse_performance`, `calculate_return_activity`, `calculate_monthly_performance`.
- **Comparison & future impact utilities (zero-denominator safe, return `None`):**
  - `calculate_percentage(numerator, denominator)` → `(numerator / denominator) × 100`
  - `calculate_percentage_point_change(before_pct, after_pct)` → `after_pct - before_pct` (absolute `pp` change — **distinct** from relative `%` change)
  - `calculate_relative_change_pct(before_pct, after_pct)` → `((after_pct - before_pct) / before_pct) × 100`
  - `calculate_return_rate_reduction_pct(before_rate_pct, after_rate_pct)` → `((before_rate_pct - after_rate_pct) / before_rate_pct) × 100`
  - `calculate_fix_implementation_pct(implemented_fixes, total_planned_fixes)` → `(implemented_fixes / total_planned_fixes) × 100`

## 4. Historical Baseline & Benchmarking Definitions (Phase 07 — `src/baseline.py`)

| Metric / Concept | Formula / Rule | Scope | Notes |
| --- | --- | --- | --- |
| Historical Reference Window | `delivered_date` from `AUTO` (`2026-09-04`) to `2026-10-09` (inclusive) | Mature eligible delivered items | Configured in `config/baseline_config.json`; strictly excludes orders dated `>= 2026-10-10` (earliest injected scenario). |
| Weighted Baseline Return Rate (%) | `sum(returned_in_window) / sum(mature_delivered_items) × 100` | Platform, brand, business type, category, SKU | Never uses unweighted averages of segment percentages; includes completed and open returns inside 30 days. |
| Brand / Business-Type / Category / SKU Baseline | Weighted baseline within each dimension over historical window | `data/processed/baseline_metrics.csv` | Reports `completed_returns_in_window`, `open_returns_in_window`, `diff_from_platform_pp`, and sample-size status. |
| Peer-Group Benchmark (%) | Weighted historical return rate of **other brands** in the same `business_type` (`brand != target_brand`) | Brand-level (`peer_group_exclude_self = true`) | Reported unavailable if peer volume `< minimum_sample_size`. |
| Minimum Sample Size | `>= 30` mature delivered items → `Sufficient Sample`; `< 30` → `Insufficient Sample` | All baseline segments | Illustrative project assumption, not an actual Myntra threshold. Insufficient segments are retained and flagged. |
| Weekly Historical Cohort Rate (%) | Monday–Sunday weeks grouped by `delivered_date` within baseline window | `data/processed/baseline_weekly_metrics.csv` | Partial boundary weeks flagged (`is_partial_week = True`); distinct from weekly initiation activity. |
| Post-Baseline Comparison | Mature cohorts with `delivered_date > 2026-10-09` vs historical baseline (`diff_pp`, `relative_change_pct`) | `data/processed/baseline_comparisons.csv` | **Descriptive only** — formal anomaly detection belongs to Phase 08. |

## 5. Anomaly Detection Metrics & Classifications (Phase 08 — `src/anomaly_detection.py`)

| Metric / Rule | Formula / Threshold (`config/anomaly_config.json`) | Notes |
| --- | --- | --- |
| Threshold Deviation (`diff_pp`) | `current_rate_pct - historical_baseline_pct` (`>= +3.0 pp`, `n0 >= 30`, `n1 >= 30`) | Business-practicality check; complements statistical testing. |
| Two-Proportion Z-Score | `(p1 - p0) / sqrt(p_pool * (1 - p_pool) * (1/n0 + 1/n1))` | Pooled normal approximation; returns `None` if zero SE or invalid sample. |
| Two-Sided P-Value | `math.erfc(abs(z) / sqrt(2))` | Exact normal approximation without SciPy; sparse-sample limits apply. |
| Weighted 7-Day Rolling Rate (%) | `rolling_7d_sum(returns) / rolling_7d_sum(mature_delivered) × 100` (`min n = 30`) | Grouped by `delivered_date`; distinct from daily return-initiation activity. |
| 14-Day Period-over-Period Change | Latest 14d mature delivered cohort vs preceding 14d (`>= +3.0 pp` AND `>= +20%` rel., `n >= 30` each) | Short-window sensitivity check. |
| Priority Classification | Highest-to-lowest: **Critical** (`>=10 pp, z>=4.0, n1>=100`), **High Priority** (`>=5 pp, z>=3.0, n1>=50`), **Watchlist** (`>=3 pp, z>=2.0, n1>=30`), **Normal**, **Not Evaluated** (`n0<30` or `n1<30`) | Illustrative project thresholds; insufficient data is never classified `Normal`. |

## 6. Root Cause & Excess-Return Metrics (Phase 09 — `src/root_cause_analysis.py`)

| Metric / Concept | Formula / Definition | Notes |
| --- | --- | --- |
| Expected Returns | `curr_delivered_n1 × (benchmark_rate_pct / 100)` | Uses same historical benchmark selected by Phase 08 where available. |
| Excess Returns | `curr_returned_x1 - expected_returns` | Can be positive (above benchmark) or negative (below benchmark). |
| Positive Excess Returns | `max(0, excess_returns)` | Used to rank contributors by business impact rather than rate alone. |
| Excess Return Contribution (%) | `(contributor_positive_excess / sum_partition_positive_excess) × 100` | Calculated strictly within non-overlapping partitions — never summed across overlapping dimensions. |
| Reason-Specific Analysis | Standardised 6 categories + `return_reason_original` + `return_subreason` | Preserves `Late Delivery / Logistics` separately from `Changed Mind` inside `Other`. |
| Evidence Strength | `Strong` / `Moderate` / `Limited` / `Insufficient Supporting Evidence` | Driven by `config/root_cause_config.json` (sample size, `diff_pp`, `z_score`, reason share, positive excess). |
| Contributor Ranking | Ordered by `positive_excess_returns`, `curr_returned_x1`, `diff_pp` | Ranked strictly within `(issue_id, dimension)` partitions. |

## 7. Action Tracking & Implementation Metrics (Phase 11 — `src/action_tracker.py`)

| Metric | Definition / Formula | Notes |
| --- | --- | --- |
| Agreed Actions | Count where `approval_status = 'Approved'` | Excludes `Pending Review`, `Rejected`, and `Deferred`. |
| Completed Actions | Count where `approval_status = 'Approved'` AND `action_status = 'Resolved'` | Requires `resolved_date` and `resolution_notes`. |
| Implementation Rate (%) | `(Completed Actions / Agreed Actions) × 100` | Reports `Unavailable` (`None`) when `Agreed Actions = 0` — never `0%`. |
| Outstanding Actions | `total_actions - resolved_actions - cancelled_actions` | Issue-level count in `FactActionSummary.csv`. |
| Issue-Level Action Status | Per `issue_id`: total, approved, in-progress, resolved, blocked, cancelled, and outstanding actions | Avoids double-counting multi-action issues. |

## 8. Intervention Impact Measurement Definitions (Phase 12 — `src/impact_measurement.py`)

| Metric / Concept | Formula / Rule | Notes |
| --- | --- | --- |
| `intervention_effective_date` (`D`) | Human-entered operational go-live date (`YYYY-MM-DD`) | Never inferred from detection, approval, start, or resolution dates. |
| Pre-Intervention Window | `[D - W, D - 1]` inclusive (`W = measurement_window_days = 30`) | Requires `pre_start >= min(delivered_date)` and mature eligible delivered items with returns within 30 days. |
| Post-Intervention Window | `[D + wash_in, D + wash_in + W - 1]` (`wash_in = 0`) | Requires `post_start <= max(delivered_date)` and full maturity (`post_end + obs_days <= data_as_of_date`). |
| Pre- / Post-Intervention Return Rate (%) | `(In-window Return Initiations / Mature Eligible Delivered Items) × 100` | Counts `Returned` and `Return Initiated` separately while summing for cohort rate; excludes `Cancelled`, `RTO`, `Immature`, and >30-day initiations. |
| Absolute Change (`pp`) | `post_return_rate_pct - pre_return_rate_pct` | Negative values indicate lower post-intervention return rate; never confused with relative `%` change. |
| Relative Change (%) | `((post_return_rate_pct - pre_return_rate_pct) / pre_return_rate_pct) × 100` | Returns `None` / blank when `pre_return_rate_pct = 0`. |
| Relative Reduction (%) | `((pre_return_rate_pct - post_return_rate_pct) / pre_return_rate_pct) × 100` | Positive values indicate relative reduction; `None` / blank when `pre_return_rate_pct = 0`. |
| Implementation Rate (%) | `(Approved & Resolved Actions / Total Approved Actions) × 100` | Reports `Unavailable` when `Total Approved Actions = 0` — never `0%`. |
| Weighted Aggregate Pre/Post Rate (%) | `sum(returned_items) / sum(delivered_items) × 100` across `Measured` rows only | Excludes `Attribution Confounded`, immature, and insufficient-sample actions; `Unavailable` when `0` measured. |
| Measurement Statuses (11) | `Awaiting Approval`, `Awaiting Intervention`, `Awaiting Pre-Intervention Data`, `Awaiting Post-Intervention Data`, `Awaiting Cohort Maturity`, `Insufficient Sample`, `Invalid Measurement Window`, `Unsupported Segment`, `Attribution Confounded`, `Ready for Measurement`, `Measured` | Prevents fabricated numbers or silent platform fallbacks. |
