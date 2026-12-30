# Returns Radar

**E-Commerce Returns Intelligence and Anomaly Detection Platform**  
**Repository:** https://github.com/ANIRXGIT/returns-radar

> **Disclaimer:** Returns Radar uses synthetic, simulated and anonymised e-commerce data generated using a fixed random seed.
>
> The dataset and findings do not represent actual Myntra transactions, internal systems, brands or operational performance.

## Project Description

Returns Radar is a staged Business Analytics project designed to monitor e-commerce order returns, detect abnormal spikes against historical baselines, and diagnose underlying operational or product drivers. The repository demonstrates an end-to-end Business Analyst workflow from raw data generation through executive reporting and impact tracking.

## Business Problem

Unmonitored increases in e-commerce product returns erode net revenue, inflate reverse-logistics costs, and obscure emerging issues with sizing, quality, fulfillment, or specific product categories. Without structured baseline tracking and anomaly detection, teams react late to return spikes and struggle to pinpoint root causes or measure whether corrective actions work.

## Primary Objectives

- Build a reproducible, synthetic e-commerce returns dataset and structured cleaning workflow.
- Store validated analytical tables in a relational SQL database for consistent querying.
- Define and compute core business metrics and historical return baselines.
- Detect anomalous return patterns and isolate contributing drivers through root cause analysis.
- Present actionable insights in an interactive Power BI dashboard.
- Document business recommendations and track measured post-action impact.

## Key Features

- Reproducible synthetic order-item dataset (`10,000` rows, `SEED = 42`) with four documented injected anomaly scenarios.
- Validated cleaning pipeline with immutable raw storage, 6-category return-reason standardisation, and fixed 30-day cohort maturity rules.
- Atomic SQLite analytical database (`15` indexes, `12` reusable views, `CHECK` constraints) paired with an independent Pandas/NumPy engine reconciled to `0.00 pp`.
- Scenario-agnostic weighted historical baselines, self-excluded peer benchmarks, 4-method / 11-dimension anomaly detection, and root cause analysis with `confirmed_root_cause = Unverified`.
- Human-governed Excel action tracker (`89` proposed actions, zero VBA macros, CSV/Power BI sync) and non-fabricating intervention impact evaluation engine.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Programming & Analytics | Python `3.13.0`, `pandas 3.1.2`, `numpy 2.6.0`, `matplotlib 3.11.2` |
| Notebooks | Jupyter Notebook (`1.1.1`) |
| Testing | `pytest 9.2.0` (`136/136` passing) |
| Spreadsheets | `openpyxl 3.1.5`, Microsoft Excel |
| Database & Querying | SQL, SQLite `3.45.3` |
| Business Intelligence | Microsoft Power BI Desktop `2.161.851.0` (`dashboard/Returns_Radar.pbix` + `5` screenshots) |
| Version Control | Git (`2.55.0.windows.4`) |

*(See [reports/phase_01_environment_report.md](reports/phase_01_environment_report.md) and [reports/final_project_audit.md](reports/final_project_audit.md) for environment verification.)*

## Project Architecture

The project follows a ten-stage Business Analytics workflow:

```text
Data Generation
  -> Data Cleaning
  -> SQL Database
  -> Business Metrics
  -> Baseline Calculation
  -> Anomaly Detection
  -> Root Cause Analysis
  -> Power BI Dashboard
  -> Business Recommendations
  -> Impact Measurement
```

## Repository Structure

```text
returns-radar/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   ├── baseline_config.json
│   ├── anomaly_config.json
│   ├── root_cause_config.json
│   └── impact_config.json
├── data/
│   ├── raw/
│   ├── processed/
│   └── reference/
├── database/
├── src/
├── sql/
├── notebooks/
├── dashboard/
│   ├── data/
│   └── screenshots/
├── reports/
├── tracker/
├── docs/
│   ├── architecture.md
│   ├── assumptions.md
│   ├── metric_dictionary.md
│   ├── methodology.md
│   ├── powerbi_data_model.md
│   ├── powerbi_measures.md
│   └── runbook.md
└── tests/
```

## Installation & Execution

```powershell
# 1. Create and activate the virtual environment
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Run validation suite (136 tests across 10 modules)
.\.venv\Scripts\pytest.exe -v
```

Full step-by-step execution order, safe re-run rules, checksum checks, and recovery procedures are documented in [docs/runbook.md](docs/runbook.md).

## Dataset & Analytical Methodology

- **Synthetic Dataset:** `10,000` order-item records (`6,981` orders, `10` fictional brands, `4` business types, `80` SKUs, `12` Indian cities, `36` pincodes, `5` warehouses, `order_date: 2026-09-01`–`2026-11-29`, `delivered_date: 2026-09-04`–`2026-12-08`, `quantity = 1`, anonymised `CUST-00001`–`CUST-04200`, `SEED = 42`). Four controlled anomaly scenarios (Size/Fit, Product Quality, Image Mismatch, Geographic) are injected on `order_date >= 2026-10-10`.
- **SQL Analytics (`database/returns_radar.db`):** Included curated SQLite database (`order_items`, `dataset_metadata`, `15` indexes, `CHECK` constraints), `12` reusable views (`sql/analytical_views.sql`), `14/14` data-quality checks (`sql/data_quality.sql`), and `31` exploratory queries (`sql/analysis_queries.sql`).
- **Python Analytics (`src/metrics.py`):** Independent Pandas/NumPy engine reconciled identically to SQLite across all `12` views (`max_pct_diff = 0.0`): `8,508` mature eligible delivered items, `1,349` in-window 30-day returns (`1,191` completed + `158` open), and a **`15.86%`** overall cohort return rate at `data_as_of_date = 2026-12-30`.
- **Historical Baseline Methodology (`src/baseline.py`):** Weighted reference baselines over `delivered_date` `2026-09-04`–`2026-10-09` (`0` overlap with injected orders), yielding a **`14.81%`** platform baseline (`509/3,438`), self-excluded peer benchmarks for all `10` brands, and sample-size flags (`8/80` SKUs `< 30`).
- **Anomaly Detection (`src/anomaly_detection.py`):** Configurable, entity-agnostic detection across `11` dimensions using 4 methods (threshold deviation, pooled two-proportion Z-test via `math.erfc`, weighted 7-day rolling rate, 14-day period comparison). Produced `764` evaluations (`2` Critical, `5` High Priority, `25` Watchlist, `329` Normal, `403` Not Evaluated) and `216` audit signals.
- **Root Cause Analysis & Business Recommendations (`src/root_cause_analysis.py`):** Consolidates duplicate `sku`/`brand_sku` rows into `124` canonical issues (`27` priority-flagged, `97` signal-only), calculates non-overlapping excess returns, analyses standardised/original/subreason return drivers, and outputs `89` functional-owner recommendations with `confirmed_root_cause = Unverified`.
- **Automated Tests:** **`136` automated `pytest` tests passed** in the final Phase 13 audit across `10` test modules (`0` failed, `0` skipped, `0` warnings). See [reports/final_pytest_report.md](reports/final_pytest_report.md).
- **Methodology Docs:** [docs/methodology.md](docs/methodology.md), [docs/metric_dictionary.md](docs/metric_dictionary.md), [docs/architecture.md](docs/architecture.md), and [docs/assumptions.md](docs/assumptions.md).

## Development Status

- **Phases 01–09:** Complete
- **Phase 10 (Power BI Dashboard Development):** **`COMPLETE`** — [dashboard/Returns_Radar.pbix](dashboard/Returns_Radar.pbix) (`19` tables, `15` relationships, `44` live DAX measures, custom theme, `5` pages) and all `5` verified screenshots in `dashboard/screenshots/`.
- **Phase 11 (Brand Intervention and Action Tracker):** Complete — `89` proposed actions (`45` cols) awaiting human review (`Implementation Rate: Unavailable`).
- **Phase 12 (Intervention Impact Measurement):** Complete — engine, config, tracker sync, Power BI impact tables, and tests built; actual impact outcomes remain **`UNAVAILABLE`** (`0` approved/resolved actions).
- **Phase 13 (Final Integration, QA & Audit):** Complete — **`136/136` pytest passing**, `0` discrepancies. See [reports/final_project_audit.md](reports/final_project_audit.md) and [reports/project_status.md](reports/project_status.md).

## Known Limitations

- **Synthetic data:** Does not represent actual Myntra data, real retail seasonality, exchanges, or partial refunds.
- **Statistical & baseline limits:** `36`-day clean historical baseline (`2026-09-04`–`2026-10-09`), sparse SKU baselines (`8/80` `< 30` items), normal-approximation limits, and no FDR adjustment across `11` overlapping dimensions.
- **Non-causal analysis:** Root causes remain `Unverified` without independent operational evidence; pre/post comparisons are descriptive only.
- **External limits:** No interventions have been approved/completed yet (`Implementation Rate` and pre/post rates honestly display `"Unavailable"` / `"Awaiting Intervention Data"`). Refreshing CSVs on another machine requires updating the Power Query `DataFolder` parameter.

## Impact Measurement Overview (Phase 12)

- **Configuration & engine:** `config/impact_config.json`, `src/impact_measurement.py`, `src/run_impact_measurement.py`.
- **Execution command:** `.\.venv\Scripts\python.exe src\run_impact_measurement.py` (reads `tracker/brand_action_tracker.xlsx`, preserves all human fields, updates only system-maintained impact status columns, and re-runs `src/sync_action_tracker.py`).
- **Outputs:** `data/processed/intervention_impact.csv`, `data/processed/impact_summary.csv`, `data/processed/impact_measurement_details.csv`, `dashboard/data/FactInterventionImpact.csv`, `dashboard/data/FactImpactSummary.csv`, `reports/impact_measurement_report.md`.
- **Current status:** `0` approved, `0` resolved, `0` eligible, `0` measured (`89` `Awaiting Approval`); zero fabricated pre/post impact numbers.

## Action Tracking Overview (Phase 11)

- **Master workbook (single source of truth):** `tracker/brand_action_tracker.xlsx` (`Action Register`, formula-driven `Dashboard Summary`, `Instructions`; zero VBA macros).
- **Synchronised CSV & Power BI exports:** `tracker/brand_action_tracker.csv`, `tracker/action_tracker_summary.csv`, `dashboard/data/FactActions.csv`, `dashboard/data/FactActionSummary.csv`.
- **Audit log:** `tracker/action_history.csv` (append-only for Python updates via `src/action_tracker.py`).
- **Synchronisation command:** `.\.venv\Scripts\python.exe src\sync_action_tracker.py` (validates workflow transitions, dates, and FK links before regenerating CSVs).

## Power BI Dashboard Overview

| Page | Purpose | Screenshot | Status |
| --- | --- | --- | --- |
| `01 - Executive Overview` | KPI cards (`6,981` orders, `15.86%` rate), daily initiation activity, monthly cohort trend, top brands, reason & priority breakdown | [executive_overview.png](dashboard/screenshots/executive_overview.png) | Complete |
| `02 - Brand Performance` | Brand matrix vs `14.81%` historical baseline (`+1.05 pp`, `+89.0` excess), 7d rolling trend, business-type breakdown | [brand_performance.png](dashboard/screenshots/brand_performance.png) | Complete |
| `03 - Root Cause Analysis` | Anti-double-counting excess guard, original/subreason reasons (`Late Delivery / Logistics`), city, warehouse, customer band, COD vs Prepaid | [root_cause_analysis.png](dashboard/screenshots/root_cause_analysis.png) | Complete |
| `04 - Anomaly and Issue Tracker` | Canonical issue register (`124` issues), priority, dimension, brand, evidence strength, functional owners | [anomaly_issue_tracker.png](dashboard/screenshots/anomaly_issue_tracker.png) | Complete |
| `05 - Impact Tracking` | Live action register (`89` `Pending Review`) + honest `"Awaiting Intervention Data"` / `"Unavailable"` cards | [impact_tracking.png](dashboard/screenshots/impact_tracking.png) | Complete |

### Dashboard Screenshots

#### 01 — Executive Overview
![Executive Overview](dashboard/screenshots/executive_overview.png)

#### 02 — Brand Performance Monitor
![Brand Performance Monitor](dashboard/screenshots/brand_performance.png)

#### 03 — Root Cause Analysis
![Root Cause Analysis](dashboard/screenshots/root_cause_analysis.png)

#### 04 — Anomaly and Issue Tracker
![Anomaly and Issue Tracker](dashboard/screenshots/anomaly_issue_tracker.png)

#### 05 — Impact Tracking
![Impact Tracking](dashboard/screenshots/impact_tracking.png)

### Opening `dashboard/Returns_Radar.pbix`

1. Open [dashboard/Returns_Radar.pbix](dashboard/Returns_Radar.pbix) directly in **Microsoft Power BI Desktop** (`2.161.851.0` or later). The embedded VertiPaq cache renders all `5` pages immediately without requiring a refresh.
2. To refresh against updated CSVs on another machine, open **Transform data → Edit parameters** and set `DataFolder` to your local `dashboard/data` directory, then click **Refresh**.
3. Model specification and measure definitions are documented in [docs/powerbi_data_model.md](docs/powerbi_data_model.md), [docs/powerbi_measures.md](docs/powerbi_measures.md), and [reports/powerbi_dashboard_report.md](reports/powerbi_dashboard_report.md).

*No analytical claims represent actual Myntra data — all datasets are synthetic and anonymised.*
