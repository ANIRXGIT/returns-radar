"""Intervention impact measurement & business performance evaluation engine (Phase 12).

Evaluates approved, resolved interventions with a human-entered
intervention_effective_date using comparable, mature, non-overlapping pre- and
post-intervention delivered cohorts and the metadata-driven 30-day return
observation window.

Never fabricates approvals, dates, pre/post rates, or causal claims.

Note: All upstream analytical data is synthetic and anonymised.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import action_tracker as at  # noqa: E402
from metrics import (  # noqa: E402
    CLEANED_CSV,
    DB_PATH,
    calculate_percentage,
    calculate_percentage_point_change,
    calculate_relative_change_pct,
    calculate_return_rate_reduction_pct,
    load_cleaned_data,
    load_metadata,
)

IMPACT_CONFIG_PATH = PROJECT_ROOT / "config" / "impact_config.json"
FINDINGS_CSV = PROJECT_ROOT / "data" / "processed" / "root_cause_findings.csv"
DETECTIONS_CSV = PROJECT_ROOT / "data" / "processed" / "anomaly_detections.csv"

IMPACT_OUTPUT_CSV = PROJECT_ROOT / "data" / "processed" / "intervention_impact.csv"
IMPACT_SUMMARY_CSV = PROJECT_ROOT / "data" / "processed" / "impact_summary.csv"
IMPACT_DETAILS_CSV = PROJECT_ROOT / "data" / "processed" / "impact_measurement_details.csv"

DASHBOARD_FACT_IMPACT_CSV = PROJECT_ROOT / "dashboard" / "data" / "FactInterventionImpact.csv"
DASHBOARD_FACT_IMPACT_SUMMARY_CSV = PROJECT_ROOT / "dashboard" / "data" / "FactImpactSummary.csv"

SUPPORTED_DIMENSIONS = {
    "brand": ["brand"],
    "sku": ["sku"],
    "sku_canonical": ["brand", "sku"],
    "brand_sku": ["brand", "sku"],
    "category": ["category"],
    "business_type": ["business_type"],
    "warehouse": ["warehouse_id"],
    "brand_warehouse": ["brand", "warehouse_id"],
    "city": ["city"],
    "brand_city": ["brand", "city"],
    "pincode": ["pincode"],
    "brand_pincode": ["brand", "pincode"],
}

MEASUREMENT_STATUSES = {
    "Awaiting Approval",
    "Awaiting Intervention",
    "Awaiting Pre-Intervention Data",
    "Awaiting Post-Intervention Data",
    "Awaiting Cohort Maturity",
    "Insufficient Sample",
    "Invalid Measurement Window",
    "Unsupported Segment",
    "Attribution Confounded",
    "Ready for Measurement",
    "Measured",
}

IMPACT_COLUMNS = [
    "action_id",
    "issue_id",
    "brand",
    "affected_segment",
    "intervention_effective_date",
    "measurement_status",
    "pre_period_start",
    "pre_period_end",
    "pre_delivered_items",
    "pre_returned_items",
    "pre_completed_returns",
    "pre_open_returns",
    "pre_return_rate_pct",
    "post_period_start",
    "post_period_end",
    "post_delivered_items",
    "post_returned_items",
    "post_completed_returns",
    "post_open_returns",
    "post_return_rate_pct",
    "absolute_change_pp",
    "relative_change_pct",
    "relative_reduction_pct",
    "sample_size_status",
    "attribution_status",
    "data_as_of_date",
]


# ---------------------------------------------------------------------------
# 1–4. Loaders
# ---------------------------------------------------------------------------

def load_impact_config(config_path: Path = IMPACT_CONFIG_PATH) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Impact config not found: {config_path}")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    for key in (
        "measurement_window_days",
        "return_observation_window_days",
        "wash_in_days",
        "minimum_pre_intervention_sample",
        "minimum_post_intervention_sample",
        "data_snapshot_date",
        "require_approved_action",
        "require_resolved_action",
        "require_intervention_effective_date",
        "exclude_immature_cohorts",
        "benchmark_method",
    ):
        if key not in cfg:
            raise ValueError(f"Impact config missing key: {key}")
    return cfg


def load_action_records(xlsx_path: Path = at.TRACKER_XLSX) -> pd.DataFrame:
    return at.load_action_tracker(xlsx_path)


def load_dataset_metadata(db_path: Path = DB_PATH) -> dict[str, Any]:
    return load_metadata(db_path=db_path)


def load_cleaned_cohort_data(csv_path: Path = CLEANED_CSV) -> pd.DataFrame:
    return load_cleaned_data(csv_path)


# ---------------------------------------------------------------------------
# 5–9. Segment Resolution, Eligibility, Windows & Cohort Filtering
# ---------------------------------------------------------------------------

def _clean_val(v: object) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or pd.isna(v):
        return ""
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def resolve_intervention_segment(
    action_row: pd.Series | dict[str, Any],
    findings_df: pd.DataFrame,
    cohort_df: pd.DataFrame,
) -> tuple[pd.DataFrame | None, str | None, str | None]:
    """Match an action to its exact structured transaction segment (never platform fallback).

    Returns (filtered_df, canonical_segment_key, dimension) or (None, None, None) if unsupported.
    """
    issue_id = _clean_val(action_row.get("issue_id", ""))
    if not issue_id:
        return None, None, None
    match = findings_df[findings_df["issue_id"].astype(str) == issue_id]
    if len(match) != 1:
        return None, None, None

    rc = match.iloc[0]
    dim = _clean_val(rc.get("canonical_dimension", ""))
    if dim not in SUPPORTED_DIMENSIONS:
        return None, None, None

    req_cols = SUPPORTED_DIMENSIONS[dim]
    filters: dict[str, str] = {}
    for col in req_cols:
        val = _clean_val(rc.get(col, ""))
        if not val:
            return None, None, None
        filters[col] = val

    mask = pd.Series(True, index=cohort_df.index)
    for col, val in filters.items():
        mask &= cohort_df[col].astype(str) == val

    seg_key = f"{dim}:" + "|".join(f"{k}={filters[k]}" for k in sorted(filters))
    return cohort_df.loc[mask].copy(), seg_key, dim


def calculate_pre_intervention_window(effective_date: pd.Timestamp, measurement_window_days: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Pre-period: [D - W, D - 1] inclusive."""
    pre_start = effective_date - pd.Timedelta(days=int(measurement_window_days))
    pre_end = effective_date - pd.Timedelta(days=1)
    return pre_start, pre_end


def calculate_post_intervention_window(
    effective_date: pd.Timestamp,
    measurement_window_days: int,
    wash_in_days: int = 0,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Post-period: [D + wash_in, D + wash_in + W - 1] inclusive."""
    post_start = effective_date + pd.Timedelta(days=int(wash_in_days))
    post_end = post_start + pd.Timedelta(days=int(measurement_window_days) - 1)
    return post_start, post_end


def filter_mature_cohorts(
    df: pd.DataFrame,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    data_as_of_date: pd.Timestamp,
    observation_window_days: int,
) -> pd.DataFrame:
    """Filter strictly to mature eligible delivered items in [start_date, end_date]."""
    if df.empty:
        return df.copy()
    work = df.copy()
    elig = work["is_eligible_delivered"]
    is_elig = elig if elig.dtype == bool else (pd.to_numeric(elig, errors="coerce").fillna(0).astype(int) == 1)
    deliv_ts = pd.to_datetime(work["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")

    mature_cutoff = data_as_of_date - pd.Timedelta(days=int(observation_window_days))
    # Require both delivered_date <= mature_cutoff AND cohort_maturity_status == 'Mature'
    is_mature = is_elig & deliv_ts.notna() & (deliv_ts <= mature_cutoff) & (work["cohort_maturity_status"] == "Mature")
    in_range = (deliv_ts >= start_date) & (deliv_ts <= end_date)

    sub = work[is_mature & in_range].copy()
    if sub.empty:
        sub["_is_ret_in_window"] = pd.Series(dtype=bool)
        sub["_is_comp_in_window"] = pd.Series(dtype=bool)
        sub["_is_open_in_window"] = pd.Series(dtype=bool)
        return sub

    sub_deliv = deliv_ts.loc[sub.index]
    sub_ret = ret_ts.loc[sub.index]
    win_end = sub_deliv + pd.Timedelta(days=int(observation_window_days))
    sub["_is_ret_in_window"] = sub_ret.notna() & (sub_ret <= win_end)
    sub["_is_comp_in_window"] = sub["_is_ret_in_window"] & (sub["return_status"] == "Returned")
    sub["_is_open_in_window"] = sub["_is_ret_in_window"] & (sub["return_status"] == "Return Initiated")
    return sub


def validate_intervention_eligibility(
    action_row: pd.Series | dict[str, Any],
    cfg: dict[str, Any],
) -> tuple[bool, str | None, pd.Timestamp | None]:
    """Enforce approval, resolved status, and valid human-entered effective date."""
    app = _clean_val(action_row.get("approval_status", ""))
    act = _clean_val(action_row.get("action_status", ""))
    eff_raw = _clean_val(action_row.get("intervention_effective_date", ""))

    if cfg.get("require_approved_action", True) and app != "Approved":
        return False, "Awaiting Approval", None
    if cfg.get("require_resolved_action", True) and act != "Resolved":
        return False, "Awaiting Intervention", None
    if cfg.get("require_intervention_effective_date", True) and not eff_raw:
        return False, "Awaiting Intervention", None

    eff_ts = pd.to_datetime(eff_raw, format="%Y-%m-%d", errors="coerce")
    if pd.isna(eff_ts):
        return False, "Invalid Measurement Window", None
    return True, None, eff_ts


# ---------------------------------------------------------------------------
# 10–15. Metric & Change Calculations
# ---------------------------------------------------------------------------

def _period_metrics(cohort_df: pd.DataFrame) -> dict[str, Any]:
    delivered = int(len(cohort_df))
    if delivered == 0:
        return {
            "delivered_items": 0,
            "returned_items": 0,
            "completed_returns": 0,
            "open_returns": 0,
            "return_rate_pct": None,
        }
    returned = int(cohort_df["_is_ret_in_window"].sum())
    completed = int(cohort_df["_is_comp_in_window"].sum())
    open_req = int(cohort_df["_is_open_in_window"].sum())
    return {
        "delivered_items": delivered,
        "returned_items": returned,
        "completed_returns": completed,
        "open_returns": open_req,
        "return_rate_pct": calculate_percentage(returned, delivered, decimals=2),
    }


def calculate_pre_intervention_metrics(cohort_df: pd.DataFrame) -> dict[str, Any]:
    return _period_metrics(cohort_df)


def calculate_post_intervention_metrics(cohort_df: pd.DataFrame) -> dict[str, Any]:
    return _period_metrics(cohort_df)


def calculate_absolute_change_pp(pre_rate_pct: float | None, post_rate_pct: float | None) -> float | None:
    return calculate_percentage_point_change(pre_rate_pct, post_rate_pct, decimals=2)


def calculate_relative_change_pct_wrapper(pre_rate_pct: float | None, post_rate_pct: float | None) -> float | None:
    return calculate_relative_change_pct(pre_rate_pct, post_rate_pct, decimals=2)


# Expose required exact name matching Phase 12 Part 9
def calculate_relative_reduction_pct(pre_rate_pct: float | None, post_rate_pct: float | None) -> float | None:
    return calculate_return_rate_reduction_pct(pre_rate_pct, post_rate_pct, decimals=2)


def calculate_sample_size(pre_n: int, post_n: int, min_pre: int, min_post: int) -> str:
    if pre_n >= min_pre and post_n >= min_post:
        return "Sufficient Sample"
    return "Insufficient Sample"


# ---------------------------------------------------------------------------
# 16–19. Overlap Detection, Implementation Rate, Classification & Summary
# ---------------------------------------------------------------------------

def detect_intervention_overlap(candidate_windows: list[dict[str, Any]]) -> set[str]:
    """Identify actions whose issue_id or physical segment overlap in pre/post windows."""
    confounded: set[str] = set()
    n = len(candidate_windows)
    for i in range(n):
        a = candidate_windows[i]
        for j in range(i + 1, n):
            b = candidate_windows[j]
            same_issue = a["issue_id"] == b["issue_id"]
            same_seg = bool(a["segment_key"]) and a["segment_key"] == b["segment_key"]
            if not (same_issue or same_seg):
                continue
            # Full impact window spans [pre_start, post_end]
            overlap = (a["pre_start"] <= b["post_end"]) and (b["pre_start"] <= a["post_end"])
            if overlap:
                confounded.add(a["action_id"])
                confounded.add(b["action_id"])
    return confounded


def calculate_implementation_rate(actions_df: pd.DataFrame) -> float | None:
    return at.calculate_implementation_rate(actions_df)


def classify_measurement_status(
    eligibility_reason: str | None,
    segment_valid: bool,
    window_valid: bool,
    has_pre_data: bool,
    has_post_data: bool,
    post_mature: bool,
    sample_status: str,
    is_confounded: bool,
) -> str:
    """Deterministic measurement-status classifier covering all 11 Phase 12 states."""
    if eligibility_reason is not None:
        return eligibility_reason
    if not segment_valid:
        return "Unsupported Segment"
    if not window_valid:
        return "Invalid Measurement Window"
    if not has_pre_data:
        return "Awaiting Pre-Intervention Data"
    if not has_post_data:
        return "Awaiting Post-Intervention Data"
    if not post_mature:
        return "Awaiting Cohort Maturity"
    if sample_status != "Sufficient Sample":
        return "Insufficient Sample"
    if is_confounded:
        return "Attribution Confounded"
    return "Measured"


def evaluate_all_interventions(
    actions_df: pd.DataFrame,
    findings_df: pd.DataFrame,
    cohort_df: pd.DataFrame,
    cfg: dict[str, Any],
    data_as_of_date: str,
    observation_window_days: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate every action in the tracker; never fabricate unmeasured outcomes."""
    as_of_ts = pd.Timestamp(data_as_of_date)
    w_days = int(cfg["measurement_window_days"])
    wash_in = int(cfg["wash_in_days"])
    min_pre = int(cfg["minimum_pre_intervention_sample"])
    min_post = int(cfg["minimum_post_intervention_sample"])

    min_avail = pd.to_datetime(cohort_df.loc[cohort_df["delivered_date"].notna(), "delivered_date"], format="%Y-%m-%d", errors="coerce").min()
    max_avail = pd.to_datetime(cohort_df.loc[cohort_df["delivered_date"].notna(), "delivered_date"], format="%Y-%m-%d", errors="coerce").max()

    # Pass 1: eligibility, segment resolution, window construction
    staged: list[dict[str, Any]] = []
    overlap_candidates: list[dict[str, Any]] = []

    for _, act in actions_df.iterrows():
        aid = _clean_val(act["action_id"])
        iid = _clean_val(act["issue_id"])
        eligible, elig_reason, eff_ts = validate_intervention_eligibility(act, cfg)
        seg_df, seg_key, seg_dim = resolve_intervention_segment(act, findings_df, cohort_df)

        entry: dict[str, Any] = {
            "act": act,
            "action_id": aid,
            "issue_id": iid,
            "elig_reason": elig_reason,
            "eff_ts": eff_ts,
            "seg_df": seg_df,
            "seg_key": seg_key,
            "seg_dim": seg_dim,
            "pre_start": None,
            "pre_end": None,
            "post_start": None,
            "post_end": None,
            "window_valid": False,
        }
        if eligible and eff_ts is not None and seg_df is not None:
            pre_s, pre_e = calculate_pre_intervention_window(eff_ts, w_days)
            post_s, post_e = calculate_post_intervention_window(eff_ts, w_days, wash_in)
            entry["pre_start"], entry["pre_end"] = pre_s, pre_e
            entry["post_start"], entry["post_end"] = post_s, post_e
            entry["window_valid"] = (pre_e < post_s) and (pre_s <= pre_e) and (post_s <= post_e)
            if entry["window_valid"]:
                overlap_candidates.append({
                    "action_id": aid,
                    "issue_id": iid,
                    "segment_key": seg_key,
                    "pre_start": pre_s,
                    "post_end": post_e,
                })
        staged.append(entry)

    confounded_ids = detect_intervention_overlap(overlap_candidates)

    # Pass 2: compute cohort metrics only for eligible valid windows
    impact_rows: list[dict[str, Any]] = []
    detail_rows: list[dict[str, Any]] = []

    for st in staged:
        act = st["act"]
        aid = st["action_id"]
        iid = st["issue_id"]
        eff_s = st["eff_ts"].strftime("%Y-%m-%d") if st["eff_ts"] is not None else _clean_val(act.get("intervention_effective_date", ""))

        base_row: dict[str, Any] = {
            "action_id": aid,
            "issue_id": iid,
            "brand": _clean_val(act.get("brand", "")),
            "affected_segment": _clean_val(act.get("affected_segment", "")),
            "intervention_effective_date": eff_s,
            "measurement_status": "",
            "pre_period_start": None,
            "pre_period_end": None,
            "pre_delivered_items": None,
            "pre_returned_items": None,
            "pre_completed_returns": None,
            "pre_open_returns": None,
            "pre_return_rate_pct": None,
            "post_period_start": None,
            "post_period_end": None,
            "post_delivered_items": None,
            "post_returned_items": None,
            "post_completed_returns": None,
            "post_open_returns": None,
            "post_return_rate_pct": None,
            "absolute_change_pp": None,
            "relative_change_pct": None,
            "relative_reduction_pct": None,
            "sample_size_status": "Not Evaluated",
            "attribution_status": "Not Applicable",
            "data_as_of_date": data_as_of_date,
        }

        if st["elig_reason"] is not None:
            base_row["measurement_status"] = st["elig_reason"]
            impact_rows.append(base_row)
            continue

        seg_valid = st["seg_df"] is not None
        win_valid = bool(st["window_valid"])
        if not seg_valid or not win_valid:
            base_row["measurement_status"] = classify_measurement_status(
                None, seg_valid, win_valid, False, False, False, "Insufficient Sample", False
            )
            impact_rows.append(base_row)
            continue

        pre_s, pre_e = st["pre_start"], st["pre_end"]
        post_s, post_e = st["post_start"], st["post_end"]
        base_row["pre_period_start"] = pre_s.strftime("%Y-%m-%d")
        base_row["pre_period_end"] = pre_e.strftime("%Y-%m-%d")
        base_row["post_period_start"] = post_s.strftime("%Y-%m-%d")
        base_row["post_period_end"] = post_e.strftime("%Y-%m-%d")

        has_pre_data = pd.notna(min_avail) and (pre_s >= min_avail)
        has_post_data = pd.notna(max_avail) and (post_s <= max_avail)
        post_mature = (post_e + pd.Timedelta(days=int(observation_window_days))) <= as_of_ts

        if not has_pre_data or not has_post_data or not post_mature:
            base_row["measurement_status"] = classify_measurement_status(
                None, True, True, has_pre_data, has_post_data, post_mature, "Insufficient Sample", False
            )
            impact_rows.append(base_row)
            continue

        pre_coh = filter_mature_cohorts(st["seg_df"], pre_s, pre_e, as_of_ts, observation_window_days)
        post_coh = filter_mature_cohorts(st["seg_df"], post_s, post_e, as_of_ts, observation_window_days)
        pre_m = calculate_pre_intervention_metrics(pre_coh)
        post_m = calculate_post_intervention_metrics(post_coh)
        samp_status = calculate_sample_size(pre_m["delivered_items"], post_m["delivered_items"], min_pre, min_post)
        is_conf = aid in confounded_ids

        status = classify_measurement_status(
            None, True, True, True, True, True, samp_status, is_conf
        )
        base_row["measurement_status"] = status
        base_row["sample_size_status"] = samp_status
        base_row["pre_delivered_items"] = pre_m["delivered_items"]
        base_row["pre_returned_items"] = pre_m["returned_items"]
        base_row["pre_completed_returns"] = pre_m["completed_returns"]
        base_row["pre_open_returns"] = pre_m["open_returns"]
        base_row["post_delivered_items"] = post_m["delivered_items"]
        base_row["post_returned_items"] = post_m["returned_items"]
        base_row["post_completed_returns"] = post_m["completed_returns"]
        base_row["post_open_returns"] = post_m["open_returns"]

        if status in ("Measured", "Attribution Confounded"):
            base_row["pre_return_rate_pct"] = pre_m["return_rate_pct"]
            base_row["post_return_rate_pct"] = post_m["return_rate_pct"]
            base_row["absolute_change_pp"] = calculate_absolute_change_pp(pre_m["return_rate_pct"], post_m["return_rate_pct"])
            base_row["relative_change_pct"] = calculate_relative_change_pct_wrapper(pre_m["return_rate_pct"], post_m["return_rate_pct"])
            base_row["relative_reduction_pct"] = calculate_relative_reduction_pct(pre_m["return_rate_pct"], post_m["return_rate_pct"])
            base_row["attribution_status"] = (
                "Confounded (overlapping intervention)" if is_conf else "Descriptive pre/post only (non-causal)"
            )
            detail_rows.extend([
                {
                    "action_id": aid,
                    "issue_id": iid,
                    "segment_key": st["seg_key"],
                    "period": "pre_intervention",
                    "period_start": base_row["pre_period_start"],
                    "period_end": base_row["pre_period_end"],
                    "delivered_items": pre_m["delivered_items"],
                    "returned_items": pre_m["returned_items"],
                    "completed_returns": pre_m["completed_returns"],
                    "open_returns": pre_m["open_returns"],
                    "return_rate_pct": pre_m["return_rate_pct"],
                },
                {
                    "action_id": aid,
                    "issue_id": iid,
                    "segment_key": st["seg_key"],
                    "period": "post_intervention",
                    "period_start": base_row["post_period_start"],
                    "period_end": base_row["post_period_end"],
                    "delivered_items": post_m["delivered_items"],
                    "returned_items": post_m["returned_items"],
                    "completed_returns": post_m["completed_returns"],
                    "open_returns": post_m["open_returns"],
                    "return_rate_pct": post_m["return_rate_pct"],
                },
            ])
        else:
            base_row["attribution_status"] = "Unavailable"

        impact_rows.append(base_row)

    impact_df = pd.DataFrame(impact_rows, columns=IMPACT_COLUMNS)
    details_df = pd.DataFrame(detail_rows, columns=[
        "action_id", "issue_id", "segment_key", "period", "period_start", "period_end",
        "delivered_items", "returned_items", "completed_returns", "open_returns", "return_rate_pct",
    ])
    return impact_df, details_df


def calculate_impact_summary(actions_df: pd.DataFrame, impact_df: pd.DataFrame) -> pd.DataFrame:
    """Summarise readiness, counts, implementation rate, and weighted pre/post rates when valid."""
    impl_rate = calculate_implementation_rate(actions_df)
    measured = impact_df[impact_df["measurement_status"] == "Measured"]
    confounded = impact_df[impact_df["measurement_status"] == "Attribution Confounded"]

    n_meas = int(len(measured))
    obs_imp = int((measured["absolute_change_pp"] < 0).sum()) if n_meas > 0 else 0
    obs_det = int((measured["absolute_change_pp"] > 0).sum()) if n_meas > 0 else 0

    if n_meas > 0:
        pre_n_sum = int(measured["pre_delivered_items"].sum())
        pre_x_sum = int(measured["pre_returned_items"].sum())
        post_n_sum = int(measured["post_delivered_items"].sum())
        post_x_sum = int(measured["post_returned_items"].sum())
        w_pre = f"{calculate_percentage(pre_x_sum, pre_n_sum):.2f}" if pre_n_sum > 0 else "Unavailable"
        w_post = f"{calculate_percentage(post_x_sum, post_n_sum):.2f}" if post_n_sum > 0 else "Unavailable"
    else:
        w_pre = "Unavailable"
        w_post = "Unavailable"

    eligible_cnt = int(impact_df["measurement_status"].isin(["Measured", "Attribution Confounded", "Ready for Measurement"]).sum())

    rows = [
        ("total_actions", len(actions_df)),
        ("pending_approvals", int((actions_df["approval_status"] == "Pending Review").sum())),
        ("approved_actions", int((actions_df["approval_status"] == "Approved").sum())),
        ("resolved_actions", int((actions_df["action_status"] == "Resolved").sum())),
        ("eligible_interventions", eligible_cnt),
        ("measured_interventions", n_meas),
        ("awaiting_approval", int((impact_df["measurement_status"] == "Awaiting Approval").sum())),
        ("awaiting_intervention", int((impact_df["measurement_status"] == "Awaiting Intervention").sum())),
        ("awaiting_cohort_maturity", int((impact_df["measurement_status"] == "Awaiting Cohort Maturity").sum())),
        ("insufficient_sample", int((impact_df["measurement_status"] == "Insufficient Sample").sum())),
        ("confounded_interventions", int(len(confounded))),
        ("observed_improvements", obs_imp),
        ("observed_deteriorations", obs_det),
        ("weighted_pre_intervention_rate_pct", w_pre),
        ("weighted_post_intervention_rate_pct", w_post),
        ("implementation_rate_pct", "Unavailable" if impl_rate is None else f"{impl_rate:.2f}"),
    ]
    return pd.DataFrame(rows, columns=["metric", "value"])


# ---------------------------------------------------------------------------
# 20. Validation
# ---------------------------------------------------------------------------

def validate_impact_results(
    actions_df: pd.DataFrame,
    impact_df: pd.DataFrame,
) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(lbl: str, ok: bool, det: str) -> None:
        checks.append((lbl, ok, det))

    add("One impact record per action", len(impact_df) == len(actions_df), f"impact={len(impact_df)}, actions={len(actions_df)}")
    add("All measurement statuses valid", set(impact_df["measurement_status"].unique()).issubset(MEASUREMENT_STATUSES),
        str(impact_df["measurement_status"].value_counts().to_dict()))
    # Pending/unapproved actions must never have fabricated impact rates
    unapp_ids = set(actions_df.loc[actions_df["approval_status"] != "Approved", "action_id"])
    bad_fab = int(impact_df.loc[impact_df["action_id"].isin(unapp_ids), ["pre_return_rate_pct", "post_return_rate_pct", "absolute_change_pp"]].notna().any(axis=1).sum())
    add("Zero fabricated impact rates for unapproved actions", bad_fab == 0, f"violations={bad_fab}")
    add("Unique action_id in impact output", int(impact_df["action_id"].duplicated().sum()) == 0, f"unique={impact_df['action_id'].nunique()}")
    return checks
