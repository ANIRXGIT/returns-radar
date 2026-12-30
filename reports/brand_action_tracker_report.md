# Returns Radar — Brand Intervention & Action Tracker Report

**Phase:** 11 — Brand Intervention and Action Tracker  
**Master Workbook (Single Source of Truth):** `tracker/brand_action_tracker.xlsx`  
**Synchronised CSV Export:** `tracker/brand_action_tracker.csv`  
**Summary Export:** `tracker/action_tracker_summary.csv`  
**Audit Log:** `tracker/action_history.csv` (`0` events)  
**Power BI Exports:** `dashboard/data/FactActions.csv`, `dashboard/data/FactActionSummary.csv`

> **Initialisation Notice:** All `89` actions are **proposed recommendations pending business review**. No actions have been assumed to be approved, assigned to employees, started, completed, or measured.

---

## A. Action Tracker Overview

- **Total actions imported:** `89` (`ACT-0001` through `ACT-0089`)
- **Unique canonical business issues covered:** `89`
- **Workbook sheets:** `Action Register`, `Dashboard Summary` (live formulas), `Instructions` (zero VBA macros)
- **Snapshot date:** `2026-12-30`

---

## B. Source Recommendations

Seeded strictly from `data/processed/business_recommendations.csv` (`89` unique `recommendation_id`s) enriched read-only with `data/processed/root_cause_findings.csv` context.

---

## C. Initial Action Register Distribution

| Approval Status | Count | Action Status | Count |
| --- | ---: | --- | ---: |
| `Pending Review` | 89 | `Proposed` | 89 |
| `Approved` | 0 | `Open` | 0 |
| `Rejected` | 0 | `In Progress` | 0 |
| `Deferred` | 0 | `Blocked` | 0 |
| | | `Resolved` | 0 |
| | | `Cancelled` | 0 |

All human-input fields (`assigned_owner`, `approved_fix`, `approved_date`, `target_date`, `started_date`, `resolved_date`, `resolution_notes`, `blocked_reason`, `cancellation_reason`) and all pre/post/impact fields remain blank.

---

## D. Priority Distribution

| priority | action_count |
| --- | --- |
| Critical | 2 |
| High Priority | 5 |
| Watchlist | 20 |
| Normal | 62 |

---

## E. Functional Owner Distribution

| functional_owner | total_actions | approved_actions | in_progress_actions | resolved_actions | blocked_actions |
| --- | --- | --- | --- | --- | --- |
| Brand Management | 39 | 0 | 0 | 0 | 0 |
| Quality Assurance | 16 | 0 | 0 | 0 | 0 |
| Customer Experience | 12 | 0 | 0 | 0 | 0 |
| Logistics Operations | 10 | 0 | 0 | 0 | 0 |
| Catalogue Operations | 7 | 0 | 0 | 0 | 0 |
| Warehouse Operations | 5 | 0 | 0 | 0 | 0 |

---

## F. Approval Workflow & G. Action Status Definitions

- **Approval statuses:** `Pending Review`, `Approved`, `Rejected`, `Deferred`
- **Action statuses:** `Proposed`, `Open`, `In Progress`, `Blocked`, `Resolved`, `Cancelled`
- **Enforced rules:** `Open`/`In Progress`/`Resolved` require `Approved`; `Resolved` requires `resolved_date` + `resolution_notes`; `Blocked` requires `blocked_reason`; `Cancelled` requires `cancellation_reason`; `Rejected` cannot progress; `Deferred` cannot resolve without approval; chronological dates enforced (`approved_date <= target_date`, `approved_date <= started_date <= resolved_date`).

---

## H. Implementation Rate Formula

`Implementation Rate = (Approved Actions with action_status = 'Resolved') / (Total Actions with approval_status = 'Approved') × 100`

- `Pending Review`, `Rejected`, and `Deferred` actions are excluded from the denominator.
- **Current Implementation Rate:** **`Unavailable (0 approved actions)`**

---

## I. Audit History (`tracker/action_history.csv`)

Append-only log capturing `event_id`, `action_id`, `changed_field`, `old_value`, `new_value`, `event_date`, and `changed_by` (blank when unavailable) for updates executed via `src/action_tracker.py`. **Limitation:** Direct manual edits made inside Excel cannot emit individual row-change events automatically.

---

## J. Data Validation

- Schema (`42` Phase 11 columns; extended to `45` columns in Phase 12 with `intervention_effective_date`, `impact_measurement_status`, and `impact_last_calculated_date`), unique/stable `action_id`s, valid `issue_id` and `recommendation_id` links, workflow transitions, ISO `YYYY-MM-DD` date checks, and non-negative numeric checks: **`PASS` (`0` errors)**.

---

## K. Power BI Integration

- `dashboard/data/FactActions.csv` (`89` rows × `42` Phase 11 cols; `45` cols after Phase 12 schema extension)
- `dashboard/data/FactActionSummary.csv` (`89` rows, unique `issue_id` grain)

*(Ready for future Phase 12 & Power BI Desktop integration; existing Phase 10 data tables remain unchanged.)*

---

## L. Pre-Intervention & M. Post-Intervention Measurement Readiness

All pre-intervention (`pre_*`), post-intervention (`post_*`), and impact (`absolute_change_pp`, `relative_change_pct`) fields are provisioned and intentionally **blank**. Historical baselines are **not** copied into pre-intervention fields automatically. Actual measurement belongs to Phase 12 once real interventions are approved and mature outcome windows close.

---

## N. Limitations & Test Results

1. Direct manual Excel edits bypass Python field-level history logging until `sync_action_tracker.py` runs validation.
2. Zero actions have been executed, approved, or measured — action status never implies business impact.
3. All underlying findings originate from synthetic, anonymised data.

### Automated Tests (`tests/test_action_tracker.py`)

Executed via `.\.venv\Scripts\pytest.exe -v`: **`128 passed in 31.17s`** (zero warnings; `8/8` Phase 11 tests covering Excel workbook sheets & live formulas, `89` initial `Pending Review`/`Proposed` records with blank human/measurement fields, strict transition & date rejections, implementation rate `"Unavailable"`/`50%`/`100%`, CSV sync parity, edit preservation across regeneration, append-only history, reproducibility, and source immutability, plus `120/120` regression across Phases 03–10).
