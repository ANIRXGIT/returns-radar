# Returns Radar — Final Project Audit Report

**Phase:** 13 — Final Integration, Quality Assurance and Portfolio Preparation  
**Audit Date:** `2026-12-30`  
**Project Directory:** `<PROJECT_ROOT>`

> **Verdict Legend:** `PASS` | `FAIL` | `BLOCKED` | `NOT APPLICABLE`  
> *`BLOCKED` items are never reported as `PASS`. All data is **synthetic and anonymised** — not actual Myntra data.*

---

## SECTION A: Project Overview — `PASS`
Returns Radar implements a complete 12-phase Business Analytics workflow (`Data Generation → Cleaning → SQLite → SQL Views → Python Metrics → Baselines → Anomaly Detection → Root Cause Analysis → Power BI Data Package → Action Tracking → Impact Measurement`) inside a self-contained, reproducible repository.

## SECTION B: Repository Inventory — `PASS`
- Pre-Phase-13 inventory: `108` publishable files (`16.61 MB`, excluding `.venv`, `__pycache__`, `.pytest_cache`, `.git`).
- Largest file: `database/returns_radar.db` (`5,644,288` bytes ≈ `5.38 MB`), well under GitHub's `100 MB` file limit.
- Phase 13 adds `docs/runbook.md` and `4` audit reports (`final_pytest_report.md`, `final_metric_reconciliation.md`, `final_project_audit.md`, `project_status.md`) plus updates to `docs/methodology.md` and `README.md`.

## SECTION C: Python Environment — `PASS`
- Project-local `.venv`: Python `3.13.0`, `pip 24.2`, SQLite `3.45.3`.
- Verified packages: `pandas 3.1.2`, `numpy 2.6.0`, `matplotlib 3.11.2`, `jupyter 1.1.1`, `pytest 9.2.0`, `openpyxl 3.1.5`.
- Global Python untouched; no unnecessary frameworks installed.

## SECTION D: Data Generation Integrity — `PASS`
- `data/raw/orders.csv` SHA-256: `63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB` (**exact match**).
- Shape: `10,000 × 28`; `10,000` unique `order_item_id`; `6,981` unique orders; `10` brands; `80` SKUs; `12` cities; `5` warehouses; deterministic `SEED = 42`.
- Zero PII-named columns; customer IDs strictly match `^CUST-\d{5}$`.

## SECTION E: Data Cleaning Integrity — `PASS`
- `data/processed/cleaned_orders.csv` SHA-256: `7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8` (**exact match**).
- Shape: `10,000 × 31`; `0` quarantined records; `31` aligned rows in `data/reference/data_dictionary.csv`.
- `order_date`: `2026-09-01`–`2026-11-29`; `delivered_date`: `2026-09-04`–`2026-12-08`; `quantity` unique values: `[1]`.
- Return initiation lags in production span `1`–`10` days (`day30 = 0`, `day31 = 0`, `>30 = 0`); day-30 inclusion / day-31 exclusion rules are validated via synthetic fixtures across SQL, Python, baseline, and impact tests.

## SECTION F: SQLite Database Integrity — `PASS`
- File: `database/returns_radar.db` (`5,644,288` bytes, SQLite `3.45.3`).
- Tables: `order_items` (`10,000 × 31`, `10,000` unique PKs) and `dataset_metadata` (`orders_cleaned`, `data_as_of_date = 2026-12-30`, `observation_window_days = 30`, `schema_version = 1.0.0`, `source_sha256` matches `cleaned_orders.csv`).
- `15` single-column indexes and `12` analytical views verified.
- `PRAGMA integrity_check = [('ok',)]`; `PRAGMA foreign_key_check = []`.
- `sql/data_quality.sql`: **`14/14 PASS`**; `sql/analysis_queries.sql`: **`31/31 SELECTs` executed cleanly**.

## SECTION G: SQL-Python-Dashboard Reconciliation — `PASS`
- See full matrix in [final_metric_reconciliation.md](final_metric_reconciliation.md).
- Overall KPIs match identically across SQL, Python, and `FactOrderItems.csv` (`6,981` orders, `10,000` items, `8,916` eligible delivered, `8,508` mature, `408` immature, `507` Cancelled, `577` RTO, `1,349` returned in 30d mature [`1,191` completed + `158` open], `15.86%` overall cohort return rate).
- All `12/12` views pass `reconcile_with_sql` (`max_pct_diff = 0.0`, `discrepancies = 0`).
- `pincode` (`36` rows) matches between Python and Dashboard (`0` diff); SQLite `vw_geographic_performance` intentionally operates at `city` grain (`12` rows).

## SECTION H: Historical Baseline Validation — `PASS`
- Cutoff (`config/baseline_config.json`): `2026-09-04`–`2026-10-09`; **`0`** orders with `order_date >= 2026-10-10` leaked into the baseline.
- Independent platform baseline: **`509 / 3,438 = 14.81%`** (exact CSV match).
- Brand baselines match independent recomputation (`max_n_diff = 0`, `max_r_diff = 0`, `max_pp_diff = 0.0`).
- Peer-group self-exclusion (`peer_delivered_items` / `peer_returned_in_window`): **`PASS`** for all `10/10` brands.
- `112` baseline rows (`80` SKU, `8` marked `Insufficient Sample`); `102` comparison rows (platform post-baseline: `840 / 5,070 = 16.57%`, `+1.76 pp`, `+11.91%` relative; `3,438 + 5,070 = 8,508`); `6` weekly rows (`2` partial weeks).

## SECTION I: Anomaly Detection Validation — `PASS`
- `764` segment rows across `11` dimensions: `Not Evaluated: 403`, `Normal: 329`, `Watchlist: 25`, `High Priority: 5`, `Critical: 2`.
- `216` method signals (`threshold: 146`, `z_score: 32`, `rolling_7d: 21`, `period_change_14d: 17`); `88` rolling days (`21` flagged).
- Independent coverage (`src/validate_anomaly_coverage.py`, separated from detection engine): Scenarios B, C, D **`DETECTED`**; Scenario A (`3` SKUs) `SIGNAL_ONLY_BELOW_PRIORITY` (`threshold` triggered, `z = 1.54–1.66` on sparse self-baselines).
- Hardcoded entity/scenario scan across `anomaly_config.json`, `anomaly_detection.py`, `root_cause_config.json`, `root_cause_analysis.py`, `impact_config.json`, `impact_measurement.py`: **`0` hits**.

## SECTION J: Root Cause Analysis Validation — `PASS`
- `124` canonical issues (`27` priority-flagged [`2` Crit, `5` High, `20` Watchlist], `97` signal-only), `33` `sku_canonical` merged rows preserving all original IDs.
- `8,582` contributor rows, `772` evidence rows, `89` business recommendations (`89` unique `recommendation_id`, `0` invalid `issue_id` FK).
- Evidence strength: `Moderate: 98`, `Strong: 15`, `Limited: 7`, `Insufficient: 4`.
- **`confirmed_root_cause`:** `124/124` remain `Unverified (requires independent operational evidence)`.

## SECTION K: Action Tracker Validation — `PASS`
- Excel master (`tracker/brand_action_tracker.xlsx`): `89 × 45` cols (extended cleanly in Phase 12 from `42` cols; zero VBA macros).
- Unique `action_id`: `89/89`; valid `recommendation_id`: `89/89`; valid `issue_id`: `89/89`.
- Statuses: `89` `Pending Review` / `Proposed`, `0` approved, `0` resolved, `0` `assigned_owner`, `0` `intervention_effective_date`, `89` `Awaiting Approval`.
- `excel == csv == FactActions`: **`True`**. `action_tracker_summary`: `23` rows; `FactActionSummary`: `89` rows; `action_history`: `0` rows.
- `validate_action_records`: **`0` errors**; `validate_recommendation_links`: **`0` errors**; `implementation_rate`: `Unavailable`.

## SECTION L: Impact Measurement Validation — `PASS` (Actual Outcomes: `NOT APPLICABLE / UNAVAILABLE`)
- `intervention_impact.csv` (`89 × 26`), `impact_summary.csv` (`16` rows), `impact_measurement_details.csv` (`0` rows).
- Dashboard parity (`FactInterventionImpact == processed`, `FactImpactSummary == processed`): **`True`**.
- Non-null impact rate/change cells: **`0`** (zero fabrication).
- Eligibility/readiness: `89` `Awaiting Approval`, `0` approved, `0` resolved, `0` eligible, `0` measured, `implementation_rate_pct = Unavailable`, weighted pre/post rates = `Unavailable`.
- Script exits `0` cleanly with zero eligible interventions.

## SECTION M: Power BI Readiness — Data/Specs `PASS` | `.pbix` & Screenshots `BLOCKED`
| Component | Status | Notes |
| --- | --- | --- |
| `19` curated CSVs in `dashboard/data/` (`6` dims + `13` facts) | `PASS` | `0` duplicate PKs, `0` null PKs, `0` missing FKs |
| Theme JSON (`dashboard/returns_radar_theme.json`) | `PASS` | `Returns Radar Enterprise Theme`, `9` colours |
| Data model & DAX docs (`powerbi_data_model.md`, `powerbi_measures.md`) | `PASS` | Single-direction `1:*`, no M:N, honest Page 5 formulas |
| Actual `.pbix` (`dashboard/Returns_Radar.pbix`) | **`BLOCKED`** | `PBIDesktop.exe` not installed (`Program Files`, `x86`, `PATH`, Appx, Uninstall registry checked) |
| `5` PNG screenshots (`dashboard/screenshots/*.png`) | **`BLOCKED`** | Requires Microsoft Power BI Desktop |

## SECTION N: GitHub Repository Hygiene — `PASS`
- `.venv/`, `__pycache__/`, `.env`, `*-wal`, `*-shm`, `~$*` all confirmed **ignored** by `git check-ignore`.
- `database/returns_radar.db`, `tracker/brand_action_tracker.xlsx`, theme JSON, configs, source, SQL, CSVs, and future `.pbix`/`.png` confirmed **publishable**.
- Zero temp/lock/env files on disk; zero accidental secrets or credentials found in repo-wide pattern scan.
- Local Git state: unborn branch `master`, **`0` commits**, **`0` remotes**.

## SECTION O: Documentation Quality — `PASS`
- Updated `docs/methodology.md` (was a Phase 01 placeholder) and created `docs/runbook.md`.
- `README.md`, `docs/architecture.md`, `docs/assumptions.md`, `docs/metric_dictionary.md`, `docs/powerbi_data_model.md`, `docs/powerbi_measures.md` consistently document metrics, limitations, synthetic-data disclaimers, and the Power BI blocker.
- Minor note: `requirements.txt` line 2 retains a harmless Phase 01 comment (`# Note: Dependencies are not installed in Phase 01.`) — package list itself is exact.

## SECTION P: End-to-End Reproducibility — `PASS`
- Complete 12-step execution order, manual-edit safety warnings, checksum checks, and recovery procedures documented in [docs/runbook.md](file:///D:/RETURNS%20RADAR,%20BA%20PROJECT/returns-radar/docs/runbook.md).
- Production raw/cleaned datasets and user-editable Excel tracker were left untouched during audit.

## SECTION Q: Automated Test Results — `PASS`
- `.\.venv\Scripts\pytest.exe -v`: **`136 passed in 32.28s`**, `0` failed, `0` skipped, `0` warnings, exit code `0` (`10` test modules). Details in [final_pytest_report.md](final_pytest_report.md).

## SECTION R: Known Limitations
1. **Synthetic data:** Simulated `90`-day order window (`2026-09-01`–`2026-11-29`) does not represent real retail seasonality, exchanges, partial refunds, or actual Myntra data.
2. **Short baseline & sparse SKUs:** `36`-day clean historical period (`2026-09-04`–`2026-10-09`); `8/80` SKUs have `< 30` historical items; Scenario A SKUs hit `z = 1.54–1.66` on sparse self-baselines.
3. **Statistical caveats:** Normal-approximation Z-test limits on small slices; no FDR/Bonferroni correction across `11` overlapping dimensions.
4. **Non-causal RCA & impact:** Correlations do not prove root causes (`confirmed_root_cause = Unverified`), and pre/post comparisons are descriptive; cross-dimension intervention overlaps require manual review.
5. **External blockers:** No Power BI Desktop installation (`.pbix`/screenshots `BLOCKED`); zero approved/completed interventions (actual impact `UNAVAILABLE`).
6. **Excel audit trail:** Direct manual edits in Excel cannot emit row-level events into `action_history.csv`.

## SECTION S: Final Acceptance Assessment

| Gate | Status |
| --- | --- |
| Analytical & Engineering Pipeline (Phases 01–09, 11, 12 engine, 13 QA) | **`PASS`** |
| Full Pytest Acceptance Gate (`136/136`) | **`PASS`** |
| Cross-Layer Reconciliation (SQL = Python = Dashboard) | **`PASS`** |
| GitHub Public-Repo Hygiene (no commit/push executed) | **`PASS`** |
| Power BI `.pbix` & `5` Screenshots | **`BLOCKED`** *(Microsoft Power BI Desktop not installed)* |
| Actual Intervention Impact Outcomes | **`NOT APPLICABLE / UNAVAILABLE`** *(0 interventions completed)* |

**Overall Audit Verdict:** **READY FOR GITHUB PORTFOLIO PUBLICATION** with two transparently documented external dependencies (Power BI Desktop `.pbix`/screenshots and real post-intervention execution data).
