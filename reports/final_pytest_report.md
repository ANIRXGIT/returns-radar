# Returns Radar — Final Pytest Report

**Phase:** 13 — Final Integration, Quality Assurance and Portfolio Preparation  
**Command:** `.\.venv\Scripts\pytest.exe -v`  
**Environment:** Windows 11, Python `3.13.0`, `pytest 9.2.0`, project-local `.venv`  
**Execution Date:** `2026-12-30`

## Summary

| Metric | Result |
| --- | --- |
| Total Tests Collected | `136` |
| Passed | `136` |
| Failed | `0` |
| Skipped | `0` |
| Warnings | `0` |
| Execution Time | `32.28s` |
| Final Exit Code | `0` |
| Gate Status | **`PASS`** |

## Per-Module Test Breakdown

| Test Module | Phase Covered | Tests | Status |
| --- | --- | ---: | --- |
| `tests/test_clean_data.py` | Phase 03 — Data Cleaning & Quarantine | `13` | `PASS` |
| `tests/test_database.py` | Phase 04 — SQLite Schema, Indexes & Ingestion | `14` | `PASS` |
| `tests/test_sql_analytics.py` | Phase 05 — 12 Analytical SQL Views | `20` | `PASS` |
| `tests/test_metrics.py` | Phase 06 — Python Metrics & SQL Reconciliation | `28` | `PASS` |
| `tests/test_baseline.py` | Phase 07 — Historical Baselines & Peer Groups | `13` | `PASS` |
| `tests/test_anomaly_detection.py` | Phase 08 — Multi-Dimensional Anomaly Detection | `14` | `PASS` |
| `tests/test_root_cause_analysis.py` | Phase 09 — Root Cause Analysis & Recommendations | `8` | `PASS` |
| `tests/test_dashboard_data.py` | Phase 10 — Power BI Curated Star Schema | `10` | `PASS` |
| `tests/test_action_tracker.py` | Phase 11 — Action Tracker & Workflow Validation | `8` | `PASS` |
| `tests/test_impact_measurement.py` | Phase 12 — Impact Measurement & Edge Cases | `8` | `PASS` |
| **Total** | **Phases 03–12** | **`136`** | **`PASS`** |

## Notes

- Following the Phase 12 fixture date adjustment in `tests/test_impact_measurement.py::test_overlapping_interventions_confounded` (which ensures both overlapping synthetic actions satisfy complete pre/post data windows before overlap classification), the **entire 136-test suite** passed with zero failures, zero skips, and zero warnings.
- No tests were removed, skipped, or weakened.
- **Phase 14 pre-publication re-run (`.\.venv\Scripts\pytest.exe -q`):** `136 passed in 31.93s` (`0` failed, `0` skipped, `0` warnings, exit code `0`).
