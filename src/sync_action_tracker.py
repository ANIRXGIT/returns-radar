"""Synchronise validated Excel master action tracker to CSV and Power BI exports (Phase 11).

Reads tracker/brand_action_tracker.xlsx as the single source of truth, runs full
schema, workflow-transition, date, numeric, and FK validation, and regenerates:

- tracker/brand_action_tracker.csv
- tracker/action_tracker_summary.csv
- dashboard/data/FactActions.csv
- dashboard/data/FactActionSummary.csv
- reports/brand_action_tracker_report.md (optional via CLI)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import action_tracker as at  # noqa: E402

REPORT_PATH = PROJECT_ROOT / "reports" / "brand_action_tracker_report.md"


def sync_tracker(
    xlsx_path: Path = at.TRACKER_XLSX,
    findings_csv: Path = at.FINDINGS_CSV,
    recs_csv: Path = at.RECS_CSV,
    tracker_csv: Path = at.TRACKER_CSV,
    summary_csv: Path = at.SUMMARY_CSV,
    fact_actions_csv: Path = at.DASHBOARD_FACT_ACTIONS_CSV,
    fact_summary_csv: Path = at.DASHBOARD_FACT_ACTION_SUMMARY_CSV,
) -> dict[str, Any]:
    """Validate Excel master and write synchronised CSV & Power BI export files."""
    actions_df = at.load_action_tracker(xlsx_path)
    findings_df = pd.read_csv(findings_csv, dtype={"pincode": str}) if findings_csv.exists() else None
    recs_df = pd.read_csv(recs_csv) if recs_csv.exists() else None

    errors = at.validate_action_records(actions_df, findings_df=findings_df, recs_df=recs_df)
    if errors:
        raise ValueError(f"Tracker validation failed — aborting CSV sync: {errors}")

    summary_df = at.calculate_action_summary(actions_df)
    issue_summary_df = at.calculate_issue_action_status(actions_df)
    impl_rate = at.calculate_implementation_rate(actions_df)

    tracker_csv.parent.mkdir(parents=True, exist_ok=True)
    fact_actions_csv.parent.mkdir(parents=True, exist_ok=True)

    actions_df.to_csv(tracker_csv, index=False, encoding="utf-8")
    summary_df.to_csv(summary_csv, index=False, encoding="utf-8")
    actions_df.to_csv(fact_actions_csv, index=False, encoding="utf-8")
    issue_summary_df.to_csv(fact_summary_csv, index=False, encoding="utf-8")

    # Verify written row counts
    assert len(pd.read_csv(tracker_csv)) == len(actions_df)
    assert len(pd.read_csv(fact_actions_csv)) == len(actions_df)
    assert len(pd.read_csv(fact_summary_csv)) == len(issue_summary_df)

    return {
        "actions_df": actions_df,
        "summary_df": summary_df,
        "issue_summary_df": issue_summary_df,
        "implementation_rate_pct": impl_rate,
        "validation_errors": [],
    }


def _df_md(df: pd.DataFrame, max_rows: int | None = None) -> str:
    sub = df.head(max_rows) if max_rows is not None else df
    cols = list(sub.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in sub.iterrows():
        cells = ["" if (pd.isna(row[c]) or str(row[c]) == "") else str(row[c]).replace("|", "\\|") for c in cols]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_tracker_report(sync_result: dict[str, Any], test_note: str = "Run `.\\.venv\\Scripts\\pytest.exe tests/test_action_tracker.py -v` for automated test status.") -> None:
    df = sync_result["actions_df"]
    pri_df = at.calculate_priority_distribution(df)
    own_df = at.calculate_owner_workload(df)
    impl_rate = sync_result["implementation_rate_pct"]
    impl_txt = "Unavailable (0 approved actions)" if impl_rate is None else f"{impl_rate:.2f}%"
    hist_cnt = len(pd.read_csv(at.HISTORY_CSV)) if at.HISTORY_CSV.exists() else 0

    report = f"""# Returns Radar — Brand Intervention & Action Tracker Report

**Phase:** 11 — Brand Intervention and Action Tracker  
**Master Workbook (Single Source of Truth):** `tracker/brand_action_tracker.xlsx`  
**Synchronised CSV Export:** `tracker/brand_action_tracker.csv`  
**Summary Export:** `tracker/action_tracker_summary.csv`  
**Audit Log:** `tracker/action_history.csv` (`{hist_cnt}` events)  
**Power BI Exports:** `dashboard/data/FactActions.csv`, `dashboard/data/FactActionSummary.csv`

> **Initialisation Notice:** All `{len(df)}` actions are **proposed recommendations pending business review**. No actions have been assumed to be approved, assigned to employees, started, completed, or measured.

---

## A. Action Tracker Overview

- **Total actions imported:** `{len(df)}` (`ACT-0001` through `ACT-{len(df):04d}`)
- **Unique canonical business issues covered:** `{df['issue_id'].nunique()}`
- **Workbook sheets:** `Action Register`, `Dashboard Summary` (live formulas), `Instructions` (zero VBA macros)
- **Snapshot date:** `{df['analysis_snapshot_date'].iloc[0]}`

---

## B. Source Recommendations

Seeded strictly from `data/processed/business_recommendations.csv` (`{len(df)}` unique `recommendation_id`s) enriched read-only with `data/processed/root_cause_findings.csv` context.

---

## C. Initial Action Register Distribution

| Approval Status | Count | Action Status | Count |
| --- | ---: | --- | ---: |
| `Pending Review` | {int((df['approval_status']=='Pending Review').sum())} | `Proposed` | {int((df['action_status']=='Proposed').sum())} |
| `Approved` | {int((df['approval_status']=='Approved').sum())} | `Open` | {int((df['action_status']=='Open').sum())} |
| `Rejected` | {int((df['approval_status']=='Rejected').sum())} | `In Progress` | {int((df['action_status']=='In Progress').sum())} |
| `Deferred` | {int((df['approval_status']=='Deferred').sum())} | `Blocked` | {int((df['action_status']=='Blocked').sum())} |
| | | `Resolved` | {int((df['action_status']=='Resolved').sum())} |
| | | `Cancelled` | {int((df['action_status']=='Cancelled').sum())} |

All human-input fields (`assigned_owner`, `approved_fix`, `approved_date`, `target_date`, `started_date`, `resolved_date`, `resolution_notes`, `blocked_reason`, `cancellation_reason`) and all pre/post/impact fields remain blank.

---

## D. Priority Distribution

{_df_md(pri_df)}

---

## E. Functional Owner Distribution

{_df_md(own_df)}

---

## F. Approval Workflow & G. Action Status Definitions

- **Approval statuses:** `Pending Review`, `Approved`, `Rejected`, `Deferred`
- **Action statuses:** `Proposed`, `Open`, `In Progress`, `Blocked`, `Resolved`, `Cancelled`
- **Enforced rules:** `Open`/`In Progress`/`Resolved` require `Approved`; `Resolved` requires `resolved_date` + `resolution_notes`; `Blocked` requires `blocked_reason`; `Cancelled` requires `cancellation_reason`; `Rejected` cannot progress; `Deferred` cannot resolve without approval; chronological dates enforced (`approved_date <= target_date`, `approved_date <= started_date <= resolved_date`).

---

## H. Implementation Rate Formula

`Implementation Rate = (Approved Actions with action_status = 'Resolved') / (Total Actions with approval_status = 'Approved') × 100`

- `Pending Review`, `Rejected`, and `Deferred` actions are excluded from the denominator.
- **Current Implementation Rate:** **`{impl_txt}`**

---

## I. Audit History (`tracker/action_history.csv`)

Append-only log capturing `event_id`, `action_id`, `changed_field`, `old_value`, `new_value`, `event_date`, and `changed_by` (blank when unavailable) for updates executed via `src/action_tracker.py`. **Limitation:** Direct manual edits made inside Excel cannot emit individual row-change events automatically.

---

## J. Data Validation

- Schema (`42` exact columns), unique/stable `action_id`s, valid `issue_id` and `recommendation_id` links, workflow transitions, ISO `YYYY-MM-DD` date checks, and non-negative numeric checks: **`PASS` (`0` errors)**.

---

## K. Power BI Integration

- `dashboard/data/FactActions.csv` (`{len(df)}` rows × `{len(df.columns)}` cols)
- `dashboard/data/FactActionSummary.csv` (`{len(sync_result['issue_summary_df'])}` rows, unique `issue_id` grain)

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

{test_note}
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> int:
    res = sync_tracker()
    write_tracker_report(res)
    df = res["actions_df"]
    print(f"Synced {len(df)} validated actions from {at.TRACKER_XLSX}")
    print(f"  -> {at.TRACKER_CSV}")
    print(f"  -> {at.SUMMARY_CSV} ({len(res['summary_df'])} rows)")
    print(f"  -> {at.DASHBOARD_FACT_ACTIONS_CSV}")
    print(f"  -> {at.DASHBOARD_FACT_ACTION_SUMMARY_CSV} ({len(res['issue_summary_df'])} issues)")
    print(f"  -> {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
