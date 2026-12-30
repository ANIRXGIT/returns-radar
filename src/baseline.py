"""Historical return-rate baseline and peer-benchmarking engine (Phase 07).

Computes weighted historical cohort baselines strictly from mature, eligible
delivered items whose delivered_date falls inside the clean historical window
configured in config/baseline_config.json. Completely independent of anomaly
scenario names or labels.

No anomaly detection, thresholds, z-scores, watchlists, or recommendations are
implemented in this module.

Note: All data is synthetic and anonymised; does not represent actual Myntra data.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from metrics import (  # noqa: E402
    CLEANED_CSV,
    DB_PATH,
    DATASET_NAME,
    calculate_percentage,
    calculate_percentage_point_change,
    calculate_relative_change_pct,
    load_cleaned_data,
    load_metadata,
)

CONFIG_PATH = PROJECT_ROOT / "config" / "baseline_config.json"
BASELINE_METRICS_CSV = PROJECT_ROOT / "data" / "processed" / "baseline_metrics.csv"
BASELINE_COMPARISONS_CSV = PROJECT_ROOT / "data" / "processed" / "baseline_comparisons.csv"
BASELINE_WEEKLY_CSV = PROJECT_ROOT / "data" / "processed" / "baseline_weekly_metrics.csv"
REPORT_PATH = PROJECT_ROOT / "reports" / "baseline_report.md"


# ---------------------------------------------------------------------------
# 1–2. Config & Metadata Loaders
# ---------------------------------------------------------------------------

def load_baseline_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load baseline calculation parameters from JSON config."""
    if not config_path.exists():
        raise FileNotFoundError(f"Baseline config not found: {config_path}")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    required_keys = {
        "baseline_start_date",
        "baseline_end_date",
        "minimum_sample_size",
        "benchmark_method",
        "peer_group_exclude_self",
        "return_observation_window_days",
        "baseline_refresh_policy",
    }
    missing = required_keys - set(cfg.keys())
    if missing:
        raise ValueError(f"Baseline config missing keys: {sorted(missing)}")
    if int(cfg["minimum_sample_size"]) <= 0:
        raise ValueError("minimum_sample_size must be positive.")
    return cfg


def load_baseline_metadata(db_path: Path = DB_PATH, dataset_name: str = DATASET_NAME) -> dict[str, Any]:
    """Retrieve data_as_of_date and observation_window_days from dataset_metadata."""
    return load_metadata(db_path=db_path, dataset_name=dataset_name)


# ---------------------------------------------------------------------------
# 3. Historical Cohort Eligibility
# ---------------------------------------------------------------------------

def _resolve_start_date(df: pd.DataFrame, cfg: dict[str, Any]) -> pd.Timestamp:
    raw = str(cfg["baseline_start_date"])
    if raw.upper() == "AUTO":
        elig_dates = pd.to_datetime(
            df.loc[df["delivered_date"].notna(), "delivered_date"],
            format="%Y-%m-%d",
            errors="coerce",
        ).dropna()
        if elig_dates.empty:
            raise ValueError("No valid delivered_date found to resolve AUTO baseline_start_date.")
        return elig_dates.min()
    return pd.Timestamp(raw)


def _flag_eligible_mature(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Attach clean cohort flags on a copy without mutating caller DataFrame."""
    work = df.copy()
    elig_raw = work["is_eligible_delivered"]
    if elig_raw.dtype == bool:
        work["_is_eligible"] = elig_raw
    else:
        work["_is_eligible"] = pd.to_numeric(elig_raw, errors="coerce").fillna(0).astype(int) == 1

    deliv_ts = pd.to_datetime(work["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_init_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    work["_delivered_ts"] = deliv_ts
    work["_ret_init_ts"] = ret_init_ts

    work["_is_mature_valid"] = (
        work["_is_eligible"]
        & (work["cohort_maturity_status"] == "Mature")
        & deliv_ts.notna()
    )
    window_end = deliv_ts + pd.Timedelta(days=int(observation_window_days))
    work["_is_ret_in_window"] = work["_is_mature_valid"] & ret_init_ts.notna() & (ret_init_ts <= window_end)
    work["_is_comp_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Returned")
    work["_is_open_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Return Initiated")
    return work


def prepare_historical_cohort(
    df: pd.DataFrame,
    config: dict[str, Any],
    observation_window_days: int,
) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    """Filter strictly to mature, eligible delivered items inside the baseline window."""
    work = _flag_eligible_mature(df, observation_window_days=observation_window_days)
    end_ts = pd.Timestamp(str(config["baseline_end_date"]))
    mature_only = work[work["_is_mature_valid"]].copy()

    if str(config["baseline_start_date"]).upper() == "AUTO":
        start_ts = mature_only["_delivered_ts"].min() if not mature_only.empty else end_ts
    else:
        start_ts = pd.Timestamp(str(config["baseline_start_date"]))

    mask = (mature_only["_delivered_ts"] >= start_ts) & (mature_only["_delivered_ts"] <= end_ts)
    hist = mature_only.loc[mask].copy().reset_index(drop=True)
    return hist, start_ts, end_ts


def _prepare_post_baseline_cohort(
    df: pd.DataFrame,
    baseline_end_date: pd.Timestamp,
    observation_window_days: int,
) -> pd.DataFrame:
    """Filter strictly to mature, eligible delivered items strictly after baseline_end_date."""
    work = _flag_eligible_mature(df, observation_window_days=observation_window_days)
    return work[work["_is_mature_valid"] & (work["_delivered_ts"] > baseline_end_date)].copy().reset_index(drop=True)


def _sample_status(n: int, min_sample_size: int) -> str:
    return "Sufficient Sample" if int(n) >= int(min_sample_size) else "Insufficient Sample"


# ---------------------------------------------------------------------------
# 4–5. Weighted & Platform Baselines
# ---------------------------------------------------------------------------

def calculate_weighted_baseline(
    cohort_df: pd.DataFrame,
    min_sample_size: int = 30,
) -> dict[str, Any]:
    """Compute a weighted return-rate baseline (sum returns / sum delivered * 100)."""
    delivered = int(len(cohort_df))
    if delivered == 0:
        return {
            "mature_delivered_items": 0,
            "completed_returns_in_window": 0,
            "open_returns_in_window": 0,
            "returned_in_window": 0,
            "baseline_return_rate_pct": None,
            "sample_size_status": _sample_status(0, min_sample_size),
            "reliable_for_comparison": False,
        }
    returned = int(cohort_df["_is_ret_in_window"].sum())
    completed = int(cohort_df["_is_comp_in_window"].sum())
    open_req = int(cohort_df["_is_open_in_window"].sum())
    rate = calculate_percentage(returned, delivered, decimals=2)
    status = _sample_status(delivered, min_sample_size)
    return {
        "mature_delivered_items": delivered,
        "completed_returns_in_window": completed,
        "open_returns_in_window": open_req,
        "returned_in_window": returned,
        "baseline_return_rate_pct": rate,
        "sample_size_status": status,
        "reliable_for_comparison": delivered >= int(min_sample_size),
    }


def calculate_platform_baseline(
    hist_df: pd.DataFrame,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    observation_window_days: int,
    min_sample_size: int = 30,
) -> dict[str, Any]:
    """Weighted platform historical baseline (never an unweighted brand average)."""
    res = calculate_weighted_baseline(hist_df, min_sample_size=min_sample_size)
    res["baseline_start_date"] = start_date.strftime("%Y-%m-%d")
    res["baseline_end_date"] = end_date.strftime("%Y-%m-%d")
    res["observation_window_days"] = int(observation_window_days)
    return res


# ---------------------------------------------------------------------------
# 6–8. Brand, Business-Type, Category, SKU Baselines
# ---------------------------------------------------------------------------

def _group_weighted_baseline(
    hist_df: pd.DataFrame,
    group_cols: list[str],
    platform_rate_pct: float | None,
    min_sample_size: int,
    all_keys_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    if hist_df.empty:
        grp = pd.DataFrame(columns=group_cols + [
            "mature_delivered_items", "completed_returns_in_window",
            "open_returns_in_window", "returned_in_window",
        ])
    else:
        grp = hist_df.groupby(group_cols, as_index=False).agg(
            mature_delivered_items=("order_item_id", "count"),
            completed_returns_in_window=("_is_comp_in_window", "sum"),
            open_returns_in_window=("_is_open_in_window", "sum"),
            returned_in_window=("_is_ret_in_window", "sum"),
        )
    if all_keys_df is not None:
        grp = all_keys_df[group_cols].drop_duplicates().merge(grp, on=group_cols, how="left")
    for col in ("mature_delivered_items", "completed_returns_in_window", "open_returns_in_window", "returned_in_window"):
        grp[col] = grp[col].fillna(0).astype(int)

    den = grp["mature_delivered_items"].astype(float).replace(0.0, np.nan)
    raw_pct = 100.0 * grp["returned_in_window"].astype(float) / den
    grp["baseline_return_rate_pct"] = raw_pct.round(2)
    grp["diff_from_platform_pp"] = (
        (raw_pct - float(platform_rate_pct)).round(2)
        if platform_rate_pct is not None
        else np.nan
    )
    grp["sample_size_status"] = grp["mature_delivered_items"].apply(lambda n: _sample_status(int(n), min_sample_size))
    grp["reliable_for_comparison"] = grp["mature_delivered_items"] >= int(min_sample_size)
    return grp


def calculate_brand_baselines(
    hist_df: pd.DataFrame,
    platform_rate_raw_pct: float | None,
    min_sample_size: int = 30,
    universe_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    keys = universe_df[["brand", "business_type"]].drop_duplicates() if universe_df is not None else None
    out = _group_weighted_baseline(hist_df, ["brand", "business_type"], platform_rate_raw_pct, min_sample_size, keys)
    return out.sort_values(["baseline_return_rate_pct", "brand"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_business_type_baselines(
    hist_df: pd.DataFrame,
    platform_rate_raw_pct: float | None,
    min_sample_size: int = 30,
    universe_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    keys = universe_df[["business_type"]].drop_duplicates() if universe_df is not None else None
    out = _group_weighted_baseline(hist_df, ["business_type"], platform_rate_raw_pct, min_sample_size, keys)
    return out.sort_values(["baseline_return_rate_pct", "business_type"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_category_baselines(
    hist_df: pd.DataFrame,
    platform_rate_raw_pct: float | None,
    min_sample_size: int = 30,
    universe_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    keys = universe_df[["category"]].drop_duplicates() if universe_df is not None else None
    out = _group_weighted_baseline(hist_df, ["category"], platform_rate_raw_pct, min_sample_size, keys)
    return out.sort_values(["baseline_return_rate_pct", "category"], ascending=[False, True], na_position="last").reset_index(drop=True)


def calculate_sku_baselines(
    hist_df: pd.DataFrame,
    platform_rate_raw_pct: float | None,
    min_sample_size: int = 30,
    universe_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    keys = universe_df[["brand", "business_type", "category", "subcategory", "style_id", "sku"]].drop_duplicates() if universe_df is not None else None
    out = _group_weighted_baseline(
        hist_df,
        ["brand", "business_type", "category", "subcategory", "style_id", "sku"],
        platform_rate_raw_pct,
        min_sample_size,
        keys,
    )
    return out.sort_values(["baseline_return_rate_pct", "sku"], ascending=[False, True], na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------
# 9. Peer-Group Benchmarks (exclude target brand!)
# ---------------------------------------------------------------------------

def calculate_peer_group_benchmarks(
    hist_df: pd.DataFrame,
    min_sample_size: int = 30,
    exclude_self: bool = True,
    universe_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Benchmark each brand against OTHER brands sharing the same business_type."""
    pairs_src = universe_df if universe_df is not None else hist_df
    brand_pairs = (
        pairs_src[["brand", "business_type"]].drop_duplicates().sort_values(["business_type", "brand"]).reset_index(drop=True)
    )
    rows: list[dict[str, Any]] = []
    for _, p in brand_pairs.iterrows():
        brand = str(p["brand"])
        btype = str(p["business_type"])

        b_sub = hist_df[hist_df["brand"] == brand]
        b_stats = calculate_weighted_baseline(b_sub, min_sample_size=min_sample_size)

        if exclude_self:
            peer_sub = hist_df[(hist_df["business_type"] == btype) & (hist_df["brand"] != brand)]
        else:
            peer_sub = hist_df[hist_df["business_type"] == btype]

        peer_n = int(len(peer_sub))
        peer_ret = int(peer_sub["_is_ret_in_window"].sum()) if peer_n > 0 else 0
        if peer_n >= int(min_sample_size):
            peer_rate = calculate_percentage(peer_ret, peer_n, decimals=2)
            peer_status = "Sufficient Sample"
            b_raw = (100.0 * b_stats["returned_in_window"] / b_stats["mature_delivered_items"]) if b_stats["mature_delivered_items"] > 0 else None
            p_raw = 100.0 * peer_ret / peer_n
            diff_pp = round(b_raw - p_raw, 2) if b_raw is not None else None
        elif peer_n > 0:
            peer_rate = None
            peer_status = "Unavailable (Insufficient Sample)"
            diff_pp = None
        else:
            peer_rate = None
            peer_status = "Unavailable (No Peer Brands)"
            diff_pp = None

        rows.append(
            {
                "brand": brand,
                "business_type": btype,
                "brand_delivered_items": b_stats["mature_delivered_items"],
                "brand_returned_in_window": b_stats["returned_in_window"],
                "brand_baseline_rate_pct": b_stats["baseline_return_rate_pct"],
                "peer_delivered_items": peer_n,
                "peer_returned_in_window": peer_ret,
                "peer_group_baseline_pct": peer_rate,
                "diff_vs_peer_pp": diff_pp,
                "sample_size_status": peer_status,
                "peer_brands_excluded_self": bool(exclude_self),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 10. Weekly Historical Baseline Cohort Metrics (by delivered_date)
# ---------------------------------------------------------------------------

def calculate_weekly_baseline_metrics(
    hist_df: pd.DataFrame,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    min_sample_size: int = 30,
) -> pd.DataFrame:
    """Group historical baseline cohorts into Monday–Sunday calendar weeks."""
    if hist_df.empty:
        return pd.DataFrame(columns=[
            "week_start_date", "week_end_date", "days_in_baseline_window", "is_partial_week",
            "mature_delivered_items", "returned_in_window", "completed_returns_in_window",
            "open_returns_in_window", "weekly_cohort_return_rate_pct", "sample_size_status",
        ])

    work = hist_df.copy()
    # Monday start of ISO/calendar week
    work["_week_start"] = work["_delivered_ts"] - pd.to_timedelta(work["_delivered_ts"].dt.day_of_week, unit="D")
    work["_week_end"] = work["_week_start"] + pd.Timedelta(days=6)

    grp = work.groupby(["_week_start", "_week_end"], as_index=False).agg(
        mature_delivered_items=("order_item_id", "count"),
        returned_in_window=("_is_ret_in_window", "sum"),
        completed_returns_in_window=("_is_comp_in_window", "sum"),
        open_returns_in_window=("_is_open_in_window", "sum"),
    ).sort_values("_week_start").reset_index(drop=True)

    days_in_win: list[int] = []
    partial_flags: list[bool] = []
    for _, r in grp.iterrows():
        eff_start = max(r["_week_start"], start_date)
        eff_end = min(r["_week_end"], end_date)
        overlap_days = max(0, int((eff_end - eff_start).days) + 1)
        days_in_win.append(overlap_days)
        partial_flags.append(overlap_days < 7)

    grp["week_start_date"] = grp["_week_start"].dt.strftime("%Y-%m-%d")
    grp["week_end_date"] = grp["_week_end"].dt.strftime("%Y-%m-%d")
    grp["days_in_baseline_window"] = days_in_win
    grp["is_partial_week"] = partial_flags
    for col in ("mature_delivered_items", "returned_in_window", "completed_returns_in_window", "open_returns_in_window"):
        grp[col] = grp[col].astype(int)
    den = grp["mature_delivered_items"].astype(float).replace(0.0, np.nan)
    grp["weekly_cohort_return_rate_pct"] = (100.0 * grp["returned_in_window"].astype(float) / den).round(2)
    grp["sample_size_status"] = grp["mature_delivered_items"].apply(lambda n: _sample_status(int(n), min_sample_size))

    return grp[[
        "week_start_date", "week_end_date", "days_in_baseline_window", "is_partial_week",
        "mature_delivered_items", "returned_in_window", "completed_returns_in_window",
        "open_returns_in_window", "weekly_cohort_return_rate_pct", "sample_size_status",
    ]]


# ---------------------------------------------------------------------------
# 11. Descriptive Post-Baseline Comparisons (no anomaly labels!)
# ---------------------------------------------------------------------------

def _compare_dim(
    dimension: str,
    hist_df: pd.DataFrame,
    post_df: pd.DataFrame,
    key_col: str | None,
    parent_col: str | None,
    min_sample_size: int,
    universe_df: pd.DataFrame,
) -> pd.DataFrame:
    if key_col is None:
        h_stats = calculate_weighted_baseline(hist_df, min_sample_size=min_sample_size)
        p_stats = calculate_weighted_baseline(post_df, min_sample_size=min_sample_size)
        h_raw = (100.0 * h_stats["returned_in_window"] / h_stats["mature_delivered_items"]) if h_stats["mature_delivered_items"] > 0 else None
        p_raw = (100.0 * p_stats["returned_in_window"] / p_stats["mature_delivered_items"]) if p_stats["mature_delivered_items"] > 0 else None
        return pd.DataFrame([{
            "dimension": "platform",
            "segment_key": "ALL_PLATFORM",
            "parent_group": "",
            "baseline_delivered_items": h_stats["mature_delivered_items"],
            "baseline_returned_in_window": h_stats["returned_in_window"],
            "baseline_return_rate_pct": h_stats["baseline_return_rate_pct"],
            "baseline_sample_status": h_stats["sample_size_status"],
            "post_delivered_items": p_stats["mature_delivered_items"],
            "post_returned_in_window": p_stats["returned_in_window"],
            "post_completed_returns_in_window": p_stats["completed_returns_in_window"],
            "post_open_returns_in_window": p_stats["open_returns_in_window"],
            "post_return_rate_pct": p_stats["baseline_return_rate_pct"],
            "post_sample_status": p_stats["sample_size_status"],
            "diff_pp": calculate_percentage_point_change(h_raw, p_raw, decimals=2),
            "relative_change_pct": calculate_relative_change_pct(h_raw, p_raw, decimals=2),
        }])

    key_cols = [key_col] if parent_col is None else [key_col, parent_col]
    base_keys = universe_df[key_cols].drop_duplicates().sort_values(key_col).reset_index(drop=True)

    h_grp = hist_df.groupby(key_col, as_index=False).agg(
        baseline_delivered_items=("order_item_id", "count"),
        baseline_returned_in_window=("_is_ret_in_window", "sum"),
    ) if not hist_df.empty else pd.DataFrame(columns=[key_col, "baseline_delivered_items", "baseline_returned_in_window"])

    p_grp = post_df.groupby(key_col, as_index=False).agg(
        post_delivered_items=("order_item_id", "count"),
        post_returned_in_window=("_is_ret_in_window", "sum"),
        post_completed_returns_in_window=("_is_comp_in_window", "sum"),
        post_open_returns_in_window=("_is_open_in_window", "sum"),
    ) if not post_df.empty else pd.DataFrame(columns=[
        key_col, "post_delivered_items", "post_returned_in_window",
        "post_completed_returns_in_window", "post_open_returns_in_window",
    ])

    merged = base_keys.merge(h_grp, on=key_col, how="left").merge(p_grp, on=key_col, how="left")
    int_cols = [
        "baseline_delivered_items", "baseline_returned_in_window",
        "post_delivered_items", "post_returned_in_window",
        "post_completed_returns_in_window", "post_open_returns_in_window",
    ]
    for col in int_cols:
        merged[col] = merged[col].fillna(0).astype(int)

    rows: list[dict[str, Any]] = []
    for _, r in merged.iterrows():
        h_n = int(r["baseline_delivered_items"])
        h_r = int(r["baseline_returned_in_window"])
        p_n = int(r["post_delivered_items"])
        p_r = int(r["post_returned_in_window"])
        h_raw = (100.0 * h_r / h_n) if h_n > 0 else None
        p_raw = (100.0 * p_r / p_n) if p_n > 0 else None
        rows.append({
            "dimension": dimension,
            "segment_key": str(r[key_col]),
            "parent_group": "" if parent_col is None else str(r[parent_col]),
            "baseline_delivered_items": h_n,
            "baseline_returned_in_window": h_r,
            "baseline_return_rate_pct": calculate_percentage(h_r, h_n, decimals=2),
            "baseline_sample_status": _sample_status(h_n, min_sample_size),
            "post_delivered_items": p_n,
            "post_returned_in_window": p_r,
            "post_completed_returns_in_window": int(r["post_completed_returns_in_window"]),
            "post_open_returns_in_window": int(r["post_open_returns_in_window"]),
            "post_return_rate_pct": calculate_percentage(p_r, p_n, decimals=2),
            "post_sample_status": _sample_status(p_n, min_sample_size),
            "diff_pp": calculate_percentage_point_change(h_raw, p_raw, decimals=2),
            "relative_change_pct": calculate_relative_change_pct(h_raw, p_raw, decimals=2),
        })
    return pd.DataFrame(rows)


def calculate_baseline_comparisons(
    df: pd.DataFrame,
    hist_df: pd.DataFrame,
    baseline_end_date: pd.Timestamp,
    observation_window_days: int,
    min_sample_size: int = 30,
) -> pd.DataFrame:
    """Descriptive comparison of post-baseline mature cohorts vs historical baseline."""
    post_df = _prepare_post_baseline_cohort(df, baseline_end_date, observation_window_days)
    parts = [
        _compare_dim("platform", hist_df, post_df, None, None, min_sample_size, df),
        _compare_dim("brand", hist_df, post_df, "brand", "business_type", min_sample_size, df),
        _compare_dim("business_type", hist_df, post_df, "business_type", None, min_sample_size, df),
        _compare_dim("category", hist_df, post_df, "category", None, min_sample_size, df),
        _compare_dim("sku", hist_df, post_df, "sku", "brand", min_sample_size, df),
    ]
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------------------
# Unified Baseline Metrics Output & Validation
# ---------------------------------------------------------------------------

def _assemble_baseline_metrics(
    platform: dict[str, Any],
    brand_df: pd.DataFrame,
    btype_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    sku_df: pd.DataFrame,
    peer_df: pd.DataFrame,
) -> pd.DataFrame:
    start_s = platform["baseline_start_date"]
    end_s = platform["baseline_end_date"]
    obs = platform["observation_window_days"]
    plat_pct = platform["baseline_return_rate_pct"]

    rows: list[dict[str, Any]] = [{
        "dimension": "platform",
        "segment_key": "ALL_PLATFORM",
        "parent_group": "",
        "baseline_start_date": start_s,
        "baseline_end_date": end_s,
        "observation_window_days": obs,
        "mature_delivered_items": platform["mature_delivered_items"],
        "returned_in_window": platform["returned_in_window"],
        "completed_returns_in_window": platform["completed_returns_in_window"],
        "open_returns_in_window": platform["open_returns_in_window"],
        "baseline_return_rate_pct": plat_pct,
        "benchmark_rate_pct": plat_pct,
        "diff_vs_benchmark_pp": 0.0 if plat_pct is not None else None,
        "peer_delivered_items": None,
        "peer_returned_in_window": None,
        "sample_size_status": platform["sample_size_status"],
        "reliable_for_comparison": platform["reliable_for_comparison"],
    }]

    for dim, src, key_col, parent_col in [
        ("brand", brand_df, "brand", "business_type"),
        ("business_type", btype_df, "business_type", None),
        ("category", cat_df, "category", None),
        ("sku", sku_df, "sku", "brand"),
    ]:
        for _, r in src.iterrows():
            rows.append({
                "dimension": dim,
                "segment_key": str(r[key_col]),
                "parent_group": "" if parent_col is None else str(r[parent_col]),
                "baseline_start_date": start_s,
                "baseline_end_date": end_s,
                "observation_window_days": obs,
                "mature_delivered_items": int(r["mature_delivered_items"]),
                "returned_in_window": int(r["returned_in_window"]),
                "completed_returns_in_window": int(r["completed_returns_in_window"]),
                "open_returns_in_window": int(r["open_returns_in_window"]),
                "baseline_return_rate_pct": None if pd.isna(r["baseline_return_rate_pct"]) else float(r["baseline_return_rate_pct"]),
                "benchmark_rate_pct": plat_pct,
                "diff_vs_benchmark_pp": None if pd.isna(r["diff_from_platform_pp"]) else float(r["diff_from_platform_pp"]),
                "peer_delivered_items": None,
                "peer_returned_in_window": None,
                "sample_size_status": str(r["sample_size_status"]),
                "reliable_for_comparison": bool(r["reliable_for_comparison"]),
            })

    for _, r in peer_df.iterrows():
        rows.append({
            "dimension": "peer_group",
            "segment_key": str(r["brand"]),
            "parent_group": str(r["business_type"]),
            "baseline_start_date": start_s,
            "baseline_end_date": end_s,
            "observation_window_days": obs,
            "mature_delivered_items": int(r["brand_delivered_items"]),
            "returned_in_window": int(r["brand_returned_in_window"]),
            "completed_returns_in_window": None,
            "open_returns_in_window": None,
            "baseline_return_rate_pct": None if pd.isna(r["brand_baseline_rate_pct"]) else float(r["brand_baseline_rate_pct"]),
            "benchmark_rate_pct": None if pd.isna(r["peer_group_baseline_pct"]) else float(r["peer_group_baseline_pct"]),
            "diff_vs_benchmark_pp": None if pd.isna(r["diff_vs_peer_pp"]) else float(r["diff_vs_peer_pp"]),
            "peer_delivered_items": int(r["peer_delivered_items"]),
            "peer_returned_in_window": int(r["peer_returned_in_window"]),
            "sample_size_status": str(r["sample_size_status"]),
            "reliable_for_comparison": str(r["sample_size_status"]) == "Sufficient Sample",
        })

    return pd.DataFrame(rows)


def validate_baseline_results(
    df: pd.DataFrame,
    hist_df: pd.DataFrame,
    platform: dict[str, Any],
    brand_df: pd.DataFrame,
    btype_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    sku_df: pd.DataFrame,
    peer_df: pd.DataFrame,
    weekly_df: pd.DataFrame,
    comparisons_df: pd.DataFrame,
    min_sample_size: int = 30,
) -> list[tuple[str, bool, str]]:
    """Verify baseline mathematical invariants and reconciliations."""
    checks: list[tuple[str, bool, str]] = []

    def add(label: str, ok: bool, detail: str) -> None:
        checks.append((label, ok, detail))

    add(
        "Historical cohort contains only eligible Mature delivered items",
        bool(hist_df["_is_mature_valid"].all()),
        f"rows={len(hist_df)}",
    )
    add(
        "Baseline excludes orders dated >= 2026-10-10",
        bool((pd.to_datetime(hist_df["order_date"]) < pd.Timestamp("2026-10-10")).all()),
        f"max_order_date={hist_df['order_date'].max()}, max_delivered_date={hist_df['delivered_date'].max()}",
    )
    add(
        "Completed + open returns equal total in-window returns",
        platform["completed_returns_in_window"] + platform["open_returns_in_window"] == platform["returned_in_window"],
        f"{platform['completed_returns_in_window']} + {platform['open_returns_in_window']} == {platform['returned_in_window']}",
    )
    add(
        "Brand totals reconcile with platform baseline",
        int(brand_df["mature_delivered_items"].sum()) == platform["mature_delivered_items"]
        and int(brand_df["returned_in_window"].sum()) == platform["returned_in_window"],
        f"delivered={int(brand_df['mature_delivered_items'].sum())}, returned={int(brand_df['returned_in_window'].sum())}",
    )
    add(
        "Business-type totals reconcile with platform baseline",
        int(btype_df["mature_delivered_items"].sum()) == platform["mature_delivered_items"]
        and int(btype_df["returned_in_window"].sum()) == platform["returned_in_window"],
        f"delivered={int(btype_df['mature_delivered_items'].sum())}, returned={int(btype_df['returned_in_window'].sum())}",
    )
    add(
        "Category totals reconcile with platform baseline",
        int(cat_df["mature_delivered_items"].sum()) == platform["mature_delivered_items"]
        and int(cat_df["returned_in_window"].sum()) == platform["returned_in_window"],
        f"delivered={int(cat_df['mature_delivered_items'].sum())}, returned={int(cat_df['returned_in_window'].sum())}",
    )
    add(
        "SKU totals reconcile with platform baseline",
        int(sku_df["mature_delivered_items"].sum()) == platform["mature_delivered_items"]
        and int(sku_df["returned_in_window"].sum()) == platform["returned_in_window"],
        f"skus={len(sku_df)}, delivered={int(sku_df['mature_delivered_items'].sum())}",
    )
    # Peer-group self-exclusion check: peer_delivered == btype_delivered - brand_delivered
    bt_map = btype_df.set_index("business_type")["mature_delivered_items"].to_dict()
    peer_ok = all(
        int(r["peer_delivered_items"]) == int(bt_map[r["business_type"]]) - int(r["brand_delivered_items"])
        for _, r in peer_df.iterrows()
    )
    add("Peer-group benchmarks exclude target brand", peer_ok, f"brands_checked={len(peer_df)}")
    add(
        "Weekly baseline totals reconcile with platform baseline",
        int(weekly_df["mature_delivered_items"].sum()) == platform["mature_delivered_items"]
        and int(weekly_df["returned_in_window"].sum()) == platform["returned_in_window"],
        f"weeks={len(weekly_df)}, delivered={int(weekly_df['mature_delivered_items'].sum())}",
    )
    # Post + baseline mature == total mature in dataset
    plat_comp = comparisons_df[comparisons_df["dimension"] == "platform"].iloc[0]
    total_mature_all = int((df["is_eligible_delivered"].astype(int).eq(1) & df["cohort_maturity_status"].eq("Mature")).sum())
    add(
        "Baseline + post-baseline mature delivered reconcile with total mature",
        int(plat_comp["baseline_delivered_items"]) + int(plat_comp["post_delivered_items"]) == total_mature_all,
        f"{int(plat_comp['baseline_delivered_items'])} + {int(plat_comp['post_delivered_items'])} == {total_mature_all}",
    )
    insuff_skus = int((sku_df["mature_delivered_items"] < min_sample_size).sum())
    add(
        "Insufficient-sample SKUs retained and flagged",
        int((sku_df["sample_size_status"] == "Insufficient Sample").sum()) == insuff_skus,
        f"insufficient_skus={insuff_skus}/{len(sku_df)}",
    )
    return checks


# ---------------------------------------------------------------------------
# Report Generation & CLI Runner
# ---------------------------------------------------------------------------

def _df_md(df: pd.DataFrame, max_rows: int | None = None) -> str:
    sub = df.head(max_rows) if max_rows is not None else df
    cols = list(sub.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in sub.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if pd.isna(v):
                cells.append("NULL")
            elif isinstance(v, float):
                cells.append(f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_baseline_report(
    config: dict[str, Any],
    meta: dict[str, Any],
    platform: dict[str, Any],
    brand_df: pd.DataFrame,
    btype_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    sku_df: pd.DataFrame,
    peer_df: pd.DataFrame,
    weekly_df: pd.DataFrame,
    comparisons_df: pd.DataFrame,
    checks: list[tuple[str, bool, str]],
    earliest_anomaly_check: dict[str, Any],
    test_note: str = "Run `.\\.venv\\Scripts\\pytest.exe tests/test_baseline.py -v` for automated test status.",
) -> None:
    insuff_sku_df = sku_df[sku_df["sample_size_status"] == "Insufficient Sample"]
    brand_comp = comparisons_df[comparisons_df["dimension"] == "brand"].sort_values("diff_pp", ascending=False)
    btype_comp = comparisons_df[comparisons_df["dimension"] == "business_type"].sort_values("diff_pp", ascending=False)
    plat_comp = comparisons_df[comparisons_df["dimension"] == "platform"]
    sku_suff_comp = comparisons_df[
        (comparisons_df["dimension"] == "sku")
        & (comparisons_df["baseline_sample_status"] == "Sufficient Sample")
        & (comparisons_df["post_sample_status"] == "Sufficient Sample")
    ].sort_values("diff_pp", ascending=False)

    val_lines = ["| # | Validation Check | Result | Details |", "| ---: | --- | --- | --- |"]
    for i, (lbl, ok, det) in enumerate(checks, start=1):
        val_lines.append(f"| {i} | {lbl} | {'PASS' if ok else 'FAIL'} | `{det}` |")
    val_md = "\n".join(val_lines)

    report = f"""# Returns Radar — Historical Baseline & Benchmarking Report

**Phase:** 07 — Historical Baseline Calculation and Benchmarking  
**Config:** `config/baseline_config.json`  
**Engine:** `src/baseline.py`  
**Outputs:** `data/processed/baseline_metrics.csv`, `data/processed/baseline_comparisons.csv`, `data/processed/baseline_weekly_metrics.csv`

> **Synthetic Data Disclaimer:** All figures reflect **synthetic, anonymised e-commerce data** and do **not** represent actual Myntra data. Post-baseline comparisons are strictly descriptive — formal anomaly detection belongs to Phase 08.

---

## SECTION A: Baseline Methodology

- **Benchmark method:** `weighted_return_rate` (`sum(returned_in_window) / sum(mature_delivered_items) × 100`). Unweighted averages of brand percentages are **never** used.
- **Eligibility:** `is_eligible_delivered = 1`, `cohort_maturity_status = 'Mature'`, valid `delivered_date` within the historical window, and return initiation (if present) on or before `delivered_date + observation_window_days`. Both completed (`Returned`) and open (`Return Initiated`) requests are included in the numerator and also reported separately.
- **Exclusions:** `Cancelled`, `RTO`, `Immature` cohorts, invalid dates, and return initiations beyond day 30.
- **Peer-group benchmark:** For each brand, computed as the weighted historical return rate of **other brands in the same `business_type`** (`peer_group_exclude_self = true`).
- **Minimum sample size:** `{config['minimum_sample_size']}` mature delivered items (illustrative project assumption, not an actual Myntra threshold).
- **Scenario independence:** `config/baseline_config.json` and `src/baseline.py` contain zero anomalous brand names or scenario labels.

---

## SECTION B: Baseline Date Selection

Direct inspection of `src/generate_data.py` confirmed that injected anomaly windows are applied by **`order_date`**, not `delivered_date`:

- Earliest injected scenario start (`order_date`): **`2026-10-10`** (`Scenario C` in `src/generate_data.py`; followed by `2026-10-16`, `2026-10-20`, `2026-10-25`).
- Minimum `ship_lag + transit_days` in generator: **`3` days** (`1 + 2`).
- Earliest actual `delivered_date` for any order with `order_date >= 2026-10-10`: **`{earliest_anomaly_check['min_deliv_for_oct10_plus']}`**.
- Orders with `order_date >= 2026-10-10` and `delivered_date <= 2026-10-09`: **`{earliest_anomaly_check['overlap_count']}`**.
- **Selected historical reference window:** **`{platform['baseline_start_date']}` to `{platform['baseline_end_date']}`** (`delivered_date`, inclusive — `{platform['mature_delivered_items']:,}` mature eligible delivered items; strictly excludes all anomaly-affected cohorts).

---

## SECTION C: Observation Window

| Parameter | Source | Value |
| --- | --- | --- |
| `data_as_of_date` | `dataset_metadata` | `{meta['data_as_of_date']}` |
| `observation_window_days` | `dataset_metadata` | `{meta['observation_window_days']}` |
| Refresh policy | `config/baseline_config.json` | `{config['baseline_refresh_policy']}` |

---

## SECTION D: Platform Baseline

| Metric | Value |
| --- | ---: |
| Historical mature delivered items | `{platform['mature_delivered_items']:,}` |
| Completed returns (30d window) | `{platform['completed_returns_in_window']:,}` |
| Open return requests (30d window) | `{platform['open_returns_in_window']:,}` |
| Total return initiations (30d window) | `{platform['returned_in_window']:,}` |
| **Weighted platform baseline (%)** | **`{platform['baseline_return_rate_pct']:.2f}%`** |
| Sample-size status | `{platform['sample_size_status']}` |

---

## SECTION E: Brand-Level Baselines (All 10 Brands)

{_df_md(brand_df[['brand', 'business_type', 'mature_delivered_items', 'completed_returns_in_window', 'open_returns_in_window', 'returned_in_window', 'baseline_return_rate_pct', 'diff_from_platform_pp', 'sample_size_status']])}

---

## SECTION F: Business-Type Baselines

{_df_md(btype_df[['business_type', 'mature_delivered_items', 'completed_returns_in_window', 'open_returns_in_window', 'returned_in_window', 'baseline_return_rate_pct', 'diff_from_platform_pp', 'sample_size_status']])}

---

## SECTION G: Category Baselines

{_df_md(cat_df[['category', 'mature_delivered_items', 'completed_returns_in_window', 'open_returns_in_window', 'returned_in_window', 'baseline_return_rate_pct', 'diff_from_platform_pp', 'sample_size_status']])}

---

## SECTION H: SKU Baselines (80 SKUs)

- **Total SKUs:** `{len(sku_df)}`
- **Sufficient Sample (`>= {config['minimum_sample_size']}`):** `{int((sku_df['sample_size_status'] == 'Sufficient Sample').sum())}` SKUs
- **Insufficient Sample (`< {config['minimum_sample_size']}`):** **`{len(insuff_sku_df)}` SKUs** *(retained and flagged, never deleted)*

### Top 10 SKUs by Historical Return Rate

{_df_md(sku_df[['brand', 'sku', 'subcategory', 'mature_delivered_items', 'returned_in_window', 'baseline_return_rate_pct', 'diff_from_platform_pp', 'sample_size_status']], max_rows=10)}

### Insufficient-Sample SKUs (`< {config['minimum_sample_size']}` mature delivered items)

{_df_md(insuff_sku_df[['brand', 'sku', 'subcategory', 'mature_delivered_items', 'returned_in_window', 'baseline_return_rate_pct', 'sample_size_status']]) if not insuff_sku_df.empty else 'None.'}

---

## SECTION I: Peer-Group Benchmarks (Target Brand Excluded)

{_df_md(peer_df[['brand', 'business_type', 'brand_delivered_items', 'brand_returned_in_window', 'brand_baseline_rate_pct', 'peer_delivered_items', 'peer_returned_in_window', 'peer_group_baseline_pct', 'diff_vs_peer_pp', 'sample_size_status']])}

---

## SECTION J: Weekly Historical Trends (by `delivered_date` Cohort)

{_df_md(weekly_df)}

*(Partial weeks at the boundaries of the `2026-09-04` to `2026-10-09` window are explicitly flagged `is_partial_week = True`. These are cohort return rates, not daily/weekly return-initiation activity.)*

---

## SECTION K: Post-Baseline Comparisons (`delivered_date > 2026-10-09`, Mature Only)

*(Strictly descriptive — no anomaly verdicts, watchlists, or priority labels are assigned in Phase 07.)*

### Platform

{_df_md(plat_comp[['segment_key', 'baseline_delivered_items', 'baseline_returned_in_window', 'baseline_return_rate_pct', 'post_delivered_items', 'post_returned_in_window', 'post_return_rate_pct', 'diff_pp', 'relative_change_pct']])}

### Brands

{_df_md(brand_comp[['segment_key', 'parent_group', 'baseline_delivered_items', 'baseline_return_rate_pct', 'post_delivered_items', 'post_return_rate_pct', 'diff_pp', 'relative_change_pct']])}

### Business Types

{_df_md(btype_comp[['segment_key', 'baseline_delivered_items', 'baseline_return_rate_pct', 'post_delivered_items', 'post_return_rate_pct', 'diff_pp', 'relative_change_pct']])}

### Top 10 Sufficient-Sample SKUs by Descriptive Change (pp)

{_df_md(sku_suff_comp[['segment_key', 'parent_group', 'baseline_delivered_items', 'baseline_return_rate_pct', 'post_delivered_items', 'post_return_rate_pct', 'diff_pp', 'relative_change_pct']], max_rows=10)}

---

## SECTION L: Sample-Size Assessment

- **Platform:** `Sufficient Sample` (`{platform['mature_delivered_items']:,}` items)
- **Brands (10):** `{int((brand_df['sample_size_status'] == 'Sufficient Sample').sum())}/10` sufficient (min `{int(brand_df['mature_delivered_items'].min())}`, max `{int(brand_df['mature_delivered_items'].max())}`)
- **Business types (4):** `{int((btype_df['sample_size_status'] == 'Sufficient Sample').sum())}/4` sufficient
- **Categories (7):** `{int((cat_df['sample_size_status'] == 'Sufficient Sample').sum())}/7` sufficient
- **Peer groups (10):** `{int((peer_df['sample_size_status'] == 'Sufficient Sample').sum())}/10` sufficient
- **SKUs (80):** `{int((sku_df['sample_size_status'] == 'Sufficient Sample').sum())}/80` sufficient; **`{len(insuff_sku_df)}`** insufficient (min `{int(sku_df['mature_delivered_items'].min())}`, max `{int(sku_df['mature_delivered_items'].max())}`)
- **Weekly cohorts (`{len(weekly_df)}`):** `{int((weekly_df['sample_size_status'] == 'Sufficient Sample').sum())}/{len(weekly_df)}` sufficient; `{int(weekly_df['is_partial_week'].sum())}` partial boundary weeks

---

## SECTION M: Limitations

1. **Short synthetic history:** 36 calendar days (`2026-09-04` to `2026-10-09`) do not capture multi-seasonality or major festive peaks.
2. **Illustrative sample threshold:** `minimum_sample_size = 30` is a project convention, not a universal statistical standard or actual Myntra threshold.
3. **SKU sparsity:** `{len(insuff_sku_df)}` of `80` SKUs fall below 30 historical mature deliveries and should not be interpreted as statistically reliable standalone baselines.
4. **No statistical significance testing yet:** Descriptive `diff_pp` and `relative_change_pct` values do not imply statistical anomaly verdicts (Phase 08).

---

## SECTION N: Validation Results

{val_md}

### Automated Tests (`tests/test_baseline.py`)

{test_note}
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> int:
    cfg = load_baseline_config()
    meta = load_baseline_metadata()
    obs_days = int(meta["observation_window_days"])
    min_n = int(cfg["minimum_sample_size"])
    exclude_self = bool(cfg["peer_group_exclude_self"])

    df = load_cleaned_data(CLEANED_CSV)
    hist_df, start_ts, end_ts = prepare_historical_cohort(df, cfg, observation_window_days=obs_days)

    platform = calculate_platform_baseline(hist_df, start_ts, end_ts, obs_days, min_sample_size=min_n)
    plat_raw = (
        100.0 * platform["returned_in_window"] / platform["mature_delivered_items"]
        if platform["mature_delivered_items"] > 0
        else None
    )

    brand_df = calculate_brand_baselines(hist_df, plat_raw, min_sample_size=min_n, universe_df=df)
    btype_df = calculate_business_type_baselines(hist_df, plat_raw, min_sample_size=min_n, universe_df=df)
    cat_df = calculate_category_baselines(hist_df, plat_raw, min_sample_size=min_n, universe_df=df)
    sku_df = calculate_sku_baselines(hist_df, plat_raw, min_sample_size=min_n, universe_df=df)
    peer_df = calculate_peer_group_benchmarks(hist_df, min_sample_size=min_n, exclude_self=exclude_self, universe_df=df)
    weekly_df = calculate_weekly_baseline_metrics(hist_df, start_ts, end_ts, min_sample_size=min_n)
    comparisons_df = calculate_baseline_comparisons(df, hist_df, end_ts, obs_days, min_sample_size=min_n)
    metrics_out = _assemble_baseline_metrics(platform, brand_df, btype_df, cat_df, sku_df, peer_df)

    checks = validate_baseline_results(
        df, hist_df, platform, brand_df, btype_df, cat_df, sku_df, peer_df, weekly_df, comparisons_df, min_sample_size=min_n
    )
    failed = [c for c in checks if not c[1]]

    BASELINE_METRICS_CSV.parent.mkdir(parents=True, exist_ok=True)
    metrics_out.to_csv(BASELINE_METRICS_CSV, index=False, encoding="utf-8")
    comparisons_df.to_csv(BASELINE_COMPARISONS_CSV, index=False, encoding="utf-8")
    weekly_df.to_csv(BASELINE_WEEKLY_CSV, index=False, encoding="utf-8")

    # Independent cutoff overlap fact (read-only)
    od_all = pd.to_datetime(df["order_date"])
    dd_all = pd.to_datetime(df["delivered_date"])
    oct10_plus_deliv = dd_all[(od_all >= pd.Timestamp("2026-10-10")) & dd_all.notna()]
    earliest_check = {
        "min_deliv_for_oct10_plus": oct10_plus_deliv.min().strftime("%Y-%m-%d") if not oct10_plus_deliv.empty else "None",
        "overlap_count": int((oct10_plus_deliv <= end_ts).sum()),
    }

    write_baseline_report(
        cfg, meta, platform, brand_df, btype_df, cat_df, sku_df, peer_df,
        weekly_df, comparisons_df, checks, earliest_check,
    )

    print(f"Baseline window: {platform['baseline_start_date']} to {platform['baseline_end_date']} (obs={obs_days}d)")
    print(f"Platform baseline: {platform['baseline_return_rate_pct']}% ({platform['returned_in_window']}/{platform['mature_delivered_items']})")
    print(f"Insufficient-sample SKUs (<{min_n}): {int((sku_df['sample_size_status'] == 'Insufficient Sample').sum())}/{len(sku_df)}")
    print(f"Wrote -> {BASELINE_METRICS_CSV} ({len(metrics_out)} rows)")
    print(f"Wrote -> {BASELINE_COMPARISONS_CSV} ({len(comparisons_df)} rows)")
    print(f"Wrote -> {BASELINE_WEEKLY_CSV} ({len(weekly_df)} rows)")
    print(f"Wrote -> {REPORT_PATH}")
    print(f"Validation checks: {len(checks) - len(failed)}/{len(checks)} PASS")
    if failed:
        print(f"FAILED CHECKS: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
