"""Independent Python business-metrics engine for Returns Radar (Phase 06).

Re-implements every core business metric from sql/analytical_views.sql using
Pandas and NumPy (without calling SQLite views for calculations), retrieves
observation_window_days dynamically from dataset_metadata, provides reusable
before-and-after comparison utilities, and reconciles all 12 views against SQL.

Note: All data is synthetic and anonymised; does not represent actual Myntra data.
"""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEANED_CSV = PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv"
DB_PATH = PROJECT_ROOT / "database" / "returns_radar.db"
DATASET_NAME = "orders_cleaned"

STANDARD_RETURN_REASONS = [
    "Size/Fit",
    "Product Quality",
    "Image Mismatch",
    "Wrong Product Delivered",
    "Damaged Product",
    "Other",
]

# ---------------------------------------------------------------------------
# Data & Metadata Loaders
# ---------------------------------------------------------------------------

def load_metadata(db_path: Path = DB_PATH, dataset_name: str = DATASET_NAME) -> dict[str, Any]:
    """Load dataset provenance and observation-window parameters from SQLite."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM dataset_metadata WHERE dataset_name = ?;",
            (dataset_name,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise ValueError(f"Metadata record not found for dataset_name={dataset_name!r}")
    return dict(row)


def load_cleaned_data(csv_path: Path = CLEANED_CSV) -> pd.DataFrame:
    """Load cleaned_orders.csv read-only preserving 6-digit pincode strings."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Cleaned dataset not found: {csv_path}")
    return pd.read_csv(csv_path, dtype={"pincode": str}, keep_default_na=True)


# ---------------------------------------------------------------------------
# Reusable Mathematical & Before/After Utilities (Parts 3L & 14)
# ---------------------------------------------------------------------------

def _round_or_none(value: float | None, decimals: int = 2) -> float | None:
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return None
    return round(float(value), decimals)


def calculate_percentage(
    numerator: int | float,
    denominator: int | float,
    decimals: int = 2,
) -> float | None:
    """Compute (numerator / denominator) * 100; return None if denominator is zero."""
    if denominator is None or denominator == 0 or pd.isna(denominator):
        return None
    return round(100.0 * float(numerator) / float(denominator), decimals)


def calculate_percentage_point_change(
    before_pct: float | None,
    after_pct: float | None,
    decimals: int = 2,
) -> float | None:
    """Absolute percentage-point difference: after_pct - before_pct."""
    if before_pct is None or after_pct is None or pd.isna(before_pct) or pd.isna(after_pct):
        return None
    return round(float(after_pct) - float(before_pct), decimals)


def calculate_relative_change_pct(
    before_pct: float | None,
    after_pct: float | None,
    decimals: int = 2,
) -> float | None:
    """Relative percentage change: ((after_pct - before_pct) / before_pct) * 100."""
    if before_pct is None or after_pct is None or pd.isna(before_pct) or pd.isna(after_pct):
        return None
    if float(before_pct) == 0.0:
        return None
    return round(((float(after_pct) - float(before_pct)) / float(before_pct)) * 100.0, decimals)


def calculate_return_rate_reduction_pct(
    before_rate_pct: float | None,
    after_rate_pct: float | None,
    decimals: int = 2,
) -> float | None:
    """Positive percentage reduction from before_rate_pct to after_rate_pct."""
    if before_rate_pct is None or after_rate_pct is None or pd.isna(before_rate_pct) or pd.isna(after_rate_pct):
        return None
    if float(before_rate_pct) == 0.0:
        return None
    return round(((float(before_rate_pct) - float(after_rate_pct)) / float(before_rate_pct)) * 100.0, decimals)


def calculate_fix_implementation_pct(
    implemented_fixes: int | float,
    total_planned_fixes: int | float,
    decimals: int = 2,
) -> float | None:
    """Percentage of planned corrective actions implemented; None if planned is 0."""
    return calculate_percentage(implemented_fixes, total_planned_fixes, decimals=decimals)


# ---------------------------------------------------------------------------
# Internal Cohort Preparation (non-mutating)
# ---------------------------------------------------------------------------

def _prepare_df(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Attach derived boolean flags on a copy without altering caller DataFrame."""
    work = df.copy()
    elig_raw = work["is_eligible_delivered"]
    if elig_raw.dtype == bool:
        work["_is_eligible"] = elig_raw
    else:
        work["_is_eligible"] = pd.to_numeric(elig_raw, errors="coerce").fillna(0).astype(int) == 1

    work["_is_mature"] = work["_is_eligible"] & (work["cohort_maturity_status"] == "Mature")
    work["_is_immature"] = work["_is_eligible"] & (work["cohort_maturity_status"] == "Immature")

    deliv_ts = pd.to_datetime(work["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_init_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    work["_delivered_ts"] = deliv_ts
    work["_ret_init_ts"] = ret_init_ts

    window_end = deliv_ts + pd.Timedelta(days=int(observation_window_days))
    work["_is_ret_init_all"] = work["_is_eligible"] & ret_init_ts.notna()
    work["_is_ret_in_window"] = work["_is_mature"] & ret_init_ts.notna() & (ret_init_ts <= window_end)
    work["_is_comp_all"] = work["return_status"] == "Returned"
    work["_is_open_all"] = work["return_status"] == "Return Initiated"
    work["_is_comp_in_window"] = work["_is_ret_in_window"] & work["_is_comp_all"]
    work["_is_open_in_window"] = work["_is_ret_in_window"] & work["_is_open_all"]
    return work


def _platform_raw_rate_pct(work: pd.DataFrame) -> float | None:
    mature_cnt = int(work["_is_mature"].sum())
    if mature_cnt == 0:
        return None
    return 100.0 * float(work["_is_ret_in_window"].sum()) / float(mature_cnt)


def _safe_series_pct(num: pd.Series, den: pd.Series) -> pd.Series:
    den_float = den.astype(float).replace(0.0, np.nan)
    return (100.0 * num.astype(float) / den_float).round(2)


def _safe_series_diff(num: pd.Series, den: pd.Series, platform_raw: float | None) -> pd.Series:
    if platform_raw is None:
        return pd.Series(np.nan, index=num.index, dtype=float)
    den_float = den.astype(float).replace(0.0, np.nan)
    raw_pct = 100.0 * num.astype(float) / den_float
    return (raw_pct - platform_raw).round(2)


# ---------------------------------------------------------------------------
# Core Metric Functions (Parts 4–13)
# ---------------------------------------------------------------------------

def calculate_executive_metrics(
    df: pd.DataFrame,
    observation_window_days: int,
    data_as_of_date: str | None = None,
) -> dict[str, Any]:
    """Executive KPI summary reconciling orders, items, lifecycle, and cohort rate."""
    work = _prepare_df(df, observation_window_days)

    total_orders = int(work["order_id"].nunique())
    total_order_items = int(len(work))
    eligible_delivered = int(work["_is_eligible"].sum())
    mature_delivered = int(work["_is_mature"].sum())
    immature_delivered = int(work["_is_immature"].sum())
    cancelled_items = int((work["delivery_status"] == "Cancelled").sum())
    rto_items = int((work["delivery_status"] == "RTO").sum())
    not_returned = int((work["return_status"] == "Not Returned").sum())

    return_initiations_all = int(work["_is_ret_init_all"].sum())
    completed_returns_all = int(work["_is_comp_all"].sum())
    open_return_requests_all = int(work["_is_open_all"].sum())

    returned_in_window = int(work["_is_ret_in_window"].sum())
    completed_in_window = int(work["_is_comp_in_window"].sum())
    open_in_window = int(work["_is_open_in_window"].sum())

    overall_rate = calculate_percentage(returned_in_window, mature_delivered, decimals=2)

    return {
        "total_orders": total_orders,
        "total_order_items": total_order_items,
        "eligible_delivered_items": eligible_delivered,
        "mature_delivered_items": mature_delivered,
        "immature_delivered_items": immature_delivered,
        "cancelled_items": cancelled_items,
        "rto_items": rto_items,
        "return_initiations_all": return_initiations_all,
        "completed_returns_all": completed_returns_all,
        "open_return_requests_all": open_return_requests_all,
        "not_returned_delivered_items": not_returned,
        "returned_in_window": returned_in_window,
        "completed_returns_in_window": completed_in_window,
        "open_returns_in_window": open_in_window,
        "overall_cohort_return_rate_pct": overall_rate,
        "data_as_of_date": data_as_of_date,
        "observation_window_days": int(observation_window_days),
    }


def calculate_brand_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Brand-level mature cohort metrics, platform comparator, and rate/volume ranks."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)

    grp = work.groupby(["brand", "business_type"], as_index=False).agg(
        total_order_items=("order_item_id", "count"),
        eligible_delivered_items=("_is_eligible", "sum"),
        mature_delivered_items=("_is_mature", "sum"),
        immature_delivered_items=("_is_immature", "sum"),
        returned_in_window=("_is_ret_in_window", "sum"),
        completed_returns_in_window=("_is_comp_in_window", "sum"),
        open_returns_in_window=("_is_open_in_window", "sum"),
        completed_returns_all=("_is_comp_all", "sum"),
        open_returns_all=("_is_open_all", "sum"),
    )
    int_cols = [c for c in grp.columns if c not in ("brand", "business_type")]
    for col in int_cols:
        grp[col] = grp[col].astype(int)

    raw_rate = 100.0 * grp["returned_in_window"].astype(float) / grp["mature_delivered_items"].astype(float).replace(0.0, np.nan)
    grp["cohort_return_rate_pct"] = raw_rate.round(2)
    grp["platform_return_rate_pct"] = _round_or_none(plat_raw, 2)
    grp["return_rate_diff_pp"] = (raw_rate - plat_raw).round(2) if plat_raw is not None else np.nan

    # Match SQL RANK() OVER (ORDER BY unrounded_rate DESC, brand ASC)
    rate_sort = grp.assign(_raw_rate=raw_rate).sort_values(
        ["_raw_rate", "brand"], ascending=[False, True], na_position="last"
    )
    rate_sort["rate_rank"] = range(1, len(rate_sort) + 1)
    grp = grp.merge(rate_sort[["brand", "rate_rank"]], on="brand", how="left")

    vol_sort = grp.sort_values(["returned_in_window", "brand"], ascending=[False, True])
    vol_sort["volume_rank"] = range(1, len(vol_sort) + 1)
    grp = grp.merge(vol_sort[["brand", "volume_rank"]], on="brand", how="left")

    return grp.sort_values(["cohort_return_rate_pct", "brand"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_business_type_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Performance metrics grouped by business_type."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)

    grp = work.groupby("business_type", as_index=False).agg(
        brand_count=("brand", "nunique"),
        eligible_delivered_items=("_is_eligible", "sum"),
        mature_delivered_items=("_is_mature", "sum"),
        immature_delivered_items=("_is_immature", "sum"),
        returned_in_window=("_is_ret_in_window", "sum"),
        completed_returns_in_window=("_is_comp_in_window", "sum"),
        open_returns_in_window=("_is_open_in_window", "sum"),
        completed_returns_all=("_is_comp_all", "sum"),
        open_returns_all=("_is_open_all", "sum"),
    )
    for col in grp.columns:
        if col != "business_type":
            grp[col] = grp[col].astype(int)

    grp["cohort_return_rate_pct"] = _safe_series_pct(grp["returned_in_window"], grp["mature_delivered_items"])
    grp["return_rate_diff_pp"] = _safe_series_diff(grp["returned_in_window"], grp["mature_delivered_items"], plat_raw)
    return grp.sort_values(["cohort_return_rate_pct", "business_type"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_return_reason_distribution(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Distribution across all six standardised return-reason categories (includes zeros)."""
    work = _prepare_df(df, observation_window_days)
    base_reasons = pd.DataFrame({"return_reason": STANDARD_RETURN_REASONS})

    in_win_df = work[work["_is_ret_in_window"]]
    iw_grp = in_win_df.groupby("return_reason", as_index=False).agg(
        returned_in_window=("order_item_id", "count"),
        completed_returns_in_window=("_is_comp_all", "sum"),
        open_returns_in_window=("_is_open_all", "sum"),
    )

    all_ret_df = work[work["_is_ret_init_all"]]
    ac_grp = all_ret_df.groupby("return_reason", as_index=False).agg(
        returned_items_all_cohorts=("order_item_id", "count"),
    )

    out = base_reasons.merge(iw_grp, on="return_reason", how="left").merge(ac_grp, on="return_reason", how="left")
    for col in ("returned_in_window", "completed_returns_in_window", "open_returns_in_window", "returned_items_all_cohorts"):
        out[col] = out[col].fillna(0).astype(int)

    total_iw = int(out["returned_in_window"].sum())
    out["total_returned_in_window"] = total_iw
    if total_iw == 0:
        out["return_reason_pct"] = np.nan
    else:
        out["return_reason_pct"] = (100.0 * out["returned_in_window"].astype(float) / float(total_iw)).round(2)

    out = out.sort_values(["returned_in_window", "return_reason"], ascending=[False, True]).reset_index(drop=True)
    out["reason_rank"] = range(1, len(out) + 1)
    return out


def _aggregate_slice(
    work: pd.DataFrame,
    group_cols: list[str],
    plat_raw: float | None = None,
    include_diff: bool = False,
    extra_aggs: dict[str, tuple[str, Any]] | None = None,
) -> pd.DataFrame:
    aggs: dict[str, tuple[str, Any]] = {}
    if extra_aggs:
        aggs.update(extra_aggs)
    aggs.update(
        {
            "eligible_delivered_items": ("_is_eligible", "sum"),
            "mature_delivered_items": ("_is_mature", "sum"),
            "immature_delivered_items": ("_is_immature", "sum"),
            "returned_in_window": ("_is_ret_in_window", "sum"),
            "completed_returns_in_window": ("_is_comp_in_window", "sum"),
            "open_returns_in_window": ("_is_open_in_window", "sum"),
        }
    )
    grp = work.groupby(group_cols, as_index=False).agg(**aggs)
    for col in aggs:
        grp[col] = grp[col].astype(int)
    grp["cohort_return_rate_pct"] = _safe_series_pct(grp["returned_in_window"], grp["mature_delivered_items"])
    if include_diff:
        grp["return_rate_diff_pp"] = _safe_series_diff(grp["returned_in_window"], grp["mature_delivered_items"], plat_raw)
    return grp


def calculate_product_performance(df: pd.DataFrame, observation_window_days: int) -> dict[str, pd.DataFrame]:
    """Product analytics across category, subcategory, style, SKU, and size (preserving sample sizes)."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)

    category_df = _aggregate_slice(
        work,
        ["category"],
        extra_aggs={"brand_count": ("brand", "nunique"), "sku_count": ("sku", "nunique")},
    ).sort_values(["cohort_return_rate_pct", "category"], ascending=[False, True], na_position="last").reset_index(drop=True)

    subcategory_df = _aggregate_slice(work, ["category", "subcategory"]).sort_values(
        ["cohort_return_rate_pct", "subcategory"], ascending=[False, True], na_position="last"
    ).reset_index(drop=True)

    style_df = _aggregate_slice(work, ["brand", "style_id", "subcategory"]).sort_values(
        ["cohort_return_rate_pct", "style_id"], ascending=[False, True], na_position="last"
    ).reset_index(drop=True)

    sku_df = _aggregate_slice(
        work,
        ["brand", "business_type", "category", "subcategory", "style_id", "sku"],
        plat_raw=plat_raw,
        include_diff=True,
    ).sort_values(["cohort_return_rate_pct", "sku"], ascending=[False, True], na_position="last").reset_index(drop=True)

    size_df = _aggregate_slice(work, ["size"]).sort_values(
        ["cohort_return_rate_pct", "size"], ascending=[False, True], na_position="last"
    ).reset_index(drop=True)

    return {
        "category": category_df,
        "subcategory": subcategory_df,
        "style": style_df,
        "sku": sku_df,
        "size": size_df,
    }


def calculate_geographic_performance(df: pd.DataFrame, observation_window_days: int) -> dict[str, pd.DataFrame]:
    """Geographic performance at city and pincode levels."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)

    city_df = _aggregate_slice(
        work,
        ["city"],
        plat_raw=plat_raw,
        include_diff=True,
        extra_aggs={"pincode_count": ("pincode", "nunique")},
    ).sort_values(["cohort_return_rate_pct", "city"], ascending=[False, True], na_position="last").reset_index(drop=True)

    pincode_df = _aggregate_slice(
        work,
        ["city", "pincode"],
        plat_raw=plat_raw,
        include_diff=True,
    ).sort_values(["cohort_return_rate_pct", "pincode"], ascending=[False, True], na_position="last").reset_index(drop=True)

    return {"city": city_df, "pincode": pincode_df}


def calculate_customer_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Objective customer segmentation by cohort (New/Repeat) and return band (Low/Medium/High)."""
    work = _prepare_df(df, observation_window_days)

    cohort_df = _aggregate_slice(
        work, ["customer_cohort"], extra_aggs={"distinct_customers": ("customer_id", "nunique")}
    ).rename(columns={"customer_cohort": "segment_value"})
    cohort_df.insert(0, "segment_dimension", "customer_cohort")

    band_df = _aggregate_slice(
        work, ["customer_return_band"], extra_aggs={"distinct_customers": ("customer_id", "nunique")}
    ).rename(columns={"customer_return_band": "segment_value"})
    band_df.insert(0, "segment_dimension", "customer_return_band")

    out = pd.concat([cohort_df, band_df], ignore_index=True)
    return out.sort_values(["segment_dimension", "cohort_return_rate_pct", "segment_value"], ascending=[True, False, True], na_position="last").reset_index(drop=True)


def calculate_payment_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Payment-mode comparison (COD vs Prepaid) including Cancelled/RTO counts."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)
    work["_is_cancelled"] = work["delivery_status"] == "Cancelled"
    work["_is_rto"] = work["delivery_status"] == "RTO"

    grp = _aggregate_slice(
        work,
        ["payment_mode"],
        plat_raw=plat_raw,
        include_diff=True,
        extra_aggs={
            "total_orders": ("order_id", "nunique"),
            "total_order_items": ("order_item_id", "count"),
            "cancelled_items": ("_is_cancelled", "sum"),
            "rto_items": ("_is_rto", "sum"),
        },
    )
    return grp.sort_values(["cohort_return_rate_pct", "payment_mode"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_warehouse_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Warehouse-level delivery, separate completed/open returns, and cohort return rate."""
    work = _prepare_df(df, observation_window_days)
    plat_raw = _platform_raw_rate_pct(work)

    grp = _aggregate_slice(
        work,
        ["warehouse_id"],
        plat_raw=plat_raw,
        include_diff=True,
        extra_aggs={
            "completed_returns_all": ("_is_comp_all", "sum"),
            "open_returns_all": ("_is_open_all", "sum"),
        },
    )
    return grp.sort_values(["cohort_return_rate_pct", "warehouse_id"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_return_activity(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Operational return-initiation activity grouped by return_initiated_date (NOT cohort rate)."""
    work = df.copy()
    elig_raw = work["is_eligible_delivered"]
    is_elig = elig_raw if elig_raw.dtype == bool else (pd.to_numeric(elig_raw, errors="coerce").fillna(0).astype(int) == 1)
    ret_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    active = work[is_elig & ret_ts.notna()].copy()
    active["_ret_ts"] = ret_ts.loc[active.index]
    active["_is_comp"] = active["return_status"] == "Returned"
    active["_is_open"] = active["return_status"] == "Return Initiated"

    daily = active.groupby("return_initiated_date", as_index=False).agg(
        return_initiations_count=("order_item_id", "count"),
        completed_returns_count=("_is_comp", "sum"),
        open_return_requests_count=("_is_open", "sum"),
        distinct_orders_affected=("order_id", "nunique"),
        distinct_brands_affected=("brand", "nunique"),
    ).rename(columns={"return_initiated_date": "activity_date"})
    for col in ("return_initiations_count", "completed_returns_count", "open_return_requests_count", "distinct_orders_affected", "distinct_brands_affected"):
        daily[col] = daily[col].astype(int)
    daily = daily.sort_values("activity_date").reset_index(drop=True)

    # Match SQL strftime('%Y-W%W', return_initiated_date) (Monday-based week)
    active["year_week"] = active["_ret_ts"].dt.strftime("%Y-W%W")
    weekly = active.groupby("year_week", as_index=False).agg(
        return_initiations_count=("order_item_id", "count"),
        completed_returns_count=("_is_comp", "sum"),
        open_return_requests_count=("_is_open", "sum"),
    )
    for col in ("return_initiations_count", "completed_returns_count", "open_return_requests_count"):
        weekly[col] = weekly[col].astype(int)
    weekly = weekly.sort_values("year_week").reset_index(drop=True)

    active["year_month"] = active["_ret_ts"].dt.strftime("%Y-%m")
    monthly = active.groupby("year_month", as_index=False).agg(
        return_initiations_activity=("order_item_id", "count"),
        completed_returns_activity=("_is_comp", "sum"),
        open_returns_activity=("_is_open", "sum"),
    )
    for col in ("return_initiations_activity", "completed_returns_activity", "open_returns_activity"):
        monthly[col] = monthly[col].astype(int)
    monthly = monthly.sort_values("year_month").reset_index(drop=True)

    return {"daily": daily, "weekly": weekly, "monthly": monthly}


def calculate_monthly_performance(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Monthly delivered-cohort performance aligned side-by-side with initiation activity."""
    work = _prepare_df(df, observation_window_days)

    deliv = work[work["_is_eligible"] & work["_delivered_ts"].notna()].copy()
    deliv["year_month"] = deliv["_delivered_ts"].dt.strftime("%Y-%m")
    cohort_m = deliv.groupby("year_month", as_index=False).agg(
        delivered_items=("order_item_id", "count"),
        mature_delivered_items=("_is_mature", "sum"),
        immature_delivered_items=("_is_immature", "sum"),
        returned_in_window=("_is_ret_in_window", "sum"),
        completed_returns_in_window=("_is_comp_in_window", "sum"),
        open_returns_in_window=("_is_open_in_window", "sum"),
    )

    activity_m = calculate_return_activity(df)["monthly"]

    months = sorted(set(cohort_m["year_month"]).union(set(activity_m["year_month"])))
    out = pd.DataFrame({"year_month": months})
    out = out.merge(cohort_m, on="year_month", how="left").merge(activity_m, on="year_month", how="left")

    int_cols = [c for c in out.columns if c != "year_month"]
    for col in int_cols:
        out[col] = out[col].fillna(0).astype(int)

    out["cohort_return_rate_pct"] = _safe_series_pct(out["returned_in_window"], out["mature_delivered_items"])
    # Preserve SQL column ordering
    ordered = [
        "year_month",
        "delivered_items",
        "mature_delivered_items",
        "immature_delivered_items",
        "returned_in_window",
        "completed_returns_in_window",
        "open_returns_in_window",
        "cohort_return_rate_pct",
        "return_initiations_activity",
        "completed_returns_activity",
        "open_returns_activity",
    ]
    return out[ordered].sort_values("year_month").reset_index(drop=True)


# ---------------------------------------------------------------------------
# SQL-Python Reconciliation Engine (Part 15)
# ---------------------------------------------------------------------------

def _compare_frames(
    name: str,
    py_df: pd.DataFrame,
    sql_df: pd.DataFrame,
    key_cols: list[str],
    int_cols: list[str],
    pct_cols: list[str],
    pct_tol: float = 0.01,
) -> tuple[dict[str, Any], list[str]]:
    issues: list[str] = []
    max_pct_diff = 0.0

    if len(py_df) != len(sql_df):
        issues.append(f"{name}: row count mismatch py={len(py_df)} vs sql={len(sql_df)}")
        return {"view": name, "rows": len(sql_df), "status": "FAIL", "max_pct_diff": None, "issues": len(issues)}, issues

    py_s = py_df.sort_values(key_cols).reset_index(drop=True)
    sql_s = sql_df.sort_values(key_cols).reset_index(drop=True)

    # Verify identical keys
    for k in key_cols:
        if not (py_s[k].astype(str) == sql_s[k].astype(str)).all():
            issues.append(f"{name}: key column mismatch on {k}")

    for c in int_cols:
        py_vals = py_s[c].astype(int)
        sql_vals = sql_s[c].astype(int)
        mism = int((py_vals != sql_vals).sum())
        if mism > 0:
            issues.append(f"{name}: integer column {c} has {mism} mismatched rows")

    for c in pct_cols:
        py_vals = pd.to_numeric(py_s[c], errors="coerce")
        sql_vals = pd.to_numeric(sql_s[c], errors="coerce")
        na_mismatch = int((py_vals.isna() != sql_vals.isna()).sum())
        if na_mismatch > 0:
            issues.append(f"{name}: float column {c} has {na_mismatch} NULL mismatches")
            continue
        both = py_vals.notna() & sql_vals.notna()
        if both.any():
            diffs = (py_vals[both] - sql_vals[both]).abs()
            col_max = float(diffs.max())
            max_pct_diff = max(max_pct_diff, col_max)
            bad = int((diffs > pct_tol).sum())
            if bad > 0:
                issues.append(f"{name}: float column {c} has {bad} rows exceeding tolerance {pct_tol} (max_diff={col_max:.4f})")

    status = "PASS" if not issues else "FAIL"
    return {
        "view": name,
        "rows": len(sql_df),
        "status": status,
        "max_pct_diff": round(max_pct_diff, 4),
        "issues": len(issues),
    }, issues


def reconcile_with_sql(
    df: pd.DataFrame,
    db_path: Path = DB_PATH,
    observation_window_days: int | None = None,
    data_as_of_date: str | None = None,
    pct_tol: float = 0.01,
) -> dict[str, Any]:
    """Reconcile all 12 Python analytical outputs against live SQLite views."""
    meta = load_metadata(db_path)
    obs_days = int(meta["observation_window_days"]) if observation_window_days is None else int(observation_window_days)
    as_of = str(meta["data_as_of_date"]) if data_as_of_date is None else str(data_as_of_date)

    conn = sqlite3.connect(str(db_path))
    try:
        sql_overall = pd.read_sql_query("SELECT * FROM vw_overall_metrics;", conn)
        sql_brand = pd.read_sql_query("SELECT * FROM vw_brand_performance;", conn)
        sql_btype = pd.read_sql_query("SELECT * FROM vw_business_type_performance;", conn)
        sql_reason = pd.read_sql_query("SELECT * FROM vw_return_reason_distribution;", conn)
        sql_daily = pd.read_sql_query("SELECT * FROM vw_daily_return_activity;", conn)
        sql_monthly = pd.read_sql_query("SELECT * FROM vw_monthly_return_performance;", conn)
        sql_cat = pd.read_sql_query("SELECT * FROM vw_category_performance;", conn)
        sql_sku = pd.read_sql_query("SELECT * FROM vw_sku_performance;", conn)
        sql_geo = pd.read_sql_query("SELECT * FROM vw_geographic_performance;", conn)
        sql_cust = pd.read_sql_query("SELECT * FROM vw_customer_performance;", conn)
        sql_pay = pd.read_sql_query("SELECT * FROM vw_payment_mode_performance;", conn)
        sql_wh = pd.read_sql_query("SELECT * FROM vw_warehouse_performance;", conn)
    finally:
        conn.close()

    py_overall = pd.DataFrame([calculate_executive_metrics(df, obs_days, as_of)])
    py_brand = calculate_brand_performance(df, obs_days)
    py_btype = calculate_business_type_performance(df, obs_days)
    py_reason = calculate_return_reason_distribution(df, obs_days)
    py_daily = calculate_return_activity(df)["daily"]
    py_monthly = calculate_monthly_performance(df, obs_days)
    py_prod = calculate_product_performance(df, obs_days)
    py_geo = calculate_geographic_performance(df, obs_days)["city"]
    py_cust = calculate_customer_performance(df, obs_days)
    py_pay = calculate_payment_performance(df, obs_days)
    py_wh = calculate_warehouse_performance(df, obs_days)

    specs = [
        (
            "vw_overall_metrics", py_overall, sql_overall, ["data_as_of_date"],
            ["total_orders", "total_order_items", "eligible_delivered_items", "mature_delivered_items",
             "immature_delivered_items", "cancelled_items", "rto_items", "return_initiations_all",
             "completed_returns_all", "open_return_requests_all", "not_returned_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window", "observation_window_days"],
            ["overall_cohort_return_rate_pct"],
        ),
        (
            "vw_brand_performance", py_brand, sql_brand, ["brand", "business_type"],
            ["total_order_items", "eligible_delivered_items", "mature_delivered_items", "immature_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window",
             "completed_returns_all", "open_returns_all", "rate_rank", "volume_rank"],
            ["cohort_return_rate_pct", "platform_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_business_type_performance", py_btype, sql_btype, ["business_type"],
            ["brand_count", "eligible_delivered_items", "mature_delivered_items", "immature_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window",
             "completed_returns_all", "open_returns_all"],
            ["cohort_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_return_reason_distribution", py_reason, sql_reason, ["return_reason"],
            ["returned_in_window", "completed_returns_in_window", "open_returns_in_window",
             "returned_items_all_cohorts", "total_returned_in_window", "reason_rank"],
            ["return_reason_pct"],
        ),
        (
            "vw_category_performance", py_prod["category"], sql_cat, ["category"],
            ["brand_count", "sku_count", "eligible_delivered_items", "mature_delivered_items",
             "immature_delivered_items", "returned_in_window", "completed_returns_in_window", "open_returns_in_window"],
            ["cohort_return_rate_pct"],
        ),
        (
            "vw_sku_performance", py_prod["sku"], sql_sku, ["sku"],
            ["eligible_delivered_items", "mature_delivered_items", "immature_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window"],
            ["cohort_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_geographic_performance", py_geo, sql_geo, ["city"],
            ["pincode_count", "eligible_delivered_items", "mature_delivered_items",
             "immature_delivered_items", "returned_in_window", "completed_returns_in_window", "open_returns_in_window"],
            ["cohort_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_customer_performance", py_cust, sql_cust, ["segment_dimension", "segment_value"],
            ["distinct_customers", "eligible_delivered_items", "mature_delivered_items",
             "immature_delivered_items", "returned_in_window", "completed_returns_in_window", "open_returns_in_window"],
            ["cohort_return_rate_pct"],
        ),
        (
            "vw_payment_mode_performance", py_pay, sql_pay, ["payment_mode"],
            ["total_orders", "total_order_items", "cancelled_items", "rto_items", "eligible_delivered_items",
             "mature_delivered_items", "immature_delivered_items", "returned_in_window",
             "completed_returns_in_window", "open_returns_in_window"],
            ["cohort_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_warehouse_performance", py_wh, sql_wh, ["warehouse_id"],
            ["eligible_delivered_items", "mature_delivered_items", "immature_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window",
             "completed_returns_all", "open_returns_all"],
            ["cohort_return_rate_pct", "return_rate_diff_pp"],
        ),
        (
            "vw_daily_return_activity", py_daily, sql_daily, ["activity_date"],
            ["return_initiations_count", "completed_returns_count", "open_return_requests_count",
             "distinct_orders_affected", "distinct_brands_affected"],
            [],
        ),
        (
            "vw_monthly_return_performance", py_monthly, sql_monthly, ["year_month"],
            ["delivered_items", "mature_delivered_items", "immature_delivered_items",
             "returned_in_window", "completed_returns_in_window", "open_returns_in_window",
             "return_initiations_activity", "completed_returns_activity", "open_returns_activity"],
            ["cohort_return_rate_pct"],
        ),
    ]

    summary: list[dict[str, Any]] = []
    discrepancies: list[str] = []
    for name, p_df, s_df, keys, ints, pcts in specs:
        row, errs = _compare_frames(name, p_df, s_df, keys, ints, pcts, pct_tol=pct_tol)
        summary.append(row)
        discrepancies.extend(errs)

    return {
        "all_passed": len(discrepancies) == 0,
        "pct_tolerance": pct_tol,
        "summary": summary,
        "discrepancies": discrepancies,
    }
