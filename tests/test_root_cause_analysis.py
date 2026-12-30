"""Automated pytest suite for Phase 09 Root Cause Analysis & Recommendations."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import root_cause_analysis as rca  # noqa: E402

COLS = [
    "order_id", "order_item_id", "order_date", "shipped_date", "delivered_date",
    "return_initiated_date", "return_completed_date", "brand", "business_type",
    "category", "subcategory", "style_id", "sku", "size", "customer_id",
    "customer_cohort", "customer_return_band", "city", "pincode", "payment_mode",
    "warehouse_id", "item_value", "discount", "delivery_status", "return_status",
    "return_reason", "return_reason_original", "return_subreason", "quantity",
    "is_eligible_delivered", "cohort_maturity_status",
]


@pytest.fixture(scope="module")
def rca_result() -> dict:
    return rca.run_rca_pipeline(save_outputs=False)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _item(
    idx: int,
    deliv: str,
    sku: str = "SK1",
    style: str = "ST1",
    size: str = "M",
    city: str = "C1",
    wh: str = "W1",
    ret_init: str | None = None,
    ret_status: str = "Not Returned",
    reason: str | None = None,
    orig: str | None = None,
    sub: str | None = None,
    elig: bool = True,
    deliv_status: str = "Delivered",
    maturity: str = "Mature",
) -> tuple:
    return (
        f"O{idx}", f"I{idx}", "2026-09-01", "2026-09-02" if deliv_status != "Cancelled" else pd.NA,
        deliv if deliv_status == "Delivered" else pd.NA,
        ret_init if ret_init else pd.NA,
        "2026-11-20" if (ret_init and ret_status == "Returned") else pd.NA,
        "ToyBrand", "Private Label", "Apparel", "Shirts", style, sku, size,
        "CUST-00001", "New", "Low", city, "900001", "Prepaid", wh,
        1000.0, 0.0, deliv_status, ret_status,
        reason if reason else pd.NA, orig if orig else pd.NA, sub if sub else pd.NA,
        1, elig, maturity,
    )


# 1–5. Loading, signal-only inclusion, consolidation, dedup SKU, preserving IDs
def test_consolidation_merges_sku_and_preserves_ids(rca_result: dict) -> None:
    f = rca_result["findings"]
    det = rca_result["inputs"]["detections_df"]
    assert (f["issue_type"] == "priority_flagged").sum() == 27
    assert (f["issue_type"] == "signal_only").sum() == 97
    sku_rows = f[f["canonical_dimension"] == "sku_canonical"]
    assert sku_rows["sku"].duplicated().sum() == 0
    # Every flagged original anomaly_id must be preserved
    exp_ids = set(det.loc[det["is_anomaly_flagged"], "anomaly_id"])
    got_ids = {t.strip() for val in f["original_anomaly_ids"] for t in str(val).split(",") if t.strip()}
    assert exp_ids == got_ids
    # Every merged SKU row records both sku and brand_sku dimensions
    assert (sku_rows["duplicate_count_merged"] == 2).all()


# 6–10. Historical/current split, mature, 30d window, Cancelled/RTO exclusion
def test_cohort_preparation_and_exclusions() -> None:
    rows = [
        _item(1, "2026-09-10", ret_init="2026-10-10", ret_status="Returned", reason="Size/Fit", orig="Size / Fit Issue", sub="Too Small"),
        _item(2, "2026-09-10", ret_init="2026-10-11", ret_status="Return Initiated", reason="Other", orig="Changed Mind", sub="No Longer Needed"),
        _item(3, "2026-10-20", ret_init="2026-11-19", ret_status="Returned", reason="Other", orig="Late Delivery / Logistics", sub="Delayed Delivery"),
        _item(4, "2026-12-03", maturity="Immature"),
        _item(5, "2026-10-20", deliv_status="Cancelled", ret_status="Not Applicable", maturity="Not Applicable", elig=False),
        _item(6, "2026-10-20", deliv_status="RTO", ret_status="Not Applicable", maturity="Not Applicable", elig=False),
    ]
    df = pd.DataFrame(rows, columns=COLS)
    h, c = rca.prepare_investigation_dataset(df, "2026-10-09", 30)
    assert set(h["order_item_id"]) == {"I1", "I2"}
    assert set(c["order_item_id"]) == {"I3"}
    assert int(h["_is_ret_in_window"].sum()) == 1  # I1 included, I2 day-31 excluded
    assert int(c["_is_ret_in_window"].sum()) == 1  # I3 day-30 included


# 11–13. Excess returns (positive, negative, zero benchmark / None)
def test_excess_return_calculations() -> None:
    pos = rca.calculate_excess_returns(actual_returns=30, current_delivered=100, benchmark_rate_pct=15.0)
    assert pos["expected_returns"] == 15.0
    assert pos["excess_returns"] == 15.0
    assert pos["positive_excess_returns"] == 15.0
    assert pos["diff_pp"] == 15.0
    assert pos["relative_increase_pct"] == 100.0

    neg = rca.calculate_excess_returns(actual_returns=5, current_delivered=100, benchmark_rate_pct=15.0)
    assert neg["excess_returns"] == -10.0
    assert neg["positive_excess_returns"] == 0.0

    zero_bench = rca.calculate_excess_returns(actual_returns=5, current_delivered=100, benchmark_rate_pct=0.0)
    assert zero_bench["expected_returns"] == 0.0
    assert zero_bench["relative_increase_pct"] is None

    no_bench = rca.calculate_excess_returns(actual_returns=5, current_delivered=100, benchmark_rate_pct=None)
    assert no_bench["excess_returns"] is None


# 14–23. SKU/Style/Size/Reason/Original/Subreason/Geo/Warehouse/Customer/Payment
def test_dimensional_analyses_and_original_reason_preservation() -> None:
    hist_rows = [_item(i, "2026-09-10", sku="SK1" if i < 35 else "SK2", style="ST1" if i < 35 else "ST2",
                       ret_init="2026-09-12" if i % 10 == 0 else None,
                       ret_status="Returned" if i % 10 == 0 else "Not Returned",
                       reason="Size/Fit" if i % 10 == 0 else None,
                       orig="Size / Fit Issue" if i % 10 == 0 else None,
                       sub="Too Small" if i % 10 == 0 else None) for i in range(70)]
    curr_rows = [
        _item(200 + i, "2026-10-20", sku="SK1", style="ST1", size="L",
              ret_init="2026-10-22" if i < 15 else None,
              ret_status="Returned" if i < 15 else "Not Returned",
              reason="Other" if i < 15 else None,
              orig="Late Delivery / Logistics" if i < 15 else None,
              sub="Delayed Delivery" if i < 15 else None)
        for i in range(40)
    ] + [
        _item(300 + i, "2026-10-20", sku="SK2", style="ST2", size="M") for i in range(35)
    ]
    df = pd.DataFrame(hist_rows + curr_rows, columns=COLS)
    h, c = rca.prepare_investigation_dataset(df, "2026-10-09", 30)

    sku_t = rca.analyse_sku_contributors(h, c)
    assert sku_t.iloc[0]["contributor_key"] == "SK1"  # ranked by positive excess
    assert sku_t.iloc[0]["positive_excess_returns"] > 0

    style_t = rca.analyse_style_contributors(h, c)
    assert style_t.iloc[0]["contributor_key"] == "ST1"

    size_t = rca.analyse_size_patterns(h, c)
    assert "size_fit_reason_share_pct" in size_t.columns

    reasons = rca.analyse_return_reasons(c)
    assert reasons["original"].iloc[0]["return_reason_original"] == "Late Delivery / Logistics"
    assert reasons["subreason"].iloc[0]["return_subreason"] == "Delayed Delivery"

    geo = rca.analyse_geographic_patterns(h, c)
    assert not geo["city"].empty and not geo["pincode"].empty
    assert not rca.analyse_warehouse_patterns(h, c).empty
    assert not rca.analyse_customer_patterns(h, c).empty
    assert not rca.analyse_payment_patterns(h, c).empty


# 24–29. Partition non-overlap, evidence strength, recommendations, linkage, unverified cause
def test_partitions_evidence_and_recommendations(rca_result: dict) -> None:
    f = rca_result["findings"]
    c = rca_result["contributors"]
    recs = rca_result["recommendations"]
    valid_strengths = {
        "Strong Supporting Evidence", "Moderate Supporting Evidence",
        "Limited Supporting Evidence", "Insufficient Evidence",
    }
    assert set(f["evidence_strength"]).issubset(valid_strengths)
    assert f["confirmed_root_cause"].str.contains("Unverified").all()
    assert not recs.empty
    assert recs["issue_id"].isin(set(f["issue_id"])).all()
    assert recs["functional_owner"].notna().all()

    # Non-overlapping contributor partition sums <= 100.1%
    part_sums = c.groupby(["issue_id", "dimension"])["share_of_positive_excess_pct"].sum()
    assert (part_sums <= 100.1).all()

    # Check logistics and damaged original reasons are surfaced instead of falling through to Mixed/Other
    log_issues = f[f["top_original_reason"] == "Late Delivery / Logistics"]
    assert not log_issues.empty
    assert log_issues["probable_driver"].str.contains("Logistics").all()

    dmg_issues = f[f["top_original_reason"] == "Damaged Product"]
    assert not dmg_issues.empty
    assert dmg_issues["probable_driver"].str.contains("Damage").all()

    # Check sparse canonical SKUs carry supplemental parent-category baseline notes
    sparse_skus = f[(f["canonical_dimension"] == "sku_canonical") & (f["hist_delivered_n0"] < 100)]
    assert not sparse_skus.empty
    assert sparse_skus["supplemental_note"].str.contains("category baseline").all()

    # Ensure no punitive customer / COD ban recommendations
    txt = " ".join(recs["recommended_action"].astype(str)).lower()
    assert "ban cod" not in txt and "fraud" not in txt


# 30. Reproducibility
def test_reproducibility(rca_result: dict) -> None:
    r2 = rca.run_rca_pipeline(save_outputs=False)
    assert rca_result["findings"].equals(r2["findings"])
    assert rca_result["recommendations"].equals(r2["recommendations"])


# 31. Immutability of upstream datasets & Phase 08 files
def test_upstream_files_unchanged() -> None:
    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv") == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"


# 32. No hardcoded scenario identities
def test_no_hardcoded_anomaly_identities() -> None:
    forbidden = [
        "aarambh", "vervethread", "kalaweave", "solstride",
        "wh-blr-02", "jaipur", "lucknow",
        "sku-aar-001", "sku-aar-002", "sku-aar-003", "sku-klw-001", "sku-klw-002",
        "scenario a", "scenario b", "scenario c", "scenario d",
    ]
    engine_text = (PROJECT_ROOT / "src" / "root_cause_analysis.py").read_text(encoding="utf-8").lower()
    cfg_text = json.dumps(rca.load_root_cause_config()).lower()
    for tok in forbidden:
        assert tok not in engine_text, f"Hardcoded {tok!r} in root_cause_analysis.py"
        assert tok not in cfg_text, f"Hardcoded {tok!r} in root_cause_config.json"
