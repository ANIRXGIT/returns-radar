"""Automated pytest suite for Phase 07 historical baseline & peer benchmarking."""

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

import baseline as bl  # noqa: E402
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
def prod_df() -> pd.DataFrame:
    return load_cleaned_data(CLEANED_CSV)


@pytest.fixture(scope="module")
def prod_cfg() -> dict:
    return bl.load_baseline_config()


@pytest.fixture(scope="module")
def prod_meta() -> dict:
    return bl.load_baseline_metadata()


@pytest.fixture
def toy_df() -> pd.DataFrame:
    """Small synthetic fixture covering boundary dates, Cancelled/RTO, Immature, day-30/31, peers."""
    rows = [
        # Baseline (<= 2026-10-09), BrandA (Private Label), day-30 return -> INCLUDED
        ("O1", "I1", "2026-09-01", "2026-09-02", "2026-09-05", "2026-10-05", "2026-10-10",
         "BrandA", "Private Label", "Cat1", "Sub1", "ST1", "SK1", "M", "CUST-00001", "New", "Low",
         "Mumbai", "400001", "Prepaid", "WH-1", 1000.0, 0.0, "Delivered", "Returned",
         "Size/Fit", "Size / Fit Issue", "Too Small", 1, True, "Mature"),
        # Baseline, BrandA, day-31 return -> EXCLUDED from numerator (stays in denominator!)
        ("O2", "I2", "2026-09-02", "2026-09-03", "2026-09-06", "2026-10-07", pd.NA,
         "BrandA", "Private Label", "Cat1", "Sub1", "ST1", "SK1", "L", "CUST-00002", "Repeat", "Low",
         "Mumbai", "400001", "Prepaid", "WH-1", 1000.0, 0.0, "Delivered", "Return Initiated",
         "Other", "Changed Mind", "No Longer Needed", 1, True, "Mature"),
        # Baseline, BrandB (Private Label peer of BrandA), open return day-2 -> INCLUDED
        ("O3", "I3", "2026-09-10", "2026-09-11", "2026-09-14", "2026-09-16", pd.NA,
         "BrandB", "Private Label", "Cat1", "Sub1", "ST2", "SK2", "M", "CUST-00003", "Repeat", "Medium",
         "Delhi", "110001", "COD", "WH-2", 1200.0, 100.0, "Delivered", "Return Initiated",
         "Product Quality", "Product Quality Issue", "Stitching / Seam Failure", 1, True, "Mature"),
        # Baseline, BrandB, Not Returned
        ("O4", "I4", "2026-09-11", "2026-09-12", "2026-09-15", pd.NA, pd.NA,
         "BrandB", "Private Label", "Cat1", "Sub1", "ST2", "SK2", "S", "CUST-00003", "Repeat", "Medium",
         "Delhi", "110001", "COD", "WH-2", 1200.0, 100.0, "Delivered", "Not Returned",
         pd.NA, pd.NA, pd.NA, 1, True, "Mature"),
        # Baseline, BrandC (ONLY brand in Marketplace -> no peer brand!)
        ("O5", "I5", "2026-09-15", "2026-09-16", "2026-09-20", pd.NA, pd.NA,
         "BrandC", "Marketplace", "Cat2", "Sub2", "ST3", "SK3", "UK8", "CUST-00004", "New", "Low",
         "Jaipur", "302001", "Prepaid", "WH-1", 1500.0, 0.0, "Delivered", "Not Returned",
         pd.NA, pd.NA, pd.NA, 1, True, "Mature"),
        # Cancelled (in date range) -> EXCLUDED
        ("O6", "I6", "2026-09-12", pd.NA, pd.NA, pd.NA, pd.NA,
         "BrandA", "Private Label", "Cat1", "Sub1", "ST1", "SK1", "S", "CUST-00001", "New", "Low",
         "Mumbai", "400001", "Prepaid", "WH-1", 1000.0, 0.0, "Cancelled", "Not Applicable",
         pd.NA, pd.NA, pd.NA, 1, False, "Not Applicable"),
        # RTO (in date range) -> EXCLUDED
        ("O7", "I7", "2026-09-13", "2026-09-14", pd.NA, pd.NA, pd.NA,
         "BrandB", "Private Label", "Cat1", "Sub1", "ST2", "SK2", "L", "CUST-00002", "Repeat", "Low",
         "Delhi", "110001", "COD", "WH-2", 1200.0, 0.0, "RTO", "Not Applicable",
         pd.NA, pd.NA, pd.NA, 1, False, "Not Applicable"),
        # Post-baseline Mature (delivered 2026-10-20), BrandA Returned day-3
        ("O8", "I8", "2026-10-16", "2026-10-17", "2026-10-20", "2026-10-23", "2026-10-28",
         "BrandA", "Private Label", "Cat1", "Sub1", "ST1", "SK1", "M", "CUST-00001", "New", "Low",
         "Mumbai", "400001", "Prepaid", "WH-1", 1000.0, 0.0, "Delivered", "Returned",
         "Size/Fit", "Size / Fit Issue", "Inconsistent Size Chart", 1, True, "Mature"),
        # Immature Delivered -> EXCLUDED from both baseline and mature post-baseline
        ("O9", "I9", "2026-11-29", "2026-12-01", "2026-12-04", "2026-12-06", "2026-12-10",
         "BrandA", "Private Label", "Cat1", "Sub1", "ST1", "SK1", "M", "CUST-00001", "New", "Low",
         "Mumbai", "400001", "Prepaid", "WH-1", 1000.0, 0.0, "Delivered", "Returned",
         "Size/Fit", "Size / Fit Issue", "Too Small", 1, True, "Immature"),
    ]
    return pd.DataFrame(rows, columns=COLS)


def _toy_cfg(min_n: int = 2) -> dict:
    return {
        "baseline_start_date": "AUTO",
        "baseline_end_date": "2026-10-09",
        "minimum_sample_size": min_n,
        "benchmark_method": "weighted_return_rate",
        "peer_group_exclude_self": True,
        "return_observation_window_days": "FROM_DATABASE_METADATA",
        "baseline_refresh_policy": "recalculate_on_dataset_refresh",
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def test_config_contains_no_anomaly_labels(prod_cfg: dict) -> None:
    text = json.dumps(prod_cfg).lower()
    for term in ("aarambh", "vervethread", "kalaweave", "solstride", "scenario", "anomaly"):
        assert term not in text


def test_baseline_date_filtering(toy_df: pd.DataFrame) -> None:
    hist, start_ts, end_ts = bl.prepare_historical_cohort(toy_df, _toy_cfg(), observation_window_days=30)
    assert start_ts.strftime("%Y-%m-%d") == "2026-09-05"
    assert end_ts.strftime("%Y-%m-%d") == "2026-10-09"
    assert set(hist["order_item_id"]) == {"I1", "I2", "I3", "I4", "I5"}


def test_mature_cohort_and_exclusions(toy_df: pd.DataFrame) -> None:
    hist, _, _ = bl.prepare_historical_cohort(toy_df, _toy_cfg(), observation_window_days=30)
    assert "I6" not in set(hist["order_item_id"])  # Cancelled excluded
    assert "I7" not in set(hist["order_item_id"])  # RTO excluded
    assert "I8" not in set(hist["order_item_id"])  # Post-baseline excluded
    assert "I9" not in set(hist["order_item_id"])  # Immature excluded


def test_day_30_inclusion_and_day_31_exclusion(toy_df: pd.DataFrame) -> None:
    hist, _, _ = bl.prepare_historical_cohort(toy_df, _toy_cfg(), observation_window_days=30)
    by_id = hist.set_index("order_item_id")["_is_ret_in_window"].to_dict()
    assert by_id["I1"] is True   # Day 30 INCLUDED
    assert by_id["I2"] is False  # Day 31 EXCLUDED
    assert by_id["I3"] is True   # Day 2 open INCLUDED


def test_weighted_platform_baseline_not_simple_mean(toy_df: pd.DataFrame) -> None:
    hist, s, e = bl.prepare_historical_cohort(toy_df, _toy_cfg(min_n=2), observation_window_days=30)
    plat = bl.calculate_platform_baseline(hist, s, e, 30, min_sample_size=2)
    # 2 in-window returns (I1, I3) / 5 mature delivered (I1..I5) = 40.0%
    assert plat["mature_delivered_items"] == 5
    assert plat["returned_in_window"] == 2
    assert plat["completed_returns_in_window"] == 1
    assert plat["open_returns_in_window"] == 1
    assert plat["baseline_return_rate_pct"] == 40.0
    # Unweighted brand mean would be (50% + 50% + 0%) / 3 = 33.33% != 40.0%
    assert plat["baseline_return_rate_pct"] != 33.33


def test_brand_btype_cat_sku_baselines_and_sample_status(toy_df: pd.DataFrame) -> None:
    hist, _, _ = bl.prepare_historical_cohort(toy_df, _toy_cfg(min_n=2), observation_window_days=30)
    b = bl.calculate_brand_baselines(hist, 40.0, min_sample_size=2, universe_df=toy_df)
    bt = bl.calculate_business_type_baselines(hist, 40.0, min_sample_size=2, universe_df=toy_df)
    cat = bl.calculate_category_baselines(hist, 40.0, min_sample_size=2, universe_df=toy_df)
    sku = bl.calculate_sku_baselines(hist, 40.0, min_sample_size=2, universe_df=toy_df)

    assert b.loc[b["brand"] == "BrandA", "baseline_return_rate_pct"].iloc[0] == 50.0
    assert b.loc[b["brand"] == "BrandC", "sample_size_status"].iloc[0] == "Insufficient Sample"
    assert bt.loc[bt["business_type"] == "Private Label", "baseline_return_rate_pct"].iloc[0] == 50.0
    assert cat.loc[cat["category"] == "Cat1", "mature_delivered_items"].iloc[0] == 4
    assert sku["mature_delivered_items"].sum() == 5


def test_peer_group_excludes_target_brand_and_handles_missing_peers(toy_df: pd.DataFrame) -> None:
    hist, _, _ = bl.prepare_historical_cohort(toy_df, _toy_cfg(min_n=2), observation_window_days=30)
    peers = bl.calculate_peer_group_benchmarks(hist, min_sample_size=2, exclude_self=True, universe_df=toy_df)

    row_a = peers[peers["brand"] == "BrandA"].iloc[0]
    assert row_a["peer_delivered_items"] == 2  # BrandB only (I3, I4)
    assert row_a["peer_returned_in_window"] == 1
    assert row_a["peer_group_baseline_pct"] == 50.0
    assert row_a["diff_vs_peer_pp"] == 0.0

    row_c = peers[peers["brand"] == "BrandC"].iloc[0]
    assert row_c["peer_delivered_items"] == 0
    assert pd.isna(row_c["peer_group_baseline_pct"])
    assert "Unavailable" in row_c["sample_size_status"]


def test_zero_denominator_and_empty_cohort_handling(toy_df: pd.DataFrame) -> None:
    empty_hist = toy_df.iloc[0:0].copy()
    empty_hist["_is_ret_in_window"] = pd.Series(dtype=bool)
    empty_hist["_is_comp_in_window"] = pd.Series(dtype=bool)
    empty_hist["_is_open_in_window"] = pd.Series(dtype=bool)
    empty_hist["_delivered_ts"] = pd.Series(dtype="datetime64[ns]")
    res = bl.calculate_weighted_baseline(empty_hist, min_sample_size=30)
    assert res["baseline_return_rate_pct"] is None
    assert res["sample_size_status"] == "Insufficient Sample"
    wk = bl.calculate_weekly_baseline_metrics(empty_hist, pd.Timestamp("2026-09-01"), pd.Timestamp("2026-10-09"))
    assert len(wk) == 0


def test_weekly_baseline_metrics_and_partial_weeks(toy_df: pd.DataFrame) -> None:
    hist, s, e = bl.prepare_historical_cohort(toy_df, _toy_cfg(min_n=2), observation_window_days=30)
    wk = bl.calculate_weekly_baseline_metrics(hist, s, e, min_sample_size=2)
    assert wk["mature_delivered_items"].sum() == 5
    assert wk["returned_in_window"].sum() == 2
    assert wk["is_partial_week"].any()


def test_post_baseline_comparisons_pp_and_relative_change(toy_df: pd.DataFrame) -> None:
    hist, _, end_ts = bl.prepare_historical_cohort(toy_df, _toy_cfg(min_n=2), observation_window_days=30)
    comp = bl.calculate_baseline_comparisons(toy_df, hist, end_ts, observation_window_days=30, min_sample_size=2)
    ba = comp[(comp["dimension"] == "brand") & (comp["segment_key"] == "BrandA")].iloc[0]
    # Baseline: 1/2 = 50.0%; Post (I8 only; I9 immature excluded): 1/1 = 100.0%
    assert ba["baseline_return_rate_pct"] == 50.0
    assert ba["post_delivered_items"] == 1
    assert ba["post_return_rate_pct"] == 100.0
    assert ba["diff_pp"] == 50.0
    assert ba["relative_change_pct"] == 100.0


def test_production_baseline_excludes_all_injected_orders(prod_df: pd.DataFrame, prod_cfg: dict, prod_meta: dict) -> None:
    hist, start_ts, end_ts = bl.prepare_historical_cohort(prod_df, prod_cfg, int(prod_meta["observation_window_days"]))
    assert end_ts.strftime("%Y-%m-%d") == "2026-10-09"
    assert (pd.to_datetime(hist["order_date"]) < pd.Timestamp("2026-10-10")).all()
    assert len(hist) == 3_438
    plat = bl.calculate_platform_baseline(hist, start_ts, end_ts, int(prod_meta["observation_window_days"]), int(prod_cfg["minimum_sample_size"]))
    # Independent pandas recomputation
    expected_ret = int(hist["_is_ret_in_window"].sum())
    assert plat["baseline_return_rate_pct"] == round(100.0 * expected_ret / 3_438, 2)


def test_production_outputs_exist_and_reconcile() -> None:
    bm = pd.read_csv(bl.BASELINE_METRICS_CSV)
    bc = pd.read_csv(bl.BASELINE_COMPARISONS_CSV)
    bw = pd.read_csv(bl.BASELINE_WEEKLY_CSV)
    assert len(bm[bm["dimension"] == "brand"]) == 10
    assert len(bm[bm["dimension"] == "business_type"]) == 4
    assert len(bm[bm["dimension"] == "sku"]) == 80
    assert len(bm[bm["dimension"] == "peer_group"]) == 10
    assert len(bc[bc["dimension"] == "platform"]) == 1
    assert bw["mature_delivered_items"].sum() == int(bm.loc[bm["dimension"] == "platform", "mature_delivered_items"].iloc[0])


def test_reproducibility_and_input_immutability(prod_df: pd.DataFrame, prod_cfg: dict, prod_meta: dict) -> None:
    obs = int(prod_meta["observation_window_days"])
    min_n = int(prod_cfg["minimum_sample_size"])
    h1, s1, e1 = bl.prepare_historical_cohort(prod_df, prod_cfg, obs)
    h2, s2, e2 = bl.prepare_historical_cohort(prod_df, prod_cfg, obs)
    assert h1.equals(h2) and s1 == s2 and e1 == e2
    p1 = bl.calculate_platform_baseline(h1, s1, e1, obs, min_n)
    p2 = bl.calculate_platform_baseline(h2, s2, e2, obs, min_n)
    assert p1 == p2

    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(CLEANED_CSV) == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"
