"""CLI runner for Phase 12 Intervention Impact Measurement & Evaluation.

Reads tracker/brand_action_tracker.xlsx (preserving all human fields), runs
src/impact_measurement.py, safely updates ONLY system-maintained impact status
fields in the Excel master, synchronises CSV/Power BI exports, and writes
reports/impact_measurement_report.md.

Exits 0 cleanly when zero eligible interventions exist.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import action_tracker as at  # noqa: E402
import impact_measurement as im  # noqa: E402
import sync_action_tracker as sat  # noqa: E402

REPORT_PATH = PROJECT_ROOT / "reports" / "impact_measurement_report.md"


def _df_md(df: pd.DataFrame) -> str:
    if df.empty:
        return "(none — awaiting eligible completed interventions)"
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        cells = ["" if pd.isna(row[c]) else str(row[c]).replace("|", "\\|") for c in cols]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _sync_system_fields_to_tracker(actions_df: pd.DataFrame, impact_df: pd.DataFrame, calc_date: str) -> None:
    """Update ONLY computed impact fields in Excel master (never approval/action/effective dates)."""
    imp_map = impact_df.set_index("action_id").to_dict("index")
    updated = actions_df.copy()
    for idx, row in updated.iterrows():
        aid = str(row["action_id"])
        imp = imp_map[aid]
        updated.at[idx, "impact_measurement_status"] = imp["measurement_status"]
        updated.at[idx, "impact_last_calculated_date"] = calc_date
        if imp["measurement_status"] in ("Measured", "Attribution Confounded"):
            updated.at[idx, "pre_intervention_start_date"] = imp["pre_period_start"] or ""
            updated.at[idx, "pre_intervention_end_date"] = imp["pre_period_end"] or ""
            updated.at[idx, "pre_eligible_delivered_items"] = imp["pre_delivered_items"]
            updated.at[idx, "pre_returned_items"] = imp["pre_returned_items"]
            updated.at[idx, "pre_return_rate_pct"] = imp["pre_return_rate_pct"]
            updated.at[idx, "post_intervention_start_date"] = imp["post_period_start"] or ""
            updated.at[idx, "post_intervention_end_date"] = imp["post_period_end"] or ""
            updated.at[idx, "post_eligible_delivered_items"] = imp["post_delivered_items"]
            updated.at[idx, "post_returned_items"] = imp["post_returned_items"]
            updated.at[idx, "post_return_rate_pct"] = imp["post_return_rate_pct"]
            updated.at[idx, "absolute_change_pp"] = imp["absolute_change_pp"]
            updated.at[idx, "relative_change_pct"] = imp["relative_change_pct"]

    at._write_excel_workbook(updated, xlsx_path=at.TRACKER_XLSX)


def write_impact_report(
    cfg: dict,
    meta: dict,
    summary_df: pd.DataFrame,
    impact_df: pd.DataFrame,
    checks: list[tuple[str, bool, str]],
    test_note: str = "Run `.\\.venv\\Scripts\\pytest.exe tests/test_impact_measurement.py -v` for automated test status.",
) -> None:
    s_map = dict(zip(summary_df["metric"], summary_df["value"]))
    status_dist = impact_df["measurement_status"].value_counts().reset_index()
    status_dist.columns = ["measurement_status", "action_count"]

    measured = impact_df[impact_df["measurement_status"].isin(["Measured", "Attribution Confounded"])]
    val_lines = ["| # | Check | Result | Details |", "| ---: | --- | --- | --- |"]
    for i, (lbl, ok, det) in enumerate(checks, start=1):
        val_lines.append(f"| {i} | {lbl} | {'PASS' if ok else 'FAIL'} | `{det}` |")

    no_data_banner = (
        "> **Actual Impact Measurement Status: `Awaiting Intervention Data`**  \n"
        "> Zero interventions have currently been approved, resolved, and assigned a human-confirmed "
        "`intervention_effective_date`. Accordingly, zero pre/post impact percentages have been fabricated "
        "and `implementation_rate_pct` is reported as **`Unavailable`** (not `0%`)."
        if int(s_map["measured_interventions"]) == 0 and int(s_map["confounded_interventions"]) == 0
        else ""
    )

    report = f"""# Returns Radar — Intervention Impact Measurement Report

**Phase:** 12 — Intervention Impact Measurement and Business Performance Evaluation  
**Config:** `config/impact_config.json`  
**Engine:** `src/impact_measurement.py`  
**Runner:** `src/run_impact_measurement.py`  
**Outputs:** `data/processed/intervention_impact.csv`, `data/processed/impact_summary.csv`, `data/processed/impact_measurement_details.csv`, `dashboard/data/FactInterventionImpact.csv`, `dashboard/data/FactImpactSummary.csv`

{no_data_banner}

> **Synthetic Data Disclaimer:** Underlying transaction data is **synthetic and anonymised** — not actual Myntra data. Simple pre/post comparisons are descriptive and do not establish causation.

---

## A. Impact Measurement Overview

{_df_md(summary_df)}

---

## B. Measurement Methodology & C. Intervention Eligibility

- **Required eligibility:** `approval_status = 'Approved'`, `action_status = 'Resolved'`, valid human-entered `intervention_effective_date`, valid structured segment, non-overlapping complete pre/post periods, mature 30-day cohorts, and `>= {cfg['minimum_pre_intervention_sample']}` / `>= {cfg['minimum_post_intervention_sample']}` delivered items per period.
- **No silent fallbacks:** Unsupported segments return `Unsupported Segment` rather than falling back to the platform rate.

---

## D. Measurement Windows

| Parameter | Value |
| --- | --- |
| `measurement_window_days` | `{cfg['measurement_window_days']}` days |
| `wash_in_days` | `{cfg['wash_in_days']}` days |
| `return_observation_window_days` | `{meta['observation_window_days']}` days (from `dataset_metadata`) |
| `data_as_of_date` | `{meta['data_as_of_date']}` (from `dataset_metadata`) |
| Pre-period formula | `[D - W, D - 1]` |
| Post-period formula | `[D + wash_in, D + wash_in + W - 1]` |
| Maturity requirement | `post_period_end + {meta['observation_window_days']} days <= {meta['data_as_of_date']}` |

---

## E–H. Pre/Post Performance & Observed Changes

{_df_md(measured[['action_id', 'issue_id', 'affected_segment', 'intervention_effective_date', 'pre_delivered_items', 'pre_return_rate_pct', 'post_delivered_items', 'post_return_rate_pct', 'absolute_change_pp', 'relative_change_pct', 'relative_reduction_pct', 'measurement_status']])}

---

## I. Implementation Rate

`Implementation Rate = (Approved & Resolved Actions / Total Approved Actions) × 100`

- **Current value:** **`{s_map['implementation_rate_pct']}`** *(excludes `Pending Review`, `Rejected`, and `Deferred` actions).*

---

## J. Sample-Size Assessment

- `minimum_pre_intervention_sample = {cfg['minimum_pre_intervention_sample']}`
- `minimum_post_intervention_sample = {cfg['minimum_post_intervention_sample']}`
- Actions currently flagged `Insufficient Sample`: **`{s_map['insufficient_sample']}`**

---

## K. Attribution Limitations & L. Confounded Interventions

- Pre/post return-rate comparisons cannot prove causation due to order-volume shifts, seasonality, product/geographic/customer mix changes, and concurrent interventions.
- Overlapping actions sharing the same `issue_id` or physical segment across overlapping `[pre_start, post_end]` windows are automatically flagged **`Attribution Confounded`** (`{s_map['confounded_interventions']}` currently).

---

## M. Measurement Readiness Breakdown

{_df_md(status_dist)}

---

## N. Validation Results

{chr(10).join(val_lines)}

### Automated Tests (`tests/test_impact_measurement.py`)

{test_note}

---

## O. Business Interpretation

All **`{s_map['total_actions']}`** actions are currently unapproved proposals (`Pending Review` / `Proposed`) awaiting human governance decisions, operational execution, and confirmed `intervention_effective_date` entries. Actual impact evaluation will populate automatically when `src/run_impact_measurement.py` is re-run after interventions are completed and post-intervention cohorts mature.
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> int:
    cfg = im.load_impact_config()
    meta = im.load_dataset_metadata()
    obs_days = int(meta["observation_window_days"])
    as_of_date = str(meta["data_as_of_date"])

    # Refresh tracker structure cleanly preserving all existing manual edits
    at.initialise_action_tracker(preserve_existing=True)

    actions_df = im.load_action_records()
    findings_df = pd.read_csv(im.FINDINGS_CSV, dtype={"pincode": str})
    cohort_df = im.load_cleaned_cohort_data()

    impact_df, details_df = im.evaluate_all_interventions(
        actions_df, findings_df, cohort_df, cfg, as_of_date, obs_days
    )
    summary_df = im.calculate_impact_summary(actions_df, impact_df)
    checks = im.validate_impact_results(actions_df, impact_df)
    failed = [c for c in checks if not c[1]]

    # Save processed & Power BI exports
    im.IMPACT_OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    im.DASHBOARD_FACT_IMPACT_CSV.parent.mkdir(parents=True, exist_ok=True)
    impact_df.to_csv(im.IMPACT_OUTPUT_CSV, index=False, encoding="utf-8")
    summary_df.to_csv(im.IMPACT_SUMMARY_CSV, index=False, encoding="utf-8")
    details_df.to_csv(im.IMPACT_DETAILS_CSV, index=False, encoding="utf-8")
    impact_df.to_csv(im.DASHBOARD_FACT_IMPACT_CSV, index=False, encoding="utf-8")
    summary_df.to_csv(im.DASHBOARD_FACT_IMPACT_SUMMARY_CSV, index=False, encoding="utf-8")

    # Safely write system-maintained impact status back to Excel master & re-sync CSVs
    _sync_system_fields_to_tracker(actions_df, impact_df, as_of_date)
    sat.sync_tracker()

    write_impact_report(cfg, meta, summary_df, impact_df, checks)

    s_map = dict(zip(summary_df["metric"], summary_df["value"]))
    print("=== IMPACT MEASUREMENT SUMMARY ===")
    for k, v in s_map.items():
        print(f"  {k}: {v}")
    print(f"Validation checks: {len(checks) - len(failed)}/{len(checks)} PASS")
    if failed:
        print(f"FAILED: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
