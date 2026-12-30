"""Brand intervention and action-tracking engine for Returns Radar (Phase 11).

Manages the Excel master workbook (tracker/brand_action_tracker.xlsx) as the
single source of truth for reviewing, approving, assigning, executing, and
auditing evidence-linked business recommendations from Phase 09.

All initial actions start strictly as Pending Review / Proposed with zero
invented owners, dates, approvals, completions, or intervention measurements.

Note: All upstream analytical data is synthetic and anonymised.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from metrics import DB_PATH, load_metadata  # noqa: E402

RECS_CSV = PROJECT_ROOT / "data" / "processed" / "business_recommendations.csv"
FINDINGS_CSV = PROJECT_ROOT / "data" / "processed" / "root_cause_findings.csv"
TRACKER_DIR = PROJECT_ROOT / "tracker"
TRACKER_XLSX = TRACKER_DIR / "brand_action_tracker.xlsx"
TRACKER_CSV = TRACKER_DIR / "brand_action_tracker.csv"
SUMMARY_CSV = TRACKER_DIR / "action_tracker_summary.csv"
HISTORY_CSV = TRACKER_DIR / "action_history.csv"

DASHBOARD_FACT_ACTIONS_CSV = PROJECT_ROOT / "dashboard" / "data" / "FactActions.csv"
DASHBOARD_FACT_ACTION_SUMMARY_CSV = PROJECT_ROOT / "dashboard" / "data" / "FactActionSummary.csv"

ACTION_COLUMNS = [
    # Identification (1–10)
    "action_id",
    "recommendation_id",
    "issue_id",
    "anomaly_ids",
    "brand",
    "business_type",
    "detection_dimension",
    "affected_segment",
    "issue_category",
    "analysis_snapshot_date",
    # Business Issue (11–15)
    "priority",
    "observed_pattern",
    "supporting_evidence",
    "probable_root_cause",
    "recommended_fix",
    # Ownership (16–17)
    "functional_owner",
    "assigned_owner",
    # Approval (18–20)
    "approval_status",
    "approved_fix",
    "approved_date",
    # Execution (21–28)
    "action_status",
    "target_date",
    "started_date",
    "resolved_date",
    "intervention_effective_date",
    "resolution_notes",
    "blocked_reason",
    "cancellation_reason",
    # Pre-Intervention Measurement (29–33)
    "pre_intervention_start_date",
    "pre_intervention_end_date",
    "pre_eligible_delivered_items",
    "pre_returned_items",
    "pre_return_rate_pct",
    # Post-Intervention Measurement (34–38)
    "post_intervention_start_date",
    "post_intervention_end_date",
    "post_eligible_delivered_items",
    "post_returned_items",
    "post_return_rate_pct",
    # Impact Fields (39–42)
    "absolute_change_pp",
    "relative_change_pct",
    "impact_measurement_status",
    "impact_last_calculated_date",
    # Tracking (43–45)
    "notes",
    "created_from_source",
    "last_updated_date",
]

SYSTEM_IMPACT_COLUMNS = {
    "impact_measurement_status",
    "impact_last_calculated_date",
    "pre_intervention_start_date",
    "pre_intervention_end_date",
    "pre_eligible_delivered_items",
    "pre_returned_items",
    "pre_return_rate_pct",
    "post_intervention_start_date",
    "post_intervention_end_date",
    "post_eligible_delivered_items",
    "post_returned_items",
    "post_return_rate_pct",
    "absolute_change_pp",
    "relative_change_pct",
}

EDITABLE_COLUMNS = {
    "assigned_owner",
    "approval_status",
    "approved_fix",
    "approved_date",
    "action_status",
    "target_date",
    "started_date",
    "resolved_date",
    "intervention_effective_date",
    "resolution_notes",
    "blocked_reason",
    "cancellation_reason",
    "pre_intervention_start_date",
    "pre_intervention_end_date",
    "pre_eligible_delivered_items",
    "pre_returned_items",
    "pre_return_rate_pct",
    "post_intervention_start_date",
    "post_intervention_end_date",
    "post_eligible_delivered_items",
    "post_returned_items",
    "post_return_rate_pct",
    "absolute_change_pp",
    "relative_change_pct",
    "impact_measurement_status",
    "impact_last_calculated_date",
    "notes",
    "last_updated_date",
}

DATE_COLUMNS = [
    "analysis_snapshot_date",
    "approved_date",
    "target_date",
    "started_date",
    "resolved_date",
    "intervention_effective_date",
    "pre_intervention_start_date",
    "pre_intervention_end_date",
    "post_intervention_start_date",
    "post_intervention_end_date",
    "impact_last_calculated_date",
    "last_updated_date",
]

INT_COLUMNS = [
    "pre_eligible_delivered_items",
    "pre_returned_items",
    "post_eligible_delivered_items",
    "post_returned_items",
]

PCT_COLUMNS = [
    "pre_return_rate_pct",
    "post_return_rate_pct",
    "absolute_change_pp",
    "relative_change_pct",
]

HISTORY_COLUMNS = [
    "event_id",
    "action_id",
    "changed_field",
    "old_value",
    "new_value",
    "event_date",
    "changed_by",
]

VALID_APPROVAL_STATUSES = {"Pending Review", "Approved", "Rejected", "Deferred"}
VALID_ACTION_STATUSES = {"Proposed", "Open", "In Progress", "Blocked", "Resolved", "Cancelled"}

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _clean_str(val: object) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    return "" if s.lower() == "nan" else s


def _stable_fingerprint(rec: pd.Series) -> str:
    raw = "|".join([
        _clean_str(rec.get("issue_id", "")),
        _clean_str(rec.get("recommended_action", rec.get("recommended_fix", ""))),
        _clean_str(rec.get("functional_owner", "")),
    ])
    return "FP-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12].upper()


def _mapping_key(row: pd.Series) -> str:
    rec_id = _clean_str(row.get("recommendation_id", ""))
    return rec_id if rec_id else _stable_fingerprint(row)


def _blank_df(cols: list[str]) -> pd.DataFrame:
    return pd.DataFrame(columns=cols)


# ---------------------------------------------------------------------------
# 1. Load & Save Excel Master Safely (atomic replace)
# ---------------------------------------------------------------------------

def load_action_tracker(xlsx_path: Path = TRACKER_XLSX) -> pd.DataFrame:
    """Load the Action Register sheet from the Excel master workbook."""
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Action tracker workbook not found: {xlsx_path}")
    wb = openpyxl.load_workbook(str(xlsx_path), data_only=True)
    try:
        if "Action Register" not in wb.sheetnames:
            raise ValueError(f"'Action Register' sheet missing in {xlsx_path}")
        ws = wb["Action Register"]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows:
        return _blank_df(ACTION_COLUMNS)
    headers = [str(h) if h is not None else "" for h in rows[0]]
    data_rows = [r for r in rows[1:] if any(cell is not None and str(cell).strip() != "" for cell in r)]
    df = pd.DataFrame(data_rows, columns=headers)
    for col in ACTION_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[ACTION_COLUMNS].copy()
    for col in DATE_COLUMNS:
        df[col] = df[col].apply(_clean_str)
    for col in ACTION_COLUMNS:
        if col not in INT_COLUMNS and col not in PCT_COLUMNS and col not in DATE_COLUMNS:
            df[col] = df[col].apply(_clean_str)
    return df.reset_index(drop=True)


def _write_excel_workbook(actions_df: pd.DataFrame, xlsx_path: Path = TRACKER_XLSX) -> None:
    """Write formatted 3-sheet Excel workbook atomically without VBA macros."""
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    # Palette (aligned with Returns Radar theme)
    navy_fill = PatternFill("solid", fgColor="1E293B")
    teal_fill = PatternFill("solid", fgColor="0F766E")
    slate_fill = PatternFill("solid", fgColor="475569")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="0F172A")
    title_font = Font(name="Calibri", size=14, bold=True, color="1E293B")
    sec_font = Font(name="Calibri", size=11, bold=True, color="0F766E")

    # ---------------- Sheet 1: Action Register ----------------
    ws = wb.active
    ws.title = "Action Register"

    ident_biz = set(ACTION_COLUMNS[:16])
    measure_cols = SYSTEM_IMPACT_COLUMNS

    for col_idx, col_name in enumerate(ACTION_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if col_name in measure_cols:
            cell.fill = slate_fill
        elif col_name in EDITABLE_COLUMNS:
            cell.fill = teal_fill
        else:
            cell.fill = navy_fill

    for r_idx, (_, rec) in enumerate(actions_df.iterrows(), start=2):
        for c_idx, col_name in enumerate(ACTION_COLUMNS, start=1):
            val = rec[col_name]
            if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
                out_val: Any = None
            elif col_name in INT_COLUMNS:
                out_val = int(float(val))
            elif col_name in PCT_COLUMNS:
                out_val = float(val)
            else:
                out_val = str(val)
            cell = ws.cell(row=r_idx, column=c_idx, value=out_val)
            cell.font = body_font
            cell.alignment = Alignment(vertical="top", wrap_text=(col_name in ("observed_pattern", "supporting_evidence", "recommended_fix", "resolution_notes", "notes")))
            if col_name in DATE_COLUMNS:
                cell.number_format = "yyyy-mm-dd"
            elif col_name in PCT_COLUMNS:
                cell.number_format = "0.00"
            elif col_name in INT_COLUMNS:
                cell.number_format = "#,##0"

    ws.freeze_panes = "D2"
    ws.row_dimensions[1].height = 28

    # Structured Excel Table (with AutoFilter)
    last_row = max(2, len(actions_df) + 1)
    last_col_letter = get_column_letter(len(ACTION_COLUMNS))
    table_ref = f"A1:{last_col_letter}{last_row}"
    tbl = Table(displayName="ActionRegisterTable", ref=table_ref)
    tbl.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
        showRowStripes=True, showColumnStripes=False,
    )
    ws.add_table(tbl)

    # Column widths
    width_overrides = {
        "action_id": 12, "recommendation_id": 14, "issue_id": 12, "anomaly_ids": 18,
        "observed_pattern": 36, "supporting_evidence": 42, "probable_root_cause": 30,
        "recommended_fix": 46, "resolution_notes": 32, "notes": 26,
        "affected_segment": 26, "functional_owner": 22, "assigned_owner": 18,
    }
    for c_idx, col_name in enumerate(ACTION_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = width_overrides.get(col_name, 18)

    # Dropdown validations for Approval & Action Status (covers future rows up to 500)
    app_col = get_column_letter(ACTION_COLUMNS.index("approval_status") + 1)
    act_col = get_column_letter(ACTION_COLUMNS.index("action_status") + 1)
    dv_app = DataValidation(type="list", formula1='"Pending Review,Approved,Rejected,Deferred"', allow_blank=False)
    dv_act = DataValidation(type="list", formula1='"Proposed,Open,In Progress,Blocked,Resolved,Cancelled"', allow_blank=False)
    ws.add_data_validation(dv_app)
    ws.add_data_validation(dv_act)
    dv_app.add(f"{app_col}2:{app_col}500")
    dv_act.add(f"{act_col}2:{act_col}500")

    # Conditional formatting for Priority column
    pri_col = get_column_letter(ACTION_COLUMNS.index("priority") + 1)
    pri_range = f"{pri_col}2:{pri_col}500"
    for label, bg, fg in [
        ('"Critical"', "FEE2E2", "991B1B"),
        ('"High Priority"', "FFEDD5", "9A3412"),
        ('"Watchlist"', "FEF3C7", "92400E"),
        ('"Normal"', "F1F5F9", "334155"),
    ]:
        ws.conditional_formatting.add(
            pri_range,
            CellIsRule(operator="equal", formula=[label], fill=PatternFill("solid", fgColor=bg), font=Font(bold=True, color=fg)),
        )

    # ---------------- Sheet 2: Dashboard Summary (formula-driven) ----------------
    ws_sum = wb.create_sheet(title="Dashboard Summary")
    ws_sum["A1"] = "RETURNS RADAR — BRAND ACTION TRACKER SUMMARY"
    ws_sum["A1"].font = title_font
    ws_sum["A2"] = "Dynamic Excel formulas referencing 'Action Register' (rows 2–500). Zero VBA macros."
    ws_sum["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    owner_col = get_column_letter(ACTION_COLUMNS.index("functional_owner") + 1)
    summary_rows = [
        ("OVERALL STATUS & APPROVAL", ""),
        ("Total Actions", "=COUNTA('Action Register'!$A$2:$A$500)"),
        ("Pending Review", f"=COUNTIF('Action Register'!${app_col}$2:${app_col}$500,\"Pending Review\")"),
        ("Approved (Agreed Fixes)", f"=COUNTIF('Action Register'!${app_col}$2:${app_col}$500,\"Approved\")"),
        ("Rejected", f"=COUNTIF('Action Register'!${app_col}$2:${app_col}$500,\"Rejected\")"),
        ("Deferred", f"=COUNTIF('Action Register'!${app_col}$2:${app_col}$500,\"Deferred\")"),
        ("Proposed", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"Proposed\")"),
        ("Open", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"Open\")"),
        ("In Progress", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"In Progress\")"),
        ("Blocked", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"Blocked\")"),
        ("Resolved (All)", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"Resolved\")"),
        ("Approved & Resolved", f"=COUNTIFS('Action Register'!${app_col}$2:${app_col}$500,\"Approved\",'Action Register'!${act_col}$2:${act_col}$500,\"Resolved\")"),
        ("Cancelled", f"=COUNTIF('Action Register'!${act_col}$2:${act_col}$500,\"Cancelled\")"),
        ("Implementation Rate (%)", "=IF(B7=0,\"Unavailable\",ROUND(100*B15/B7,2))"),
    ]
    row_ptr = 4
    for lbl, formula in summary_rows:
        ws_sum.cell(row=row_ptr, column=1, value=lbl).font = sec_font if formula == "" else body_font
        if formula != "":
            val_cell = ws_sum.cell(row=row_ptr, column=2, value=formula)
            val_cell.font = Font(name="Calibri", size=10, bold=(lbl in ("Total Actions", "Implementation Rate (%)")))
        row_ptr += 1

    # Priority breakdown
    row_ptr += 1
    ws_sum.cell(row=row_ptr, column=1, value="ACTIONS BY PRIORITY").font = sec_font
    ws_sum.cell(row=row_ptr, column=2, value="Count").font = sec_font
    row_ptr += 1
    for p_lbl in ("Critical", "High Priority", "Watchlist", "Normal"):
        ws_sum.cell(row=row_ptr, column=1, value=p_lbl).font = body_font
        ws_sum.cell(row=row_ptr, column=2, value=f"=COUNTIF('Action Register'!${pri_col}$2:${pri_col}$500,\"{p_lbl}\")").font = body_font
        row_ptr += 1

    # Functional owner breakdown
    row_ptr += 1
    ws_sum.cell(row=row_ptr, column=1, value="ACTIONS BY FUNCTIONAL OWNER").font = sec_font
    ws_sum.cell(row=row_ptr, column=2, value="Count").font = sec_font
    row_ptr += 1
    owners = sorted(actions_df["functional_owner"].dropna().unique().tolist())
    for own in owners:
        ws_sum.cell(row=row_ptr, column=1, value=own).font = body_font
        ws_sum.cell(row=row_ptr, column=2, value=f"=COUNTIF('Action Register'!${owner_col}$2:${owner_col}$500,\"{own}\")").font = body_font
        row_ptr += 1

    ws_sum.column_dimensions["A"].width = 34
    ws_sum.column_dimensions["B"].width = 20

    # ---------------- Sheet 3: Instructions ----------------
    ws_ins = wb.create_sheet(title="Instructions")
    ws_ins["A1"] = "RETURNS RADAR — ACTION TRACKER OPERATING INSTRUCTIONS"
    ws_ins["A1"].font = title_font
    instructions = [
        ("1. Single Source of Truth", "This Excel workbook (tracker/brand_action_tracker.xlsx) is the master human-editable register. Do NOT edit brand_action_tracker.csv directly."),
        ("2. Review Recommendations", "Inspect each row's observed_pattern, supporting_evidence, probable_root_cause, and recommended_fix. Initial rows start as Pending Review / Proposed."),
        ("3. Approval / Rejection", "Set approval_status via dropdown (Pending Review, Approved, Rejected, Deferred). When approving, record approved_fix and approved_date (YYYY-MM-DD)."),
        ("4. Owner Assignment", "functional_owner comes from Phase 09 recommendations. Enter assigned_owner manually once a human owner is confirmed (do not invent names)."),
        ("5. Updating Execution Status", "Use action_status dropdown (Proposed, Open, In Progress, Blocked, Resolved, Cancelled). Open/In Progress/Resolved require approval_status = Approved."),
        ("6. Target & Completion Dates", "Enter ISO YYYY-MM-DD dates. target_date and started_date cannot precede approved_date; resolved_date cannot precede started_date."),
        ("7. Resolution / Blocked / Cancelled", "Resolved requires resolved_date + resolution_notes. Blocked requires blocked_reason. Cancelled requires cancellation_reason."),
        ("8. Synchronise CSV & Power BI", "After saving edits, run: .\\.venv\\Scripts\\python.exe src\\sync_action_tracker.py to validate and regenerate CSV + dashboard/data exports."),
        ("9. Audit History Caveat", "Updates performed via src/action_tracker.py append events to tracker/action_history.csv. Direct manual Excel edits cannot emit individual row-change events automatically."),
        ("10. Measurement Readiness", "Leave pre/post intervention and impact columns blank until approved interventions and mature outcome windows are established in Phase 12."),
    ]
    r_num = 3
    for heading, body in instructions:
        ws_ins.cell(row=r_num, column=1, value=heading).font = sec_font
        c = ws_ins.cell(row=r_num, column=2, value=body)
        c.font = body_font
        c.alignment = Alignment(wrap_text=True, vertical="top")
        r_num += 1
    ws_ins.column_dimensions["A"].width = 32
    ws_ins.column_dimensions["B"].width = 96

    # Atomic replace via temporary file in same directory
    fd, tmp_name = tempfile.mkstemp(prefix=".action_tracker_", suffix=".tmp.xlsx", dir=str(xlsx_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        wb.save(str(tmp_path))
        wb.close()
        os.replace(tmp_path, xlsx_path)
    except Exception:
        wb.close()
        tmp_path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# 2 & 14. Initialise / Regenerate While Preserving Existing User Edits
# ---------------------------------------------------------------------------

def preserve_existing_action_updates(new_df: pd.DataFrame, existing_df: pd.DataFrame) -> pd.DataFrame:
    """Merge existing manual edits onto newly generated rows keyed by recommendation_id / fingerprint."""
    if existing_df.empty:
        return new_df

    existing_by_key: dict[str, pd.Series] = {}
    for _, row in existing_df.iterrows():
        existing_by_key[_mapping_key(row)] = row

    out = new_df.copy()
    for idx, row in out.iterrows():
        key = _mapping_key(row)
        if key in existing_by_key:
            old = existing_by_key[key]
            # Preserve stable action_id and every editable column
            out.at[idx, "action_id"] = old["action_id"]
            for col in EDITABLE_COLUMNS:
                out.at[idx, col] = old[col]
    return out


def _build_seed_dataframe(
    recs_df: pd.DataFrame,
    findings_df: pd.DataFrame,
    snapshot_date: str,
    source_label: str = "data/processed/business_recommendations.csv",
) -> pd.DataFrame:
    """Construct clean Proposed / Pending Review action rows from recommendations."""
    rc_map = findings_df.set_index("issue_id").to_dict("index")

    ordered = recs_df.copy()
    if "recommendation_id" in ordered.columns:
        ordered = ordered.sort_values("recommendation_id").reset_index(drop=True)

    rows: list[dict[str, Any]] = []
    for idx, r in ordered.iterrows():
        issue_id = _clean_str(r["issue_id"])
        if issue_id not in rc_map:
            raise ValueError(f"Recommendation references unknown issue_id={issue_id!r}")
        rc = rc_map[issue_id]
        rec_id = _clean_str(r.get("recommendation_id", "")) or _stable_fingerprint(r)

        rows.append({
            "action_id": f"ACT-{idx + 1:04d}",
            "recommendation_id": rec_id,
            "issue_id": issue_id,
            "anomaly_ids": _clean_str(rc.get("original_anomaly_ids", "")),
            "brand": _clean_str(rc.get("brand", "")),
            "business_type": _clean_str(rc.get("business_type", "")),
            "detection_dimension": _clean_str(r.get("dimension", rc.get("canonical_dimension", ""))),
            "affected_segment": _clean_str(r.get("segment", rc.get("canonical_segment", ""))),
            "issue_category": _clean_str(rc.get("category", "")),
            "analysis_snapshot_date": snapshot_date,
            "priority": _clean_str(r.get("priority", rc.get("priority", ""))),
            "observed_pattern": _clean_str(rc.get("evidence_explanation", "")),
            "supporting_evidence": _clean_str(r.get("supporting_evidence", "")),
            "probable_root_cause": _clean_str(r.get("probable_driver", rc.get("probable_driver", ""))),
            "recommended_fix": _clean_str(r.get("recommended_action", "")),
            "functional_owner": _clean_str(r.get("functional_owner", "")),
            "assigned_owner": "",
            "approval_status": "Pending Review",
            "approved_fix": "",
            "approved_date": "",
            "action_status": "Proposed",
            "target_date": "",
            "started_date": "",
            "resolved_date": "",
            "intervention_effective_date": "",
            "resolution_notes": "",
            "blocked_reason": "",
            "cancellation_reason": "",
            "pre_intervention_start_date": "",
            "pre_intervention_end_date": "",
            "pre_eligible_delivered_items": "",
            "pre_returned_items": "",
            "pre_return_rate_pct": "",
            "post_intervention_start_date": "",
            "post_intervention_end_date": "",
            "post_eligible_delivered_items": "",
            "post_returned_items": "",
            "post_return_rate_pct": "",
            "absolute_change_pp": "",
            "relative_change_pct": "",
            "impact_measurement_status": "",
            "impact_last_calculated_date": "",
            "notes": "",
            "created_from_source": source_label,
            "last_updated_date": "",
        })
    return pd.DataFrame(rows, columns=ACTION_COLUMNS)


def initialise_action_tracker(
    recs_csv: Path = RECS_CSV,
    findings_csv: Path = FINDINGS_CSV,
    xlsx_path: Path = TRACKER_XLSX,
    history_csv: Path = HISTORY_CSV,
    db_path: Path = DB_PATH,
    preserve_existing: bool = True,
) -> pd.DataFrame:
    """Create or safely refresh the Excel master action register."""
    meta = load_metadata(db_path=db_path)
    snapshot_date = str(meta["data_as_of_date"])
    recs_df = pd.read_csv(recs_csv)
    findings_df = pd.read_csv(findings_csv, dtype={"pincode": str})

    seed_df = _build_seed_dataframe(recs_df, findings_df, snapshot_date=snapshot_date)

    if preserve_existing and xlsx_path.exists():
        existing_df = load_action_tracker(xlsx_path)
        seed_df = preserve_existing_action_updates(seed_df, existing_df)

    # Validate before writing
    errors = validate_action_records(seed_df, findings_df=findings_df, recs_df=recs_df)
    if errors:
        raise ValueError(f"Action tracker validation failed before write: {errors}")

    _write_excel_workbook(seed_df, xlsx_path=xlsx_path)

    # Initialise empty append-only history file with header if absent
    if not history_csv.exists():
        history_csv.parent.mkdir(parents=True, exist_ok=True)
        _blank_df(HISTORY_COLUMNS).to_csv(history_csv, index=False, encoding="utf-8")

    return seed_df


# ---------------------------------------------------------------------------
# 3–4, 12–13. Validation Suite
# ---------------------------------------------------------------------------

def validate_status_transitions(row: pd.Series | dict[str, Any]) -> list[str]:
    """Validate workflow rules 1–8 for a single action record."""
    errors: list[str] = []
    aid = _clean_str(row.get("action_id", "?"))
    app = _clean_str(row.get("approval_status", ""))
    act = _clean_str(row.get("action_status", ""))
    res_date = _clean_str(row.get("resolved_date", ""))
    res_notes = _clean_str(row.get("resolution_notes", ""))
    blk_reason = _clean_str(row.get("blocked_reason", ""))
    can_reason = _clean_str(row.get("cancellation_reason", ""))

    if app not in VALID_APPROVAL_STATUSES:
        errors.append(f"{aid}: invalid approval_status={app!r}")
    if act not in VALID_ACTION_STATUSES:
        errors.append(f"{aid}: invalid action_status={act!r}")

    if act in ("Open", "In Progress", "Resolved") and app != "Approved":
        errors.append(f"{aid}: action_status={act!r} requires approval_status='Approved' (got {app!r})")
    if act == "Resolved" and not res_date:
        errors.append(f"{aid}: Resolved action requires resolved_date")
    if act == "Resolved" and not res_notes:
        errors.append(f"{aid}: Resolved action requires resolution_notes")
    if act == "Blocked" and not blk_reason:
        errors.append(f"{aid}: Blocked action requires blocked_reason")
    if act == "Cancelled" and not can_reason:
        errors.append(f"{aid}: Cancelled action requires cancellation_reason")
    if app == "Rejected" and act in ("Open", "In Progress", "Resolved"):
        errors.append(f"{aid}: Rejected action cannot have action_status={act!r}")
    if app == "Deferred" and act == "Resolved":
        errors.append(f"{aid}: Deferred action cannot be marked Resolved without approval")
    return errors


def validate_date_consistency(row: pd.Series | dict[str, Any]) -> list[str]:
    """Validate ISO YYYY-MM-DD formatting and chronological rules 9–12."""
    errors: list[str] = []
    aid = _clean_str(row.get("action_id", "?"))
    parsed: dict[str, pd.Timestamp] = {}

    for col in DATE_COLUMNS:
        raw = _clean_str(row.get(col, ""))
        if not raw:
            continue
        if not ISO_DATE_RE.match(raw):
            errors.append(f"{aid}: {col}={raw!r} is not ISO YYYY-MM-DD")
            continue
        ts = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce")
        if pd.isna(ts):
            errors.append(f"{aid}: {col}={raw!r} is not a valid calendar date")
            continue
        parsed[col] = ts

    if "target_date" in parsed and "approved_date" in parsed and parsed["target_date"] < parsed["approved_date"]:
        errors.append(f"{aid}: target_date precedes approved_date")
    if "started_date" in parsed and "approved_date" in parsed and parsed["started_date"] < parsed["approved_date"]:
        errors.append(f"{aid}: started_date precedes approved_date")
    if "resolved_date" in parsed and "started_date" in parsed and parsed["resolved_date"] < parsed["started_date"]:
        errors.append(f"{aid}: resolved_date precedes started_date")
    if "pre_intervention_end_date" in parsed and "pre_intervention_start_date" in parsed and parsed["pre_intervention_end_date"] < parsed["pre_intervention_start_date"]:
        errors.append(f"{aid}: pre_intervention_end_date precedes pre_intervention_start_date")
    if "post_intervention_end_date" in parsed and "post_intervention_start_date" in parsed and parsed["post_intervention_end_date"] < parsed["post_intervention_start_date"]:
        errors.append(f"{aid}: post_intervention_end_date precedes post_intervention_start_date")
    if "intervention_effective_date" in parsed and "approved_date" in parsed and parsed["intervention_effective_date"] < parsed["approved_date"]:
        errors.append(f"{aid}: intervention_effective_date precedes approved_date")
    return errors


def validate_recommendation_links(
    actions_df: pd.DataFrame,
    findings_df: pd.DataFrame | None = None,
    recs_df: pd.DataFrame | None = None,
) -> list[str]:
    """Verify every issue_id and recommendation_id maps cleanly to Phase 09 artifacts."""
    errors: list[str] = []
    if findings_df is not None:
        valid_issues = set(findings_df["issue_id"].astype(str))
        bad_issues = sorted(set(actions_df["issue_id"].astype(str)) - valid_issues)
        if bad_issues:
            errors.append(f"Unknown issue_id references: {bad_issues}")
    if recs_df is not None and "recommendation_id" in recs_df.columns:
        valid_recs = set(recs_df["recommendation_id"].astype(str))
        bad_recs = sorted(set(actions_df["recommendation_id"].astype(str)) - valid_recs)
        if bad_recs:
            errors.append(f"Unknown recommendation_id references: {bad_recs}")
    return errors


def validate_action_records(
    actions_df: pd.DataFrame,
    findings_df: pd.DataFrame | None = None,
    recs_df: pd.DataFrame | None = None,
) -> list[str]:
    """Run full structural, uniqueness, transition, date, numeric, and FK validation."""
    errors: list[str] = []
    missing_cols = [c for c in ACTION_COLUMNS if c not in actions_df.columns]
    if missing_cols:
        return [f"Missing required action columns: {missing_cols}"]

    if actions_df["action_id"].duplicated().any():
        errors.append("Duplicate action_id values found")
    if (actions_df["action_id"].apply(_clean_str) == "").any():
        errors.append("Blank action_id values found")

    errors.extend(validate_recommendation_links(actions_df, findings_df=findings_df, recs_df=recs_df))

    for _, row in actions_df.iterrows():
        errors.extend(validate_status_transitions(row))
        errors.extend(validate_date_consistency(row))
        aid = _clean_str(row["action_id"])
        for col in INT_COLUMNS:
            raw = _clean_str(row[col])
            if raw:
                try:
                    val = float(raw)
                    if val < 0 or (val % 1) != 0:
                        errors.append(f"{aid}: {col} must be a non-negative integer (got {raw!r})")
                except ValueError:
                    errors.append(f"{aid}: {col} is not numeric (got {raw!r})")
        for col in PCT_COLUMNS:
            raw = _clean_str(row[col])
            if raw:
                try:
                    float(raw)
                except ValueError:
                    errors.append(f"{aid}: {col} is not numeric (got {raw!r})")
    return errors


# ---------------------------------------------------------------------------
# 5–6. Audited Action Updates & Append-Only History
# ---------------------------------------------------------------------------

def record_action_history(
    action_id: str,
    changes: dict[str, tuple[str, str]],
    event_date: str | None = None,
    changed_by: str = "",
    history_csv: Path = HISTORY_CSV,
) -> int:
    """Append field-level audit events to tracker/action_history.csv (never mutates past rows)."""
    if not changes:
        return 0
    history_csv.parent.mkdir(parents=True, exist_ok=True)
    if history_csv.exists():
        existing = pd.read_csv(history_csv)
        next_num = len(existing) + 1
    else:
        existing = _blank_df(HISTORY_COLUMNS)
        next_num = 1

    ev_date = event_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new_rows = []
    for field_name, (old_v, new_v) in changes.items():
        new_rows.append({
            "event_id": f"EVT-{next_num:05d}",
            "action_id": action_id,
            "changed_field": field_name,
            "old_value": old_v,
            "new_value": new_v,
            "event_date": ev_date,
            "changed_by": changed_by,
        })
        next_num += 1

    combined = pd.concat([existing, pd.DataFrame(new_rows, columns=HISTORY_COLUMNS)], ignore_index=True)
    combined.to_csv(history_csv, index=False, encoding="utf-8")
    return len(new_rows)


def update_action(
    action_id: str,
    updates: dict[str, Any],
    xlsx_path: Path = TRACKER_XLSX,
    history_csv: Path = HISTORY_CSV,
    changed_by: str = "",
    event_date: str | None = None,
) -> pd.DataFrame:
    """Validate and apply updates to one action in Excel master, logging audit history."""
    df = load_action_tracker(xlsx_path)
    matches = df.index[df["action_id"] == action_id].tolist()
    if len(matches) != 1:
        raise KeyError(f"Expected exactly 1 row for action_id={action_id!r}, found {len(matches)}")
    idx = matches[0]

    bad_fields = [k for k in updates if k not in EDITABLE_COLUMNS]
    if bad_fields:
        raise ValueError(f"Cannot modify non-editable fields: {bad_fields}")

    changes: dict[str, tuple[str, str]] = {}
    candidate = df.copy()
    for field_name, new_val in updates.items():
        old_s = _clean_str(candidate.at[idx, field_name])
        new_s = _clean_str(new_val)
        if old_s != new_s:
            candidate.at[idx, field_name] = new_s
            changes[field_name] = (old_s, new_s)

    if changes:
        ev_date = event_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        old_lu = _clean_str(candidate.at[idx, "last_updated_date"])
        if "last_updated_date" not in changes:
            candidate.at[idx, "last_updated_date"] = ev_date
            changes["last_updated_date"] = (old_lu, ev_date)

        row_errors = validate_status_transitions(candidate.loc[idx]) + validate_date_consistency(candidate.loc[idx])
        if row_errors:
            raise ValueError(f"Invalid update for {action_id}: {row_errors}")

        _write_excel_workbook(candidate, xlsx_path=xlsx_path)
        record_action_history(action_id, changes, event_date=ev_date, changed_by=changed_by, history_csv=history_csv)
    return candidate


# ---------------------------------------------------------------------------
# 7–11. Summary & Implementation-Rate Calculations
# ---------------------------------------------------------------------------

def calculate_implementation_rate(actions_df: pd.DataFrame) -> float | None:
    """Agreed Fixes Completed / Total Agreed Fixes * 100; None if 0 Approved."""
    agreed = actions_df[actions_df["approval_status"] == "Approved"]
    total_agreed = int(len(agreed))
    if total_agreed == 0:
        return None
    completed = int((agreed["action_status"] == "Resolved").sum())
    return round(100.0 * completed / total_agreed, 2)


def calculate_priority_distribution(actions_df: pd.DataFrame) -> pd.DataFrame:
    order = ["Critical", "High Priority", "Watchlist", "Normal"]
    counts = actions_df["priority"].value_counts().to_dict()
    return pd.DataFrame([{"priority": p, "action_count": int(counts.get(p, 0))} for p in order])


def calculate_owner_workload(actions_df: pd.DataFrame) -> pd.DataFrame:
    grp = actions_df.groupby("functional_owner", as_index=False).agg(
        total_actions=("action_id", "count"),
        approved_actions=("approval_status", lambda s: int((s == "Approved").sum())),
        in_progress_actions=("action_status", lambda s: int((s == "In Progress").sum())),
        resolved_actions=("action_status", lambda s: int((s == "Resolved").sum())),
        blocked_actions=("action_status", lambda s: int((s == "Blocked").sum())),
    )
    return grp.sort_values(["total_actions", "functional_owner"], ascending=[False, True]).reset_index(drop=True)


def calculate_issue_action_status(actions_df: pd.DataFrame) -> pd.DataFrame:
    grp = actions_df.groupby("issue_id", as_index=False).agg(
        total_actions=("action_id", "count"),
        approved_actions=("approval_status", lambda s: int((s == "Approved").sum())),
        in_progress_actions=("action_status", lambda s: int((s == "In Progress").sum())),
        resolved_actions=("action_status", lambda s: int((s == "Resolved").sum())),
        blocked_actions=("action_status", lambda s: int((s == "Blocked").sum())),
        cancelled_actions=("action_status", lambda s: int((s == "Cancelled").sum())),
    )
    grp["outstanding_actions"] = grp["total_actions"] - grp["resolved_actions"] - grp["cancelled_actions"]
    return grp.sort_values("issue_id").reset_index(drop=True)


def calculate_action_summary(actions_df: pd.DataFrame) -> pd.DataFrame:
    """Tidy summary table covering overall counts, approval, status, priority, owner, impl rate."""
    impl_rate = calculate_implementation_rate(actions_df)
    rows: list[dict[str, Any]] = [
        {"section": "overall", "metric": "total_recommendations", "value": len(actions_df)},
        {"section": "overall", "metric": "unique_issues_covered", "value": int(actions_df["issue_id"].nunique())},
        {"section": "approval", "metric": "Pending Review", "value": int((actions_df["approval_status"] == "Pending Review").sum())},
        {"section": "approval", "metric": "Approved", "value": int((actions_df["approval_status"] == "Approved").sum())},
        {"section": "approval", "metric": "Rejected", "value": int((actions_df["approval_status"] == "Rejected").sum())},
        {"section": "approval", "metric": "Deferred", "value": int((actions_df["approval_status"] == "Deferred").sum())},
        {"section": "status", "metric": "Proposed", "value": int((actions_df["action_status"] == "Proposed").sum())},
        {"section": "status", "metric": "Open", "value": int((actions_df["action_status"] == "Open").sum())},
        {"section": "status", "metric": "In Progress", "value": int((actions_df["action_status"] == "In Progress").sum())},
        {"section": "status", "metric": "Blocked", "value": int((actions_df["action_status"] == "Blocked").sum())},
        {"section": "status", "metric": "Resolved", "value": int((actions_df["action_status"] == "Resolved").sum())},
        {"section": "status", "metric": "Cancelled", "value": int((actions_df["action_status"] == "Cancelled").sum())},
        {"section": "kpi", "metric": "implementation_rate_pct", "value": "Unavailable" if impl_rate is None else f"{impl_rate:.2f}"},
    ]
    for _, r in calculate_priority_distribution(actions_df).iterrows():
        rows.append({"section": "priority", "metric": r["priority"], "value": int(r["action_count"])})
    for _, r in calculate_owner_workload(actions_df).iterrows():
        rows.append({"section": "functional_owner", "metric": r["functional_owner"], "value": int(r["total_actions"])})
    return pd.DataFrame(rows)


def main() -> int:
    df = initialise_action_tracker(preserve_existing=True)
    impl_rate = calculate_implementation_rate(df)
    print(f"Initialised/verified Excel master -> {TRACKER_XLSX} ({len(df)} actions)")
    print(f"Unique business issues covered: {df['issue_id'].nunique()}")
    print("Approval distribution:", df["approval_status"].value_counts().to_dict())
    print("Action status distribution:", df["action_status"].value_counts().to_dict())
    print(f"Implementation rate: {'Unavailable' if impl_rate is None else f'{impl_rate:.2f}%'}")
    print(f"Audit history -> {HISTORY_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
