# Returns Radar — GitHub Publication Report

**Phase:** 14 — Public GitHub Repository Creation and Publication  
**Publication Date:** `2026-12-30`

> **Synthetic Data Disclaimer:** Returns Radar uses synthetic, simulated and anonymised e-commerce data generated using a fixed random seed (`SEED = 42`). The dataset and findings do not represent actual Myntra transactions, internal systems, brands or operational performance.

---

## A. Repository Name
`returns-radar`

## B. Repository Owner
`ANIRXGIT`

## C. Public Repository URL
https://github.com/ANIRXGIT/returns-radar

## D. Visibility
`PUBLIC` (`isPrivate = false`, verified via `gh repo view ANIRXGIT/returns-radar`)

## E. Default Branch
`main`

## F. Git Commit Identity (Repository-Local Only)
- `user.name`: `ANIRXGIT`
- `user.email`: `114652806+ANIRXGIT@users.noreply.github.com`
- Global Git configuration was not modified.

## G. Initial Commit Hash
`0e1c6ef42d04682e3e3e5e9229dd588785f1f629` (`Initial release: Returns Radar analytics platform`)

*(This report is published immediately afterward as a separate documentation commit: `docs: add GitHub publication report`.)*

## H. Published File Count
- **Initial release commit:** `113` tracked files
- **After adding this report:** `114` tracked files

## I. Repository Size
- **Initial release working-tree payload (tracked files):** `16.64 MB` (`17,453,014` bytes)
- **Largest file:** `database/returns_radar.db` (`5,644,288` bytes ≈ `5.38 MB`, well under GitHub's `100 MB` file limit)

## J. Security Audit
Scanned `102` text and Excel files (`.py`, `.sql`, `.md`, `.txt`, `.json`, `.csv`, `.gitignore`, `.xlsx`) using a local regex content audit prior to staging:

| Check | Result |
| --- | --- |
| API keys / tokens / passwords / private keys / DB URIs | `0` hits (`PASS`) |
| Email addresses inside files | `0` hits (`PASS`) |
| Indian phone numbers | `0` hits (`PASS`) |
| Local Windows username / project paths | `0` hits after redaction (`PASS`) |
| Customer PII in datasets | `0` PII columns; anonymised `CUST-00001`–`CUST-04200` (`PASS`) |

Redactions applied before the initial commit: `C:\Users\<local-user>\...` in `reports/phase_01_environment_report.md` and `<PROJECT_ROOT>` / `<WORKSPACE_ROOT>` in `docs/runbook.md`, `reports/final_project_audit.md`, and `reports/phase_01_environment_report.md`.

## K. Gitignore Validation
Verified with `git check-ignore -v`:
- **Confirmed ignored:** `.venv/`, `__pycache__/`, `*.pyc`, `.env`, `.env.*`, `*.tmp`, local `*.db`, `*.db-wal`, `*.db-shm`, `*.sqlite-wal`, `*.sqlite-shm`, `.vscode/`, `.ipynb_checkpoints/`, Office lock files (`~$*`).
- **Confirmed publishable:** Python source, SQL scripts, CSV datasets, Markdown docs/reports, `requirements.txt`, `database/returns_radar.db` (via `!database/returns_radar.db`), `tracker/brand_action_tracker.xlsx`, `dashboard/returns_radar_theme.json`, and `dashboard/data/*.csv`.

## L. Included Deliverables
Verified remotely via `gh api repos/ANIRXGIT/returns-radar/contents`:
- **Root:** `.gitignore`, `README.md`, `requirements.txt` (obsolete Phase 01 comment removed; 6 dependencies unchanged)
- **`data/`:** `raw/orders.csv`, `processed/cleaned_orders.csv`, `processed/quarantined_records.csv`, `reference/data_dictionary.csv`, and all Phase 07–12 analytical CSV outputs
- **`database/`:** `returns_radar.db` (SQLite `3.45.3`, `10,000` rows, `15` indexes, `12` analytical views)
- **`src/`:** All `15` Python implementation and runner modules
- **`sql/`:** `schema.sql`, `data_quality.sql`, `analysis_queries.sql`, `analytical_views.sql`
- **`config/`:** `baseline_config.json`, `anomaly_config.json`, `root_cause_config.json`, `impact_config.json`
- **`tracker/`:** `brand_action_tracker.xlsx`, `brand_action_tracker.csv`, `action_tracker_summary.csv`, `action_history.csv`
- **`dashboard/`:** `returns_radar_theme.json` and `19` curated CSV files under `dashboard/data/` (`15` Phase 10 tables + `FactActions`, `FactActionSummary`, `FactInterventionImpact`, `FactImpactSummary`)
- **`docs/`:** `architecture.md`, `assumptions.md`, `methodology.md`, `metric_dictionary.md`, `powerbi_data_model.md`, `powerbi_measures.md`, `runbook.md`
- **`reports/`:** All phase, QA, reconciliation, audit, status, and publication reports
- **`tests/`:** `10` pytest modules (`136 passed in 31.93s`, exit `0`, `0` warnings in Phase 14 pre-publication run)
- **`notebooks/`:** `.gitkeep` placeholder

## M. Excluded Files
No `.venv/`, `__pycache__/`, `.pytest_cache/`, `.env*`, temporary databases, WAL/SHM files, IDE caches, Office lock files, or credentials were staged or pushed. No software license was added.

## N. Power BI Limitations
- `dashboard/Returns_Radar.pbix` and the `5` dashboard screenshots in `dashboard/screenshots/` remain **`BLOCKED`** because Microsoft Power BI Desktop (`PBIDesktop.exe`) is not installed locally.
- No `.pbix` file or mockup screenshot was fabricated.

## O. Impact Measurement Limitations
- All `89` actions remain `Pending Review` / `Proposed` with blank `intervention_effective_date` fields.
- Actual pre/post intervention return rates and `implementation_rate_pct` legitimately remain **`Unavailable`** until interventions are approved, resolved, and post-intervention cohorts mature.

## P. Remote Synchronisation
- **Remote `origin`:** `https://github.com/ANIRXGIT/returns-radar.git` (fetch & push)
- **Initial push sync:** `local main` = `origin/main` = `refs/heads/main` = `0e1c6ef42d04682e3e3e5e9229dd588785f1f629`
- **Force pushes:** None
- **Working tree:** Clean after the documentation commit and push.

## Q. Final Publication Status
**`PUBLISHED — PUBLIC`** (`https://github.com/ANIRXGIT/returns-radar`) with the two documented external dependencies (Power BI Desktop `.pbix`/screenshots and real post-intervention execution data).
