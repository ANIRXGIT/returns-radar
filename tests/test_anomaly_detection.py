"""Automated pytest suite for Phase 08 generic anomaly detection engine."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import anomaly_detection as ad  # noqa: E402
from metrics import CLEANED_CSV, load_cleaned_data  # noqa: E402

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
def cfg() -> dict:
    return ad.load_anomaly_config()


@pytest.fixture(scope="module")
def baselines() -> dict:
    return ad.load_historical_baselines()


@pytest.fixture(scope="module")
def cleaned_df() -> pd.DataFrame:
    return load_cleaned_data(CLEANED_CSV)


@pytest.fixture(scope="module")
def pipeline_result(cleaned_df: pd.DataFrame) -> dict:
    return ad.run_detection_pipeline(df=cleaned_df, save_outputs=False)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _make_item(
    idx: int,
    delivered: str,
    brand: str = "TestBrand",
    sku: str = "SKU-T1",
    wh: str = "WH-T1",
    city: str = "TestCity",
    pincode: str = "999001",
    ret_init: str | None = None,
    ret_comp: str | None = None,
    deliv_status: str = "Delivered",
    ret_status: str = "Not Returned",
    reason: str | None = None,
    maturity: str = "Mature",
    elig: bool = True,
) -> tuple:
    return (
        f"ORD-{idx}", f"OI-{idx}", "2026-09-01", "2026-09-02" if deliv_status != "Cancelled" else pd.NA,
        delivered if deliv_status == "Delivered" else pd.NA,
        ret_init if ret_init else pd.NA,
        ret_comp if ret_comp else pd.NA,
        brand, "Private Label", "Apparel", "Shirts", "STY-T1", sku, "M",
        "CUST-00001", "New", "Low", city, pincode, "Prepaid", wh,
        1000.0, 0.0, deliv_status, ret_status,
        reason if reason else pd.NA, reason if reason else pd.NA, "Detail" if reason else pd.NA,
        1, elig, maturity,
    )


# 1. Configuration loading
def test_configuration_loading(cfg: dict) -> None:
    assert cfg["minimum_current_sample_size"] == 30
    assert cfg["minimum_baseline_sample_size"] == 30
    assert cfg["threshold_method"]["minimum_rate_difference_pp"] == 3.0
    assert cfg["z_score_method"]["watchlist"] == 2.0
    assert cfg["rolling_average"]["window_days"] == 7
    assert cfg["period_comparison"]["comparison_window_days"] == 14


# 2. Baseline loading
def test_baseline_loading(baselines: dict) -> None:
    assert baselines["baseline_end_date"] == "2026-10-09"
    assert baselines["platform_n0"] == 3_438
    assert baselines["platform_rate0_pct"] == 14.81


# 3–8. Cohort selection, exclusions, day-30/31 boundaries
def test_monitoring_period_and_exclusions() -> None:
    rows = [
        _make_item(1, "2026-09-10", ret_init="2026-10-10", ret_comp="2026-10-15", ret_status="Returned", reason="Size/Fit"),  # hist day 30
        _make_item(2, "2026-09-10", ret_init="2026-10-11", ret_status="Return Initiated", reason="Other"),                      # hist day 31
        _make_item(3, "2026-10-15", ret_init="2026-11-14", ret_comp="2026-11-20", ret_status="Returned", reason="Size/Fit"),  # curr day 30
        _make_item(4, "2026-10-15", ret_init="2026-11-15", ret_status="Return Initiated", reason="Other"),                      # curr day 31
        _make_item(5, "2026-12-04", maturity="Immature"),                                                                       # immature
        _make_item(6, "2026-10-15", deliv_status="Cancelled", ret_status="Not Applicable", maturity="Not Applicable", elig=False),
        _make_item(7, "2026-10-15", deliv_status="RTO", ret_status="Not Applicable", maturity="Not Applicable", elig=False),
    ]
    df = pd.DataFrame(rows, columns=COLS)
    hist, curr = ad.prepare_current_monitoring_data(df, "2026-09-04", "2026-10-09", 30)
    assert set(hist["order_item_id"]) == {"OI-1", "OI-2"}
    assert set(curr["order_item_id"]) == {"OI-3", "OI-4"}
    assert bool(hist.set_index("order_item_id").loc["OI-1", "_is_ret_in_window"]) is True   # day 30 included
    assert bool(hist.set_index("order_item_id").loc["OI-2", "_is_ret_in_window"]) is False  # day 31 excluded
    assert bool(curr.set_index("order_item_id").loc["OI-3", "_is_ret_in_window"]) is True   # day 30 included
    assert bool(curr.set_index("order_item_id").loc["OI-4", "_is_ret_in_window"]) is False  # day 31 excluded


# 9–11. Threshold detection, minimum sample, insufficient baseline
def test_threshold_detection_and_sample_enforcement(cfg: dict) -> None:
    seg = pd.DataFrame([
        {"dimension": "brand", "segment_id": "B1", "benchmark_dimension": "brand_historical", "benchmark_key": "B1",
         "hist_delivered_n0": 100, "curr_delivered_n1": 100, "hist_return_rate_pct": 10.0, "curr_return_rate_pct": 14.0,
         "diff_pp": 4.0, "relative_change_pct": 40.0, "z_score": 0.9, "p_value": 0.36, "sample_size_status": "Evaluated"},
        {"dimension": "brand", "segment_id": "B2", "benchmark_dimension": "brand_historical", "benchmark_key": "B2",
         "hist_delivered_n0": 20, "curr_delivered_n1": 100, "hist_return_rate_pct": 10.0, "curr_return_rate_pct": 30.0,
         "diff_pp": 20.0, "relative_change_pct": 200.0, "z_score": None, "p_value": None, "sample_size_status": "Not Evaluated"},
    ])
    out = ad.detect_threshold_anomalies(seg, cfg)
    assert list(out["segment_id"]) == ["B1"]


# 12–14. Two-proportion Z-score, zero SE, p-value
def test_z_score_zero_se_and_p_value() -> None:
    z = ad.calculate_two_proportion_z_score(10, 100, 30, 100)
    # p0=0.1, p1=0.3, p=0.2, SE=sqrt(0.2*0.8*(0.02))=sqrt(0.0032)=0.0565685 -> z=3.5355
    assert z is not None and abs(z - 3.535534) < 1e-4
    p = ad.calculate_p_value(z)
    assert p is not None and 0.0 < p < 0.001
    assert ad.calculate_p_value(0.0) == pytest.approx(1.0)
    assert ad.calculate_two_proportion_z_score(0, 50, 0, 50) is None   # zero SE
    assert ad.calculate_two_proportion_z_score(50, 50, 50, 50) is None # zero SE
    assert ad.calculate_two_proportion_z_score(1, 0, 1, 10) is None    # zero denominator


# 15–16. Weighted 7-day rolling return rate
def test_weighted_rolling_7d_return_rate(cfg: dict) -> None:
    rows = []
    # Day 1: 10 delivered, 5 returned (50%); Day 2: 30 delivered, 3 returned (10%)
    # Weighted 2-day sum = 8/40 = 20% (NOT simple mean (50%+10%)/2 = 30%!)
    for i in range(10):
        rows.append(_make_item(i, "2026-10-12", ret_init="2026-10-14" if i < 5 else None,
                               ret_comp="2026-10-18" if i < 5 else None,
                               ret_status="Returned" if i < 5 else "Not Returned",
                               reason="Size/Fit" if i < 5 else None))
    for i in range(10, 40):
        rows.append(_make_item(i, "2026-10-13", ret_init="2026-10-15" if i < 13 else None,
                               ret_comp="2026-10-19" if i < 13 else None,
                               ret_status="Returned" if i < 13 else "Not Returned",
                               reason="Size/Fit" if i < 13 else None))
    df = pd.DataFrame(rows, columns=COLS)
    _, curr = ad.prepare_current_monitoring_data(df, "2026-09-04", "2026-10-09", 30)
    rol = ad.calculate_rolling_return_rates(curr, "2026-10-09", 1000, 100, cfg)
    day2 = rol[rol["delivered_date"] == "2026-10-13"].iloc[0]
    assert day2["rolling_delivered_items"] == 40
    assert day2["rolling_returned_in_window"] == 8
    assert day2["rolling_return_rate_pct"] == 20.0
    assert day2["rolling_return_rate_pct"] != 30.0
    flagged = ad.detect_rolling_anomalies(rol, cfg)
    assert not flagged.empty


# 17–19. Period-over-period change, pp diff, relative change
def test_period_over_period_change(cfg: dict) -> None:
    rows = []
    # Previous 14d (2026-11-03..16): 40 delivered, 4 returned (10%)
    for i in range(40):
        rows.append(_make_item(i, "2026-11-05", ret_init="2026-11-07" if i < 4 else None,
                               ret_comp="2026-11-11" if i < 4 else None,
                               ret_status="Returned" if i < 4 else "Not Returned",
                               reason="Other" if i < 4 else None))
    # Current 14d (2026-11-17..30): 40 delivered, 8 returned (20%) -> +10 pp, +100% relative
    for i in range(40, 80):
        rows.append(_make_item(i, "2026-11-25", ret_init="2026-11-27" if i < 48 else None,
                               ret_comp="2026-12-01" if i < 48 else None,
                               ret_status="Returned" if i < 48 else "Not Returned",
                               reason="Other" if i < 48 else None))
    df = pd.DataFrame(rows, columns=COLS)
    _, curr = ad.prepare_current_monitoring_data(df, "2026-09-04", "2026-10-09", 30)
    sig, win = ad.detect_period_change_anomalies(curr, cfg, dimensions=[("brand", ["brand"])])
    assert win["curr_end"] == "2026-11-25"
    plat_sig = sig[sig["dimension"] == "platform"].iloc[0]
    assert plat_sig["diff_pp"] == 10.0
    assert plat_sig["relative_change_pct"] == 100.0


# 20–25. Multi-dimensional detection & benchmark selection (incl. parent fallback)
def test_multidimensional_detection_and_benchmarks(pipeline_result: dict) -> None:
    det = pipeline_result["detections"]
    dims = set(det["dimension"].unique())
    for expected in ("brand", "sku", "brand_sku", "warehouse", "brand_warehouse", "city", "brand_city", "pincode", "brand_pincode", "category", "business_type"):
        assert expected in dims
    assert set(det.loc[det["dimension"] == "brand_warehouse", "benchmark_dimension"]) == {"warehouse_historical"}
    assert set(det.loc[det["dimension"] == "brand_city", "benchmark_dimension"]) == {"city_historical"}
    assert set(det.loc[det["dimension"] == "brand_sku", "benchmark_dimension"]) == {"sku_historical"}


def test_pincode_parent_fallback_benchmark(cfg: dict) -> None:
    hist_df = pd.DataFrame([_make_item(i, "2026-09-10", pincode="888001", city="FallbackCity") for i in range(10)]
                           + [_make_item(100 + i, "2026-09-10", pincode="888002", city="FallbackCity") for i in range(30)],
                           columns=COLS)
    curr_df = pd.DataFrame([_make_item(200 + i, "2026-10-20", pincode="888001", city="FallbackCity") for i in range(35)],
                           columns=COLS)
    hist_df, _ = ad.prepare_current_monitoring_data(hist_df, "2026-09-04", "2026-10-09", 30)
    _, curr_df = ad.prepare_current_monitoring_data(curr_df, "2026-09-04", "2026-10-09", 30)
    seg = ad.calculate_segment_metrics(hist_df, curr_df, {}, cfg, dimensions=[("brand_pincode", ["brand", "pincode"])])
    assert seg.iloc[0]["benchmark_dimension"] == "city_historical_fallback"
    assert seg.iloc[0]["benchmark_key"] == "FallbackCity"
    assert seg.iloc[0]["hist_delivered_n0"] == 40


# 26–27. Classification priority & Not Evaluated
def test_classification_priority_and_not_evaluated(cfg: dict) -> None:
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 100, "curr_delivered_n1": 120, "diff_pp": 12.0, "z_score": 4.5}, cfg) == "Critical"
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 100, "curr_delivered_n1": 80, "diff_pp": 12.0, "z_score": 4.5}, cfg) == "High Priority"
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 100, "curr_delivered_n1": 40, "diff_pp": 6.0, "z_score": 3.2}, cfg) == "Watchlist"
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 100, "curr_delivered_n1": 100, "diff_pp": 2.0, "z_score": 1.0}, cfg) == "Normal"
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 20, "curr_delivered_n1": 100, "diff_pp": 15.0, "z_score": 4.5}, cfg) == "Not Evaluated"
    assert ad.calculate_anomaly_priority({"hist_delivered_n0": 100, "curr_delivered_n1": 15, "diff_pp": 15.0, "z_score": 4.5}, cfg) == "Not Evaluated"


# 28–29. Multiple signal aggregation & return-reason evidence
def test_signal_aggregation_and_reason_evidence(pipeline_result: dict) -> None:
    det = pipeline_result["detections"]
    flagged = det[det["is_anomaly_flagged"]]
    assert not flagged.empty
    assert flagged["anomaly_id"].duplicated().sum() == 0
    assert (flagged["method_count"] >= 1).all()
    assert flagged["top_observed_return_reason"].notna().all()
    assert flagged["explanation"].str.contains("Top observed reason|No returned items").all()


# 30. Reproducibility
def test_reproducibility(cleaned_df: pd.DataFrame) -> None:
    r1 = ad.run_detection_pipeline(df=cleaned_df, save_outputs=False)
    r2 = ad.run_detection_pipeline(df=cleaned_df, save_outputs=False)
    assert r1["detections"].equals(r2["detections"])
    assert r1["signals"].equals(r2["signals"])
    assert r1["rolling"].equals(r2["rolling"])


# 31. Source datasets unchanged
def test_source_datasets_unchanged() -> None:
    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(CLEANED_CSV) == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"


# 32. Zero hardcoded scenario identities in production detection engine or config
def test_no_hardcoded_scenario_identities() -> None:
    forbidden = [
        "aarambh", "vervethread", "kalaweave", "solstride",
        "wh-blr-02", "jaipur", "lucknow",
        "sku-aar-001", "sku-aar-002", "sku-aar-003", "sku-klw-001", "sku-klw-002",
        "scenario a", "scenario b", "scenario c", "scenario d",
    ]
    engine_text = (PROJECT_ROOT / "src" / "anomaly_detection.py").read_text(encoding="utf-8").lower()
    cfg_text = json.dumps(ad.load_anomaly_config()).lower()
    for token in forbidden:
        assert token not in engine_text, f"Forbidden hardcoded term {token!r} found in anomaly_detection.py"
        assert token not in cfg_text, f"Forbidden hardcoded term {token!r} found in anomaly_config.json"
