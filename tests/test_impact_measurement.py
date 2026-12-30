"""Automated pytest suite for Phase 12 Intervention Impact Measurement."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import action_tracker as at  # noqa: E402
import impact_measurement as im  # noqa: E402

ORDER_COLS = [
    "order_id", "order_item_id", "order_date", "shipped_date", "delivered_date",
    "return_initiated_date", "return_completed_date", "brand", "business_type",
    "category", "subcategory", "style_id", "sku", "size", "customer_id",
    "customer_cohort", "customer_return_band", "city", "pincode", "payment_mode",
    "warehouse_id", "item_value", "discount", "delivery_status", "return_status",
    "return_reason", "return_reason_original", "return_subreason", "quantity",
    "is_eligible_delivered", "cohort_maturity_status",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _make_orders(
    prefix: str,
    delivered_date: str,
    n_total: int,
    n_returned: int,
    brand: str = "BrandX",
    sku: str = "SKU-X1",
    wh: str = "WH-1",
    city: str = "City1",
    ret_lag_days: int = 5,
    deliv_status: str = "Delivered",
    maturity: str = "Mature",
    elig: bool = True,
) -> list[tuple]:
    d_ts = pd.Timestamp(delivered_date)
    rows = []
    for i in range(n_total):
        is_ret = i < n_returned and deliv_status == "Delivered"
        ri = (d_ts + pd.Timedelta(days=ret_lag_days)).strftime("%Y-%m-%d") if is_ret else pd.NA
        rc = (d_ts + pd.Timedelta(days=ret_lag_days + 3)).strftime("%Y-%m-%d") if is_ret else pd.NA
        rows.append((
            f"O-{prefix}-{i}", f"I-{prefix}-{i}", "2026-09-01",
            "2026-09-02" if deliv_status != "Cancelled" else pd.NA,
            delivered_date if deliv_status == "Delivered" else pd.NA,
            ri, rc, brand, "Private Label", "Apparel", "Shirts", "ST1", sku, "M",
            "CUST-00001", "New", "Low", city, "400001", "Prepaid", wh,
            1000.0, 0.0, deliv_status,
            "Returned" if is_ret else ("Not Returned" if deliv_status == "Delivered" else "Not Applicable"),
            "Size/Fit" if is_ret else pd.NA, "Size / Fit Issue" if is_ret else pd.NA,
            "Too Small" if is_ret else pd.NA, 1, elig, maturity,
        ))
    return rows


def _base_cfg() -> dict:
    return im.load_impact_config()


def _base_findings() -> pd.DataFrame:
    return pd.DataFrame([
        {"issue_id": "ISSUE-1", "canonical_dimension": "sku_canonical", "brand": "BrandX", "sku": "SKU-X1",
         "warehouse_id": "", "city": "", "pincode": "", "category": "Apparel", "business_type": "Private Label"},
        {"issue_id": "ISSUE-2", "canonical_dimension": "brand", "brand": "BrandY", "sku": "",
         "warehouse_id": "", "city": "", "pincode": "", "category": "", "business_type": "Marketplace"},
        {"issue_id": "ISSUE-BAD", "canonical_dimension": "unknown_dim", "brand": "", "sku": "",
         "warehouse_id": "", "city": "", "pincode": "", "category": "", "business_type": ""},
    ])


def _make_action(aid: str, iid: str, app: str = "Approved", act: str = "Resolved", eff: str = "2026-10-15") -> dict:
    return {
        "action_id": aid, "issue_id": iid, "brand": "BrandX", "affected_segment": "BrandX | SKU-X1",
        "approval_status": app, "action_status": act, "intervention_effective_date": eff,
    }


# 1–3. Config, tracker & metadata loading
def test_config_tracker_and_metadata_load() -> None:
    cfg = _base_cfg()
    assert cfg["measurement_window_days"] == 30
    assert cfg["wash_in_days"] == 0
    meta = im.load_dataset_metadata()
    assert meta["data_as_of_date"] == "2026-12-30"
    assert int(meta["observation_window_days"]) == 30
    acts = im.load_action_records()
    assert len(acts) == 89
    assert "intervention_effective_date" in acts.columns
    assert "impact_measurement_status" in acts.columns
    assert "impact_last_calculated_date" in acts.columns


# 4–6. Eligibility checks
def test_eligibility_rules() -> None:
    cfg = _base_cfg()
    assert im.validate_intervention_eligibility(_make_action("A1", "I1", app="Pending Review"), cfg) == (False, "Awaiting Approval", None)
    assert im.validate_intervention_eligibility(_make_action("A2", "I1", app="Approved", act="In Progress"), cfg) == (False, "Awaiting Intervention", None)
    assert im.validate_intervention_eligibility(_make_action("A3", "I1", app="Approved", act="Resolved", eff=""), cfg) == (False, "Awaiting Intervention", None)
    assert im.validate_intervention_eligibility(_make_action("A4", "I1", app="Approved", act="Resolved", eff="bad-date"), cfg) == (False, "Invalid Measurement Window", None)
    ok, reason, ts = im.validate_intervention_eligibility(_make_action("A5", "I1"), cfg)
    assert ok is True and reason is None and ts == pd.Timestamp("2026-10-15")


# 7–9. Non-overlapping pre/post windows
def test_pre_post_windows() -> None:
    eff = pd.Timestamp("2026-11-15")
    pre_s, pre_e = im.calculate_pre_intervention_window(eff, 30)
    post_s, post_e = im.calculate_post_intervention_window(eff, 30, 0)
    assert (pre_s.strftime("%Y-%m-%d"), pre_e.strftime("%Y-%m-%d")) == ("2026-10-16", "2026-11-14")
    assert (post_s.strftime("%Y-%m-%d"), post_e.strftime("%Y-%m-%d")) == ("2026-11-15", "2026-12-14")
    assert pre_e < post_s


# 10–21. Synthetic successful improved measurement incl. day-30/31, Cancelled/RTO, immature
def test_synthetic_improved_measurement_with_boundaries() -> None:
    rows = (
        _make_orders("PRE-RET", "2026-09-15", 10, 10, ret_lag_days=30)   # day-30 INCLUDED (10 returned; covers pre_start)
        + _make_orders("PRE-LATE", "2026-10-01", 5, 5, ret_lag_days=31)  # day-31 EXCLUDED from numerator (5 delivered)
        + _make_orders("PRE-OK", "2026-10-02", 25, 0)                    # total pre = 40 mature, 10 ret = 25.0%
        + _make_orders("PRE-CAN", "2026-10-02", 5, 0, deliv_status="Cancelled", elig=False, maturity="Not Applicable")
        + _make_orders("PRE-RTO", "2026-10-02", 5, 0, deliv_status="RTO", elig=False, maturity="Not Applicable")
        + _make_orders("POST-RET", "2026-10-20", 4, 4, ret_lag_days=4)   # 4 returned
        + _make_orders("POST-OK", "2026-10-21", 36, 0)                   # total post = 40 mature, 4 ret = 10.0%
        + _make_orders("IMM", "2026-12-05", 10, 5, maturity="Immature")  # immature excluded
    )
    cohort = pd.DataFrame(rows, columns=ORDER_COLS)
    acts = pd.DataFrame([_make_action("ACT-1", "ISSUE-1", eff="2026-10-15")])
    imp, det = im.evaluate_all_interventions(acts, _base_findings(), cohort, _base_cfg(), "2026-12-30", 30)
    r = imp.iloc[0]
    assert r["measurement_status"] == "Measured"
    assert r["pre_delivered_items"] == 40
    assert r["pre_returned_items"] == 10
    assert r["pre_return_rate_pct"] == 25.0
    assert r["post_delivered_items"] == 40
    assert r["post_returned_items"] == 4
    assert r["post_return_rate_pct"] == 10.0
    assert r["absolute_change_pp"] == -15.0
    assert r["relative_change_pct"] == -60.0
    assert r["relative_reduction_pct"] == 60.0
    assert len(det) == 2


# Deteriorated, no-change, zero pre-rate
def test_deteriorated_no_change_and_zero_pre_rate() -> None:
    cfg = _base_cfg()
    # Deteriorated: 10% -> 20%
    c_det = pd.DataFrame(_make_orders("P", "2026-09-15", 40, 4) + _make_orders("Q", "2026-10-20", 40, 8), columns=ORDER_COLS)
    r_det = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1")]), _base_findings(), c_det, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_det["absolute_change_pp"] == 10.0 and r_det["relative_reduction_pct"] == -100.0

    # No change: 10% -> 10%
    c_nc = pd.DataFrame(_make_orders("P", "2026-09-15", 40, 4) + _make_orders("Q", "2026-10-20", 40, 4), columns=ORDER_COLS)
    r_nc = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1")]), _base_findings(), c_nc, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_nc["absolute_change_pp"] == 0.0 and r_nc["relative_change_pct"] == 0.0

    # Zero pre-rate: relative % change & reduction must be None (no div-by-zero)
    c_z = pd.DataFrame(_make_orders("P", "2026-09-15", 40, 0) + _make_orders("Q", "2026-10-20", 40, 4), columns=ORDER_COLS)
    r_z = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1")]), _base_findings(), c_z, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_z["pre_return_rate_pct"] == 0.0
    assert r_z["absolute_change_pp"] == 10.0
    assert pd.isna(r_z["relative_change_pct"])
    assert pd.isna(r_z["relative_reduction_pct"])


# Immature post-period, incomplete pre/post data, invalid window, insufficient sample, unsupported segment
def test_immature_insufficient_and_unsupported() -> None:
    cfg = _base_cfg()
    cohort = pd.DataFrame(_make_orders("P", "2026-09-15", 40, 4) + _make_orders("Q", "2026-12-01", 40, 4), columns=ORDER_COLS)
    # Effective 2026-11-25 -> post_end 2026-12-24 -> +30d > 2026-12-30 -> Awaiting Cohort Maturity
    r_imm = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1", eff="2026-11-25")]), _base_findings(), cohort, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_imm["measurement_status"] == "Awaiting Cohort Maturity"

    # Incomplete pre-period (pre_start 2026-09-15 < min_avail 2026-10-01)
    c_late_start = pd.DataFrame(_make_orders("P", "2026-10-01", 40, 4) + _make_orders("Q", "2026-10-20", 40, 4), columns=ORDER_COLS)
    r_pre = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1", eff="2026-10-15")]), _base_findings(), c_late_start, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_pre["measurement_status"] == "Awaiting Pre-Intervention Data"

    # Missing post-period (post_start 2026-11-01 > max_avail 2026-10-15)
    c_early_end = pd.DataFrame(_make_orders("P", "2026-09-15", 40, 4) + _make_orders("Q", "2026-10-15", 40, 4), columns=ORDER_COLS)
    r_post = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1", eff="2026-11-01")]), _base_findings(), c_early_end, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_post["measurement_status"] == "Awaiting Post-Intervention Data"

    # Invalid overlapping window (negative wash-in)
    bad_cfg = {**cfg, "wash_in_days": -5}
    r_badw = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1", eff="2026-10-15")]), _base_findings(), cohort, bad_cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_badw["measurement_status"] == "Invalid Measurement Window"

    # Insufficient sample (20 pre, 40 post)
    c_small = pd.DataFrame(_make_orders("P", "2026-09-15", 20, 2) + _make_orders("Q", "2026-10-20", 40, 4), columns=ORDER_COLS)
    r_sm = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-1")]), _base_findings(), c_small, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_sm["measurement_status"] == "Insufficient Sample"
    assert pd.isna(r_sm["absolute_change_pp"])

    # Unsupported segment (no platform fallback)
    r_uns = im.evaluate_all_interventions(pd.DataFrame([_make_action("A", "ISSUE-BAD")]), _base_findings(), cohort, cfg, "2026-12-30", 30)[0].iloc[0]
    assert r_uns["measurement_status"] == "Unsupported Segment"


# 25–26. Overlapping / confounded interventions + summary aggregation + reproducibility
def test_overlapping_interventions_confounded() -> None:
    cfg = _base_cfg()
    cohort = pd.DataFrame(
        _make_orders("P0", "2026-09-15", 5, 1)
        + _make_orders("P1", "2026-09-25", 35, 7)
        + _make_orders("Q", "2026-10-25", 40, 4),
        columns=ORDER_COLS,
    )
    acts = pd.DataFrame([
        _make_action("ACT-1", "ISSUE-1", eff="2026-10-15"),
        _make_action("ACT-2", "ISSUE-1", eff="2026-10-22"),
    ])
    imp, _ = im.evaluate_all_interventions(acts, _base_findings(), cohort, cfg, "2026-12-30", 30)
    assert (imp["measurement_status"] == "Attribution Confounded").all()
    assert imp["attribution_status"].str.contains("Confounded").all()
    summ = dict(zip(*im.calculate_impact_summary(acts, imp)[["metric", "value"]].values.T))
    assert int(summ["confounded_interventions"]) == 2
    assert int(summ["measured_interventions"]) == 0
    assert summ["weighted_pre_intervention_rate_pct"] == "Unavailable"
    assert summ["implementation_rate_pct"] == "100.00"

    # Reproducibility check on isolated single action
    single = pd.DataFrame([_make_action("ACT-1", "ISSUE-1", eff="2026-10-15")])
    r1, d1 = im.evaluate_all_interventions(single, _base_findings(), cohort, cfg, "2026-12-30", 30)
    r2, d2 = im.evaluate_all_interventions(single, _base_findings(), cohort, cfg, "2026-12-30", 30)
    pd.testing.assert_frame_equal(r1, r2)
    pd.testing.assert_frame_equal(d1, d2)
    s1 = dict(zip(*im.calculate_impact_summary(single, r1)[["metric", "value"]].values.T))
    assert s1["weighted_pre_intervention_rate_pct"] == "20.00"
    assert s1["weighted_post_intervention_rate_pct"] == "10.00"


# 27–35. Production zero-fabrication, Power BI exports, tracker sync, reproducibility & immutability
def test_production_outputs_no_fabrication_and_immutability() -> None:
    imp = pd.read_csv(im.IMPACT_OUTPUT_CSV)
    f_imp = pd.read_csv(im.DASHBOARD_FACT_IMPACT_CSV)
    summ = pd.read_csv(im.IMPACT_SUMMARY_CSV)
    s_map = dict(zip(summ["metric"], summ["value"]))

    assert len(imp) == len(f_imp) == 89
    assert (imp["measurement_status"] == "Awaiting Approval").all()
    assert imp["pre_return_rate_pct"].isna().all()
    assert imp["post_return_rate_pct"].isna().all()
    assert imp["absolute_change_pp"].isna().all()
    assert str(s_map["implementation_rate_pct"]) == "Unavailable"
    assert int(float(s_map["measured_interventions"])) == 0

    # Tracker synced with new impact fields
    tr = pd.read_csv(at.TRACKER_CSV, dtype=str).fillna("")
    assert "intervention_effective_date" in tr.columns
    assert (tr["impact_measurement_status"] == "Awaiting Approval").all()
    assert (tr["intervention_effective_date"] == "").all()

    # Upstream immutability
    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv") == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"
