# Assumptions

*Status: Updated in Phase 12 (Intervention Impact Measurement Assumptions added)*

## 1. Synthetic Data & Scope Boundary

- Returns Radar uses **100% synthetic, simulated e-commerce data** generated deterministically (`src/generate_data.py`, seed `42`). It does **not** represent actual Myntra data or any real retailer's operations.
- Four controlled anomaly scenarios (Size/Fit, Product Quality, Image Mismatch, Geographic) are deliberately injected into fictional brands (`Aarambh Apparel`, `VerveThread`, `KalaWeave`, `SolStride`) for analytical demonstration.
- All customer identifiers are anonymised (`CUST-00001`–`CUST-04200`); no PII is stored.

## 2. Grain & MVP Simplifications

- **Order-item grain:** Each row represents one unique `order_item_id`. Multiple items may share an `order_id` with consistent order-level attributes.
- **Single-unit MVP quantity:** Following the Phase 03 inspection, `quantity` is fixed at `1` for every order-item record in the MVP dataset so unit-level and item-level counts align unambiguously.
- **Non-delivered exclusions:** `Cancelled` (pre-shipment, no `shipped_date`/`delivered_date`) and `RTO` (shipped, never delivered) are flagged `is_eligible_delivered = False` and excluded from delivered eligibility.

## 3. Return-Reason Standardisation

- Raw primary return reasons are preserved verbatim in `return_reason_original`.
- `return_reason` maps source labels transparently into six standard categories: `Size/Fit`, `Product Quality`, `Image Mismatch`, `Wrong Product Delivered`, `Damaged Product`, and `Other` (`Changed Mind` and `Late Delivery / Logistics`).
- Granular detail remains in `return_subreason`.

## 4. Observation Window & Cohort Maturity

- **Fixed snapshot date (`DATA_AS_OF_DATE`):** `2026-12-30`. This is intentionally **not** derived from `max(return_completed_date)`.
- **Return observation window:** `30` days from `delivered_date`.
- **Mature vs. Immature classification:**
  - `Mature`: eligible delivered item where `delivered_date + 30 days <= DATA_AS_OF_DATE` (`delivered_date <= 2026-11-30`).
  - `Immature`: eligible delivered item where `delivered_date + 30 days > DATA_AS_OF_DATE` (`delivered_date >= 2026-12-01`).
  - `Not Applicable`: `Cancelled` and `RTO` records.
- **Separation from daily return activity:** Cohort maturity evaluates whether a delivered item's full 30-day return window has elapsed; it is distinct from tracking operational daily return-initiation or return-completion volume. Immature cohorts must be excluded from mature cohort return-rate calculations in later phases to avoid right-censoring bias.

## 5. Historical Baseline & Benchmarking Assumptions (Phase 07)

- **Historical reference window:** `2026-09-04` to `2026-10-09` (`delivered_date`, inclusive; `36` calendar days).
- **Cutoff rationale:** Direct inspection of `src/generate_data.py` confirmed anomaly windows are triggered by `order_date`, with the earliest scenario starting `2026-10-10` and minimum `ship_lag + transit_days = 3` days (`0` orders with `order_date >= 2026-10-10` have `delivered_date <= 2026-10-09`; earliest affected delivery is `2026-10-13`).
- **Observation window:** `30` days from `delivered_date`, read dynamically from `dataset_metadata` (`data_as_of_date = 2026-12-30`).
- **Sample-size assumption:** `minimum_sample_size = 30` mature delivered items is an illustrative project convention, not an actual Myntra business threshold. Insufficient segments are retained and flagged rather than silently deleted.
- **Peer-group exclusion:** Each brand's peer benchmark strictly excludes the brand itself (`peer_group_exclude_self = true`).
- **Baseline refresh policy:** `recalculate_on_dataset_refresh` (configured in `config/baseline_config.json`, containing no anomalous brand names or scenario labels).
- **Synthetic baseline limitation:** A 36-day synthetic reference window does not capture annual seasonality, festive sale surges, or multi-year category shifts.

## 6. Anomaly Detection Assumptions & Limitations (Phase 08)

- **Illustrative thresholds:** `config/anomaly_config.json` parameters (`3/5/10 pp`, `z = 2/3/4`, `n = 30/50/100`, 7-day rolling window, 14-day period comparison) are illustrative project conventions, not actual Myntra operational rules.
- **Normal-approximation limits:** The pooled two-proportion Z-test assumes adequately large expected counts; sparse SKU or pincode slices have wide standard errors and low power against self-baselines.
- **Multiple comparisons:** Evaluating hundreds of segments across 11 dimensions without false-discovery-rate (Bonferroni/BH) adjustment increases the expected number of false-positive `Watchlist` flags; return-reason concentration and cross-method corroboration help separate genuine issues from chance noise.
- **Baseline limitations:** A 36-day clean reference window (`2026-09-04` to `2026-10-09`) increases sampling variance in small self-baselines (such as individual SKUs with `n0 ≈ 44–54`).
- **Minimum sample requirements:** Segments with `n0 < 30` or `n1 < 30` are labelled `Not Evaluated` rather than `Normal`.
- **Synthetic data caveat:** Findings reflect simulated distributions and do not represent real-world retail performance or confirmed root causes.

## 7. Root Cause Analysis & Recommendation Assumptions (Phase 09)

- **Correlation vs. causation:** Elevated return rates, dominant reasons, or geographic/warehouse concentrations establish observed patterns and probable operational hypotheses — never confirmed root causes without independent operational evidence.
- **Confirmed root cause policy:** Remains `Unverified` across all synthetic findings.
- **No supplier data:** The dataset includes `warehouse_id` only; supplier-specific causes cannot be confirmed or invented.
- **Overlapping contributors:** Excess returns across `brand`, `sku`, `style`, `warehouse`, and `city` overlap on the same physical orders and must never be summed across dimensions.
- **Benchmark & sample limitations:** Sparse historical SKU baselines (`n0 < 100`) carry supplemental parent-category z-scores logged separately without replacing primary SKU benchmarks.
- **Recommendation safeguards:** Actions assign functional owners only (no invented employee names), never label customer groups as fraudulent, and avoid punitive customer bans or automatic COD restrictions.

## 8. Action Tracking & Governance Assumptions (Phase 11)

- **Initial proposals only:** All 89 actions start as `Pending Review` / `Proposed`.
- **Human governance required:** Approval decisions, `assigned_owner` names, and `target_date` commitments require explicit human input — none are auto-generated.
- **Explicit measurement windows:** Pre-intervention metrics require an explicit pre-period established after approval; post-intervention metrics require mature outcome cohorts (Phase 12). Historical baselines are never copied automatically into `pre_return_rate_pct`.
- **Action status ≠ impact:** Marking an action `Resolved` confirms operational completion only; it does not prove return-rate reduction.
- **Audit trail limitation:** Direct manual Excel edits cannot emit individual row-level events into `tracker/action_history.csv`.

## 9. Intervention Impact Measurement Assumptions & Limitations (Phase 12)

- **Configurable window assumptions:** `measurement_window_days = 30`, `wash_in_days = 0`, and minimum sample sizes (`30` pre, `30` post) in `config/impact_config.json` are illustrative project assumptions — not actual Myntra business rules.
- **Metadata-driven maturity:** The 30-day return observation window and `data_as_of_date` (`2026-12-30`) come directly from `dataset_metadata`; an intervention's post-period is mature only when `post_period_end + 30 days <= data_as_of_date`.
- **Human-confirmed effective date:** `intervention_effective_date` is never derived from detection, recommendation, approval, start, or resolution dates.
- **No silent fallbacks or fabricated results:** Unapproved, unresolved, incomplete, immature, insufficient-sample, or unsupported segments never receive fabricated impact rates; `implementation_rate_pct` reports `Unavailable` when zero actions are approved.
- **Correlation vs. causation:** Descriptive pre/post cohort comparisons cannot prove causality because of seasonality, order-volume shifts, customer/product/geographic mix changes, and concurrent interventions.
- **Overlap & confounding detection:** Actions sharing the same `issue_id` or physical canonical segment key across overlapping `[pre_start, post_end]` windows are flagged **`Attribution Confounded`**; cross-dimension overlaps (e.g., a brand-level action overlapping a brand-SKU action) remain an analytical review consideration outside exact-key matching.
- **Synthetic data caveat:** Underlying transactions are 100% synthetic and anonymised; zero actual interventions have been executed in this demonstration dataset.

## 10. Known Limitations

- Synthetic distributions (order cadence, return propensity bands, carrier timings, regional routing) simplify real-world seasonality, exchanges, partial refunds, and multi-warehouse split shipments.
- Actual before-and-after impact values and Power BI `.pbix`/screenshot deliverables remain pending real intervention execution and local Microsoft Power BI Desktop installation.
