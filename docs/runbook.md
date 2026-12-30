# Returns Radar — Execution & Recovery Runbook

**Phase:** 13 — Final Integration, Quality Assurance and Portfolio Preparation  
**Project Root:** `<PROJECT_ROOT>`

> **Safety Rule:** Never run destructive regeneration commands on the production workspace if `tracker/brand_action_tracker.xlsx` contains manual human edits, and never regenerate `data/raw/orders.csv` or `data/processed/cleaned_orders.csv` unless intentionally rebuilding the entire synthetic dataset. Use a disposable copy of the folder when testing destructive or full-rebuild workflows.

## 1. Required Environment

- **OS:** Windows 10/11 (PowerShell `7+` or Windows PowerShell `5.1+`)
- **Python:** `3.13.x` (project-local `.venv` verified on Python `3.13.0`, `pip 24.2`)
- **SQLite:** Built into Python (`3.45.3` verified)
- **Git:** `2.x` (`2.55.0.windows.4` verified)
- **Optional external tools:** Microsoft Excel (to edit `tracker/brand_action_tracker.xlsx`), Microsoft Power BI Desktop (required to author `.pbix` and export screenshots — **currently not installed locally**).

## 2. Project Setup & Dependency Installation

```powershell
Set-Location "<PROJECT_ROOT>"
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Core packages installed from `requirements.txt`: `pandas`, `numpy`, `matplotlib`, `jupyter`, `pytest`, `openpyxl`.

## 3. End-to-End Execution Order (Phases 02–12)

Run commands from `<PROJECT_ROOT>` using `.venv\Scripts\python.exe`:

| Step | Phase | Exact Command | Primary Outputs | Safe to Re-run? |
| ---: | --- | --- | --- | --- |
| 1 | 02 | `.\.venv\Scripts\python.exe src\generate_data.py` | `data/raw/orders.csv`, `data/reference/data_dictionary.csv`, `reports/data_generation_report.md` | **Overwrites raw CSV** (deterministic `SEED=42`); test in a copy first |
| 2 | 03 | `.\.venv\Scripts\python.exe src\clean_data.py` | `data/processed/cleaned_orders.csv`, `quarantined_records.csv`, `reports/data_quality_report.md` | Overwrites cleaned CSV; raw CSV stays read-only |
| 3 | 04 | `.\.venv\Scripts\python.exe src\load_database.py` | `database/returns_radar.db` (atomic temp replacement), `reports/database_setup_report.md` | Yes (atomic rebuild, zero duplicates) |
| 4 | 05 | `.\.venv\Scripts\python.exe src\build_analytical_views.py` | `12` SQLite analytical views inside `database/returns_radar.db` | Yes (idempotent `DROP/CREATE VIEW`) |
| 5 | 05 | Execute `sql/data_quality.sql` & `sql/analysis_queries.sql` (read-only) | `14/14` DQ checks + `31` exploratory `SELECT` outputs | Yes (read-only) |
| 6 | 06 | `.\.venv\Scripts\python.exe src\run_metrics.py` | `reports/python_metrics_report.md` + 12-view reconciliation | Yes |
| 7 | 07 | `.\.venv\Scripts\python.exe src\baseline.py` | `baseline_metrics.csv`, `baseline_comparisons.csv`, `baseline_weekly_metrics.csv`, `reports/baseline_report.md` | Yes |
| 8 | 08 | `.\.venv\Scripts\python.exe src\anomaly_detection.py` then `.\.venv\Scripts\python.exe src\validate_anomaly_coverage.py` | `anomaly_detections.csv`, `anomaly_signals.csv`, `rolling_anomaly_metrics.csv`, `anomaly_validation.csv`, `reports/anomaly_detection_report.md` | Yes |
| 9 | 09 | `.\.venv\Scripts\python.exe src\root_cause_analysis.py` | `root_cause_findings.csv`, `root_cause_contributors.csv`, `root_cause_evidence.csv`, `business_recommendations.csv`, `reports/root_cause_analysis.md` | Yes |
| 10 | 10 | `.\.venv\Scripts\python.exe src\prepare_dashboard_data.py` | `15` Phase 10 CSVs in `dashboard/data/`, `reports/dashboard_data_report.md` | Yes *(does not overwrite action/impact tables)* |
| 11 | 11 | `.\.venv\Scripts\python.exe src\sync_action_tracker.py` | `tracker/brand_action_tracker.csv`, `action_tracker_summary.csv`, `dashboard/data/FactActions.csv`, `FactActionSummary.csv` | **Yes — preferred!** Validates Excel master & preserves all manual edits |
| 12 | 12 | `.\.venv\Scripts\python.exe src\run_impact_measurement.py` | `intervention_impact.csv`, `impact_summary.csv`, `impact_measurement_details.csv`, `FactInterventionImpact.csv`, `FactImpactSummary.csv`, `reports/impact_measurement_report.md` | Yes (preserves human columns; updates only system impact fields + syncs CSVs) |

> **Action Tracker Warning:** Run `src\sync_action_tracker.py` after manual Excel edits. Only run `src\action_tracker.py` for initial seeding (`preserve_existing=True` by default preserves existing edits by `recommendation_id`).

## 4. Validation Commands

```powershell
# Full automated test suite (136 tests across 10 modules)
.\.venv\Scripts\pytest.exe -v

# Check immutable source checksums
(Get-FileHash data\raw\orders.csv -Algorithm SHA256).Hash
# Expected: 63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB
(Get-FileHash data\processed\cleaned_orders.csv -Algorithm SHA256).Hash
# Expected: 7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8

# Check SQLite integrity
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('file:database/returns_radar.db?mode=ro', uri=True); print(c.execute('PRAGMA integrity_check').fetchall(), c.execute('PRAGMA foreign_key_check').fetchall()); c.close()"
```

## 5. Recovery Instructions

- **Corrupted or missing SQLite DB:** Re-run Step 3 (`load_database.py`) then Step 4 (`build_analytical_views.py`). Both use safe atomic / idempotent logic and rebuild strictly from `data/processed/cleaned_orders.csv`.
- **Out-of-sync tracker CSVs or Power BI action tables:** Close Excel (to release any `~$` lock file), verify valid statuses/dates, and run `src\sync_action_tracker.py`.
- **Broken or missing `.venv`:** Remove `.venv/` and recreate from Section 2 (`py -3.13 -m venv .venv && pip install -r requirements.txt`).
- **Stale impact statuses after Excel edits:** Re-run Step 12 (`run_impact_measurement.py`) after saving and closing Excel.

## 6. Known Environment Limitations

- **Power BI Desktop not installed locally:** Creating `dashboard/Returns_Radar.pbix` and capturing the `5` screenshots in `dashboard/screenshots/` requires manual import into Microsoft Power BI Desktop using [docs/powerbi_data_model.md](powerbi_data_model.md) and [docs/powerbi_measures.md](powerbi_measures.md).
- **No dedicated SQLite CLI binary:** Use Python's built-in `sqlite3` module (or optionally install DB Browser for SQLite).
- **`python3` Store alias on Windows:** Always invoke `.\.venv\Scripts\python.exe` or `py -3.13` directly.
