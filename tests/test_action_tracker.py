"""Automated pytest suite for Phase 11 Brand Intervention & Action Tracker."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import action_tracker as at  # noqa: E402
import sync_action_tracker as sat  # noqa: E402


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


@pytest.fixture(scope="module")
def tracker_df() -> pd.DataFrame:
    return at.load_action_tracker(at.TRACKER_XLSX)


# 1–3. Workbook exists, required sheets & columns
def test_workbook_sheets_and_columns(tracker_df: pd.DataFrame) -> None:
    assert at.TRACKER_XLSX.exists()
    wb = openpyxl.load_workbook(str(at.TRACKER_XLSX), data_only=False)
    try:
        assert wb.sheetnames == ["Action Register", "Dashboard Summary", "Instructions"]
        ws_sum = wb["Dashboard Summary"]
        # Confirm formula-driven summary (no hardcoded static numbers for Total Actions)
        assert str(ws_sum["B5"].value).startswith("=COUNTA(")
        assert "Unavailable" in str(ws_sum["B17"].value)
    finally:
        wb.close()
    assert list(tracker_df.columns) == at.ACTION_COLUMNS
    assert len(tracker_df.columns) == 45


# 4–8. Initial count, unique/stable IDs, valid issue_id & recommendation_id
def test_initial_counts_and_valid_links(tracker_df: pd.DataFrame) -> None:
    recs = pd.read_csv(at.RECS_CSV)
    rc = pd.read_csv(at.FINDINGS_CSV, dtype={"pincode": str})
    assert len(tracker_df) == len(recs) == 89
    assert tracker_df["action_id"].duplicated().sum() == 0
    assert tracker_df["recommendation_id"].duplicated().sum() == 0
    assert tracker_df["issue_id"].isin(set(rc["issue_id"])).all()
    assert tracker_df["recommendation_id"].isin(set(recs["recommendation_id"])).all()


# 9–15. Strict Pending Review / Proposed, zero invented owners/dates/measurements
def test_initial_blank_and_unapproved_state(tracker_df: pd.DataFrame) -> None:
    assert (tracker_df["approval_status"] == "Pending Review").all()
    assert (tracker_df["action_status"] == "Proposed").all()
    blank_cols = [
        "assigned_owner", "approved_fix", "approved_date", "target_date",
        "started_date", "resolved_date", "intervention_effective_date",
        "resolution_notes", "blocked_reason",
        "cancellation_reason", "pre_intervention_start_date", "pre_intervention_end_date",
        "pre_eligible_delivered_items", "pre_returned_items", "pre_return_rate_pct",
        "post_intervention_start_date", "post_intervention_end_date",
        "post_eligible_delivered_items", "post_returned_items", "post_return_rate_pct",
        "absolute_change_pp", "relative_change_pct",
    ]
    for col in blank_cols:
        assert (tracker_df[col].fillna("").astype(str).str.strip() == "").all(), f"{col} should be blank initially"


# 16–20. Approval workflow & invalid transition rejection
def test_status_transitions_and_validations(tmp_path: Path) -> None:
    tmp_xlsx = tmp_path / "tracker.xlsx"
    tmp_hist = tmp_path / "history.csv"
    at.initialise_action_tracker(xlsx_path=tmp_xlsx, history_csv=tmp_hist, preserve_existing=False)

    # Cannot enter Open/In Progress without Approved
    with pytest.raises(ValueError):
        at.update_action("ACT-0001", {"action_status": "Open"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)

    # Valid approval -> Open -> In Progress -> Resolved
    at.update_action("ACT-0001", {"approval_status": "Approved", "approved_fix": "Update size chart", "approved_date": "2026-12-30", "target_date": "2027-01-15", "action_status": "Open"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist, event_date="2026-12-30")
    at.update_action("ACT-0001", {"action_status": "In Progress", "started_date": "2026-12-31"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist, event_date="2026-12-31")

    # Resolved missing date/notes must fail
    with pytest.raises(ValueError):
        at.update_action("ACT-0001", {"action_status": "Resolved"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)
    # Resolved before started_date must fail
    with pytest.raises(ValueError):
        at.update_action("ACT-0001", {"action_status": "Resolved", "resolved_date": "2026-12-20", "resolution_notes": "Done"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)
    # Valid Resolved
    at.update_action("ACT-0001", {"action_status": "Resolved", "resolved_date": "2027-01-10", "resolution_notes": "Size chart updated."}, xlsx_path=tmp_xlsx, history_csv=tmp_hist, event_date="2027-01-10")

    # Blocked requires blocked_reason
    with pytest.raises(ValueError):
        at.update_action("ACT-0002", {"action_status": "Blocked"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)
    # Cancelled requires cancellation_reason
    with pytest.raises(ValueError):
        at.update_action("ACT-0002", {"action_status": "Cancelled"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)
    # Rejected cannot be In Progress
    with pytest.raises(ValueError):
        at.update_action("ACT-0003", {"approval_status": "Rejected", "action_status": "In Progress"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)
    # Deferred cannot be Resolved
    with pytest.raises(ValueError):
        at.update_action("ACT-0004", {"approval_status": "Deferred", "action_status": "Resolved", "resolved_date": "2027-01-10", "resolution_notes": "No"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist)

    # Check implementation rate: 1 approved & resolved / 1 approved = 100.0%
    df_after = at.load_action_tracker(tmp_xlsx)
    assert at.calculate_implementation_rate(df_after) == 100.0

    # Check append-only audit history recorded events
    hist = pd.read_csv(tmp_hist)
    assert len(hist) > 0
    assert "ACT-0001" in set(hist["action_id"])


# 21–25. Implementation rate, zero approved, priority/owner/issue summaries
def test_implementation_rate_and_summaries(tracker_df: pd.DataFrame) -> None:
    # Zero approved initially -> None ("Unavailable")
    assert at.calculate_implementation_rate(tracker_df) is None
    pri = at.calculate_priority_distribution(tracker_df)
    assert int(pri["action_count"].sum()) == 89
    own = at.calculate_owner_workload(tracker_df)
    assert int(own["total_actions"].sum()) == 89
    iss = at.calculate_issue_action_status(tracker_df)
    assert int(iss["total_actions"].sum()) == 89
    assert int(iss["outstanding_actions"].sum()) == 89

    # Toy rate check: 1 approved+resolved, 1 approved+open, 1 pending, 1 rejected -> 50%
    toy = pd.DataFrame([
        {"approval_status": "Approved", "action_status": "Resolved"},
        {"approval_status": "Approved", "action_status": "Open"},
        {"approval_status": "Pending Review", "action_status": "Proposed"},
        {"approval_status": "Rejected", "action_status": "Proposed"},
    ])
    assert at.calculate_implementation_rate(toy) == 50.0


# 26. CSV synchronisation parity
def test_csv_synchronisation_parity(tracker_df: pd.DataFrame) -> None:
    t_csv = pd.read_csv(at.TRACKER_CSV, dtype=str).fillna("")
    f_act = pd.read_csv(at.DASHBOARD_FACT_ACTIONS_CSV, dtype=str).fillna("")
    f_sum = pd.read_csv(at.DASHBOARD_FACT_ACTION_SUMMARY_CSV)
    assert len(t_csv) == len(tracker_df) == len(f_act) == 89
    assert list(t_csv.columns) == at.ACTION_COLUMNS
    assert int(f_sum["total_actions"].sum()) == 89
    assert at.SUMMARY_CSV.exists()


# 27–28. Manual Excel edits preserved across regeneration + history append-only
def test_regeneration_preserves_edits_and_stable_ids(tmp_path: Path) -> None:
    tmp_xlsx = tmp_path / "tracker.xlsx"
    tmp_hist = tmp_path / "history.csv"
    at.initialise_action_tracker(xlsx_path=tmp_xlsx, history_csv=tmp_hist, preserve_existing=False)
    at.update_action("ACT-0005", {"approval_status": "Approved", "approved_date": "2026-12-30", "action_status": "Open", "notes": "Keep this note"}, xlsx_path=tmp_xlsx, history_csv=tmp_hist, event_date="2026-12-30")
    hist_len_1 = len(pd.read_csv(tmp_hist))

    refreshed = at.initialise_action_tracker(xlsx_path=tmp_xlsx, history_csv=tmp_hist, preserve_existing=True)
    r5 = refreshed[refreshed["action_id"] == "ACT-0005"].iloc[0]
    assert r5["approval_status"] == "Approved"
    assert r5["action_status"] == "Open"
    assert r5["notes"] == "Keep this note"
    assert len(pd.read_csv(tmp_hist)) == hist_len_1  # history untouched/append-only


# 29–32. Valid ISO dates, no duplicates, reproducibility, source recommendations unchanged
def test_dates_duplicates_reproducibility_and_immutability(tmp_path: Path, tracker_df: pd.DataFrame) -> None:
    assert tracker_df["action_id"].duplicated().sum() == 0
    assert at.validate_action_records(tracker_df) == []
    # Reproducibility of initialisation
    t1 = tmp_path / "r1.xlsx"
    h1 = tmp_path / "h1.csv"
    df1 = at.initialise_action_tracker(xlsx_path=t1, history_csv=h1, preserve_existing=False)
    assert df1["action_id"].tolist() == tracker_df["action_id"].tolist()
    assert df1["recommendation_id"].tolist() == tracker_df["recommendation_id"].tolist()
    # Upstream CSVs unchanged
    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv") == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"
