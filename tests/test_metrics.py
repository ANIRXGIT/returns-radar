"""Automated pytest suite for Phase 06 Python metrics and SQL reconciliation."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import metrics as m  # noqa: E402


@pytest.fixture(scope="module")
def meta() -> dict:
    return m.load_metadata()


@pytest.fixture(scope="module")
def cleaned_df() -> pd.DataFrame:
    return m.load_cleaned_data()


@pytest.fixture
def boundary_df() -> pd.DataFrame:
    """Small synthetic fixture covering day-30, day-31, immature, Cancelled, RTO, and zero-count reasons."""
    rows = [
        # 1. Mature, Delivered, Returned on DAY 30 (MUST be included in 30d window)
        ("ORD-1", "OI-1", "2026-10-01", "2026-10-02", "2026-10-05", "2026-11-04", "2026-11-10",
         "BrandA", "Private Label", "Apparel", "Shirts", "STY-1", "SKU-1", "M",
         "CUST-00001", "New", "Low", "Mumbai", "400001", "Prepaid", "WH-1",
         1000.0, 100.0, "Delivered", "Returned", "Size/Fit", "Size / Fit Issue", "Too Small", 1, True, "Mature"),
        # 2. Mature, Delivered, Return Initiated on DAY 31 (MUST be excluded from 30d window)
        ("ORD-2", "OI-2", "2026-10-01", "2026-10-02", "2026-10-05", "2026-11-05", pd.NA,
         "BrandA", "Private Label", "Apparel", "Shirts", "STY-1", "SKU-1", "L",
         "CUST-00002", "Repeat", "Medium", "Delhi", "110001", "COD", "WH-1",
         1200.0, 0.0, "Delivered", "Return Initiated", "Other", "Changed Mind", "No Longer Needed", 1, True, "Mature"),
        # 3. Mature, Delivered, Not Returned
        ("ORD-3", "OI-3", "2026-10-02", "2026-10-03", "2026-10-06", pd.NA, pd.NA,
         "BrandB", "Marketplace", "Footwear", "Sneakers", "STY-2", "SKU-2", "UK8",
         "CUST-00003", "Repeat", "High", "Mumbai", "400001", "Prepaid", "WH-2",
         2000.0, 200.0, "Delivered", "Not Returned", pd.NA, pd.NA, pd.NA, 1, True, "Mature"),
        # 4. Immature, Delivered, Returned on day 2 (MUST be excluded from mature cohort rate)
        ("ORD-4", "OI-4", "2026-11-29", "2026-12-01", "2026-12-04", "2026-12-06", "2026-12-10",
         "BrandB", "Marketplace", "Footwear", "Sneakers", "STY-2", "SKU-2", "UK9",
         "CUST-00003", "Repeat", "High", "Jaipur", "302001", "COD", "WH-2",
         2000.0, 100.0, "Delivered", "Returned", "Damaged Product", "Damaged Product", "Damaged on Arrival", 1, True, "Immature"),
        # 5. Cancelled (MUST be excluded from eligible delivered)
        ("ORD-5", "OI-5", "2026-10-05", pd.NA, pd.NA, pd.NA, pd.NA,
         "BrandA", "Private Label", "Apparel", "Shirts", "STY-1", "SKU-1", "S",
         "CUST-00004", "New", "Low", "Delhi", "110001", "Prepaid", "WH-1",
         1000.0, 0.0, "Cancelled", "Not Applicable", pd.NA, pd.NA, pd.NA, 1, False, "Not Applicable"),
        # 6. RTO (MUST be excluded from eligible delivered)
        ("ORD-5", "OI-6", "2026-10-05", "2026-10-06", pd.NA, pd.NA, pd.NA,
         "BrandB", "Marketplace", "Footwear", "Sneakers", "STY-2", "SKU-2", "UK7",
         "CUST-00004", "New", "Low", "Delhi", "110001", "COD", "WH-2",
         1500.0, 0.0, "RTO", "Not Applicable", pd.NA, pd.NA, pd.NA, 1, False, "Not Applicable"),
    ]
    cols = [
        "order_id", "order_item_id", "order_date", "shipped_date", "delivered_date",
        "return_initiated_date", "return_completed_date", "brand", "business_type",
        "category", "subcategory", "style_id", "sku", "size", "customer_id",
        "customer_cohort", "customer_return_band", "city", "pincode", "payment_mode",
        "warehouse_id", "item_value", "discount", "delivery_status", "return_status",
        "return_reason", "return_reason_original", "return_subreason", "quantity",
        "is_eligible_delivered", "cohort_maturity_status",
    ]
    return pd.DataFrame(rows, columns=cols)


# --- Executive KPI counts on production cleaned dataset ---
def test_total_order_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["total_orders"] == int(cleaned_df["order_id"].nunique()) == 6_981


def test_total_item_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["total_order_items"] == len(cleaned_df) == 10_000


def test_eligible_delivered_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["eligible_delivered_items"] == 8_916


def test_mature_delivered_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["mature_delivered_items"] == 8_508
    assert kpi["immature_delivered_items"] == 408


def test_completed_return_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["completed_returns_all"] == 1_239
    assert kpi["completed_returns_in_window"] == 1_191


def test_open_return_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["open_return_requests_all"] == 170
    assert kpi["open_returns_in_window"] == 158


def test_return_initiation_count(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"], meta["data_as_of_date"])
    assert kpi["return_initiations_all"] == kpi["completed_returns_all"] + kpi["open_return_requests_all"] == 1_409
    assert kpi["returned_in_window"] == kpi["completed_returns_in_window"] + kpi["open_returns_in_window"] == 1_349


# --- Synthetic boundary-condition tests (day-30, day-31, immature, Cancelled/RTO) ---
def test_thirty_day_window_filtering(boundary_df: pd.DataFrame) -> None:
    kpi = m.calculate_executive_metrics(boundary_df, observation_window_days=30, data_as_of_date="2026-12-30")
    assert kpi["total_orders"] == 5
    assert kpi["total_order_items"] == 6
    assert kpi["return_initiations_all"] == 3  # OI-1, OI-2, OI-4
    assert kpi["returned_in_window"] == 1      # ONLY OI-1


def test_day_30_boundary_included(boundary_df: pd.DataFrame) -> None:
    brand_df = m.calculate_brand_performance(boundary_df, observation_window_days=30)
    brand_a = brand_df[brand_df["brand"] == "BrandA"].iloc[0]
    assert brand_a["mature_delivered_items"] == 2  # OI-1, OI-2
    assert brand_a["returned_in_window"] == 1      # OI-1 (day 30) included
    assert brand_a["cohort_return_rate_pct"] == 50.0


def test_day_31_boundary_excluded(boundary_df: pd.DataFrame) -> None:
    # OI-2 is open return on day 31 — must NOT count inside 30-day window
    kpi = m.calculate_executive_metrics(boundary_df, observation_window_days=30)
    assert kpi["open_return_requests_all"] == 1
    assert kpi["open_returns_in_window"] == 0


def test_immature_cohort_excluded(boundary_df: pd.DataFrame) -> None:
    brand_df = m.calculate_brand_performance(boundary_df, observation_window_days=30)
    brand_b = brand_df[brand_df["brand"] == "BrandB"].iloc[0]
    assert brand_b["eligible_delivered_items"] == 2  # OI-3, OI-4
    assert brand_b["mature_delivered_items"] == 1    # OI-3 only
    assert brand_b["immature_delivered_items"] == 1  # OI-4 excluded
    assert brand_b["returned_in_window"] == 0
    assert brand_b["cohort_return_rate_pct"] == 0.0


def test_cancelled_and_rto_excluded(boundary_df: pd.DataFrame) -> None:
    kpi = m.calculate_executive_metrics(boundary_df, observation_window_days=30)
    assert kpi["cancelled_items"] == 1
    assert kpi["rto_items"] == 1
    assert kpi["eligible_delivered_items"] == 4


def test_correct_return_rate_denominator(boundary_df: pd.DataFrame) -> None:
    kpi = m.calculate_executive_metrics(boundary_df, observation_window_days=30)
    # 1 in-window return (OI-1) / 3 mature delivered (OI-1, OI-2, OI-3) = 33.33%
    assert kpi["mature_delivered_items"] == 3
    assert kpi["returned_in_window"] == 1
    assert kpi["overall_cohort_return_rate_pct"] == 33.33


# --- Dimensional aggregation tests ---
def test_brand_aggregation(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"])
    b_df = m.calculate_brand_performance(cleaned_df, meta["observation_window_days"])
    assert len(b_df) == 10
    assert b_df["mature_delivered_items"].sum() == kpi["mature_delivered_items"]
    assert b_df["returned_in_window"].sum() == kpi["returned_in_window"]
    assert sorted(b_df["rate_rank"].tolist()) == list(range(1, 11))
    assert sorted(b_df["volume_rank"].tolist()) == list(range(1, 11))


def test_business_type_aggregation(cleaned_df: pd.DataFrame, meta: dict) -> None:
    kpi = m.calculate_executive_metrics(cleaned_df, meta["observation_window_days"])
    bt = m.calculate_business_type_performance(cleaned_df, meta["observation_window_days"])
    assert len(bt) == 4
    assert bt["mature_delivered_items"].sum() == kpi["mature_delivered_items"]
    assert bt["returned_in_window"].sum() == kpi["returned_in_window"]


def test_reason_distribution_including_zeros(cleaned_df: pd.DataFrame, boundary_df: pd.DataFrame, meta: dict) -> None:
    rd = m.calculate_return_reason_distribution(cleaned_df, meta["observation_window_days"])
    assert len(rd) == 6
    assert set(rd["return_reason"]) == set(m.STANDARD_RETURN_REASONS)
    assert abs(rd["return_reason_pct"].sum() - 100.0) <= 0.05
    # Verify zero-count categories are still preserved
    rd_small = m.calculate_return_reason_distribution(boundary_df, observation_window_days=30)
    assert len(rd_small) == 6
    assert int(rd_small.loc[rd_small["return_reason"] == "Size/Fit", "returned_in_window"].iloc[0]) == 1
    assert int(rd_small.loc[rd_small["return_reason"] == "Image Mismatch", "returned_in_window"].iloc[0]) == 0
    assert float(rd_small.loc[rd_small["return_reason"] == "Size/Fit", "return_reason_pct"].iloc[0]) == 100.0


def test_sku_and_product_metrics(cleaned_df: pd.DataFrame, meta: dict) -> None:
    prod = m.calculate_product_performance(cleaned_df, meta["observation_window_days"])
    assert set(prod.keys()) == {"category", "subcategory", "style", "sku", "size"}
    assert len(prod["sku"]) == 80
    assert prod["sku"]["mature_delivered_items"].sum() == 8_508
    assert prod["category"]["mature_delivered_items"].sum() == 8_508
    assert prod["subcategory"]["mature_delivered_items"].sum() == 8_508
    assert prod["style"]["mature_delivered_items"].sum() == 8_508
    assert prod["size"]["mature_delivered_items"].sum() == 8_508


def test_geographic_metrics(cleaned_df: pd.DataFrame, meta: dict) -> None:
    geo = m.calculate_geographic_performance(cleaned_df, meta["observation_window_days"])
    assert len(geo["city"]) == 12
    assert len(geo["pincode"]) == 36
    assert geo["city"]["returned_in_window"].sum() == 1_349
    assert geo["pincode"]["returned_in_window"].sum() == 1_349


def test_customer_metrics(cleaned_df: pd.DataFrame, meta: dict) -> None:
    cust = m.calculate_customer_performance(cleaned_df, meta["observation_window_days"])
    assert len(cust) == 5
    cohorts = cust[cust["segment_dimension"] == "customer_cohort"]
    bands = cust[cust["segment_dimension"] == "customer_return_band"]
    assert cohorts["mature_delivered_items"].sum() == 8_508
    assert bands["mature_delivered_items"].sum() == 8_508


def test_payment_mode_metrics(cleaned_df: pd.DataFrame, meta: dict) -> None:
    pay = m.calculate_payment_performance(cleaned_df, meta["observation_window_days"])
    assert set(pay["payment_mode"]) == {"COD", "Prepaid"}
    assert pay["mature_delivered_items"].sum() == 8_508
    assert pay["returned_in_window"].sum() == 1_349


def test_warehouse_metrics(cleaned_df: pd.DataFrame, meta: dict) -> None:
    wh = m.calculate_warehouse_performance(cleaned_df, meta["observation_window_days"])
    assert len(wh) == 5
    assert wh["mature_delivered_items"].sum() == 8_508
    assert wh["returned_in_window"].sum() == 1_349


def test_daily_and_weekly_activity(cleaned_df: pd.DataFrame) -> None:
    act = m.calculate_return_activity(cleaned_df)
    assert act["daily"]["return_initiations_count"].sum() == 1_409
    assert act["weekly"]["return_initiations_count"].sum() == 1_409
    assert act["monthly"]["return_initiations_activity"].sum() == 1_409


def test_monthly_performance(cleaned_df: pd.DataFrame, meta: dict) -> None:
    mp = m.calculate_monthly_performance(cleaned_df, meta["observation_window_days"])
    assert mp["delivered_items"].sum() == 8_916
    assert mp["mature_delivered_items"].sum() == 8_508
    assert mp["returned_in_window"].sum() == 1_349
    assert pd.isna(mp.loc[mp["year_month"] == "2026-12", "cohort_return_rate_pct"].iloc[0])


# --- Before/After mathematical utilities ---
def test_percentage_point_calculations() -> None:
    assert m.calculate_percentage_point_change(18.0, 13.5) == -4.5
    assert m.calculate_percentage_point_change(14.0, 17.25) == 3.25
    assert m.calculate_percentage_point_change(None, 10.0) is None


def test_relative_change_and_reduction() -> None:
    assert m.calculate_relative_change_pct(20.0, 15.0) == -25.0
    assert m.calculate_relative_change_pct(10.0, 15.0) == 50.0
    assert m.calculate_return_rate_reduction_pct(20.0, 15.0) == 25.0
    assert m.calculate_fix_implementation_pct(3, 4) == 75.0


def test_division_by_zero_handling() -> None:
    assert m.calculate_percentage(5, 0) is None
    assert m.calculate_relative_change_pct(0.0, 10.0) is None
    assert m.calculate_return_rate_reduction_pct(0.0, 5.0) is None
    assert m.calculate_fix_implementation_pct(2, 0) is None
    # Empty DataFrame safety
    empty = pd.DataFrame(columns=[
        "order_id", "order_item_id", "order_date", "shipped_date", "delivered_date",
        "return_initiated_date", "return_completed_date", "brand", "business_type",
        "category", "subcategory", "style_id", "sku", "size", "customer_id",
        "customer_cohort", "customer_return_band", "city", "pincode", "payment_mode",
        "warehouse_id", "item_value", "discount", "delivery_status", "return_status",
        "return_reason", "return_reason_original", "return_subreason", "quantity",
        "is_eligible_delivered", "cohort_maturity_status",
    ])
    kpi = m.calculate_executive_metrics(empty, observation_window_days=30)
    assert kpi["overall_cohort_return_rate_pct"] is None
    rd = m.calculate_return_reason_distribution(empty, observation_window_days=30)
    assert len(rd) == 6
    assert rd["return_reason_pct"].isna().all()


def test_sql_python_reconciliation_all_12_views(cleaned_df: pd.DataFrame) -> None:
    recon = m.reconcile_with_sql(cleaned_df, pct_tol=0.01)
    assert recon["all_passed"], f"Reconciliation discrepancies: {recon['discrepancies']}"
    assert len(recon["summary"]) == 12
    for row in recon["summary"]:
        assert row["status"] == "PASS", f"View failed: {row}"


def test_reproducibility(cleaned_df: pd.DataFrame, meta: dict) -> None:
    obs = meta["observation_window_days"]
    k1 = m.calculate_executive_metrics(cleaned_df, obs, meta["data_as_of_date"])
    k2 = m.calculate_executive_metrics(cleaned_df, obs, meta["data_as_of_date"])
    assert k1 == k2

    b1 = m.calculate_brand_performance(cleaned_df, obs)
    b2 = m.calculate_brand_performance(cleaned_df, obs)
    assert b1.equals(b2)
