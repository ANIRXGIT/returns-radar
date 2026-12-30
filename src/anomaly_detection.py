"""Generic, configurable multi-dimensional anomaly detection engine (Phase 08).

Discovers statistically and practically meaningful return-rate increases purely
from historical benchmarks and cohort data. Contains zero hardcoded entity names
or scenario identities.

Methods implemented:
1. Threshold-based deviation vs historical benchmark (percentage points)
2. Two-proportion pooled Z-test with normal approximation (pure math.erfc)
3. Weighted 7-day rolling cohort return rate (by delivered_date)
4. Period-over-period comparable window comparison (14-day windows)

All data is synthetic and anonymised; does not represent actual Myntra data.
"""

from __future__ import annotations

import json
import math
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
    STANDARD_RETURN_REASONS,
    calculate_percentage_point_change,
    calculate_relative_change_pct,
    load_cleaned_data,
    load_metadata,
)

ANOMALY_CONFIG_PATH = PROJECT_ROOT / "config" / "anomaly_config.json"
BASELINE_CONFIG_PATH = PROJECT_ROOT / "config" / "baseline_config.json"
BASELINE_METRICS_CSV = PROJECT_ROOT / "data" / "processed" / "baseline_metrics.csv"

DETECTIONS_CSV = PROJECT_ROOT / "data" / "processed" / "anomaly_detections.csv"
SIGNALS_CSV = PROJECT_ROOT / "data" / "processed" / "anomaly_signals.csv"
ROLLING_CSV = PROJECT_ROOT / "data" / "processed" / "rolling_anomaly_metrics.csv"

SEGMENT_DIMENSIONS: list[tuple[str, list[str]]] = [
    ("brand", ["brand"]),
    ("sku", ["sku"]),
    ("brand_sku", ["brand", "sku"]),
    ("warehouse", ["warehouse_id"]),
    ("brand_warehouse", ["brand", "warehouse_id"]),
    ("city", ["city"]),
    ("brand_city", ["brand", "city"]),
    ("pincode", ["pincode"]),
    ("brand_pincode", ["brand", "pincode"]),
    ("category", ["category"]),
    ("business_type", ["business_type"]),
]


# ---------------------------------------------------------------------------
# 1–3. Configuration, Baselines & Monitoring Data Preparation
# ---------------------------------------------------------------------------

def load_anomaly_config(config_path: Path = ANOMALY_CONFIG_PATH) -> dict[str, Any]:
    """Load configurable anomaly-detection thresholds from JSON."""
    if not config_path.exists():
        raise FileNotFoundError(f"Anomaly config not found: {config_path}")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    for key in (
        "minimum_current_sample_size",
        "minimum_baseline_sample_size",
        "threshold_method",
        "z_score_method",
        "classification",
        "rolling_average",
        "period_comparison",
        "benchmark_method",
        "return_observation_window_days",
        "baseline_source",
    ):
        if key not in cfg:
            raise ValueError(f"Anomaly config missing required key: {key}")
    return cfg


def load_historical_baselines(
    baseline_csv: Path = BASELINE_METRICS_CSV,
    baseline_config_path: Path = BASELINE_CONFIG_PATH,
) -> dict[str, Any]:
    """Load Phase 07 historical baseline outputs and reference dates (read-only)."""
    if not baseline_csv.exists():
        raise FileNotFoundError(f"Baseline metrics CSV not found: {baseline_csv}")
    bm = pd.read_csv(baseline_csv)
    b_cfg = json.loads(baseline_config_path.read_text(encoding="utf-8")) if baseline_config_path.exists() else {}

    plat = bm[bm["dimension"] == "platform"].iloc[0]
    lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for _, row in bm.iterrows():
        key = (str(row["dimension"]), str(row["segment_key"]))
        lookup[key] = {
            "dimension": str(row["dimension"]),
            "segment_key": str(row["segment_key"]),
            "parent_group": "" if pd.isna(row["parent_group"]) else str(row["parent_group"]),
            "n0": int(row["mature_delivered_items"]),
            "x0": int(row["returned_in_window"]),
            "rate0_pct": None if pd.isna(row["baseline_return_rate_pct"]) else float(row["baseline_return_rate_pct"]),
        }

    return {
        "frame": bm,
        "lookup": lookup,
        "baseline_start_date": str(plat["baseline_start_date"]),
        "baseline_end_date": str(b_cfg.get("baseline_end_date", plat["baseline_end_date"])),
        "platform_n0": int(plat["mature_delivered_items"]),
        "platform_x0": int(plat["returned_in_window"]),
        "platform_rate0_pct": float(plat["baseline_return_rate_pct"]),
    }


def _annotate_cohort_flags(df: pd.DataFrame, observation_window_days: int) -> pd.DataFrame:
    """Attach eligible/mature/in-window return flags on a copy (non-mutating)."""
    work = df.copy()
    elig_raw = work["is_eligible_delivered"]
    if elig_raw.dtype == bool:
        work["_is_eligible"] = elig_raw
    else:
        work["_is_eligible"] = pd.to_numeric(elig_raw, errors="coerce").fillna(0).astype(int) == 1

    deliv_ts = pd.to_datetime(work["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    work["_delivered_ts"] = deliv_ts
    work["_ret_init_ts"] = ret_ts

    work["_is_mature_valid"] = (
        work["_is_eligible"]
        & (work["cohort_maturity_status"] == "Mature")
        & deliv_ts.notna()
    )
    window_end = deliv_ts + pd.Timedelta(days=int(observation_window_days))
    work["_is_ret_in_window"] = work["_is_mature_valid"] & ret_ts.notna() & (ret_ts <= window_end)
    work["_is_comp_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Returned")
    work["_is_open_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Return Initiated")
    return work


def prepare_current_monitoring_data(
    df: pd.DataFrame,
    baseline_start_date: str,
    baseline_end_date: str,
    observation_window_days: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split mature eligible delivered cohorts into (historical_df, current_monitoring_df)."""
    work = _annotate_cohort_flags(df, observation_window_days=observation_window_days)
    start_ts = pd.Timestamp(baseline_start_date)
    end_ts = pd.Timestamp(baseline_end_date)

    mature = work[work["_is_mature_valid"]].copy()
    hist_df = mature[(mature["_delivered_ts"] >= start_ts) & (mature["_delivered_ts"] <= end_ts)].copy().reset_index(drop=True)
    curr_df = mature[mature["_delivered_ts"] > end_ts].copy().reset_index(drop=True)
    return hist_df, curr_df


# ---------------------------------------------------------------------------
# 4–7. Core Statistical Utilities (pure math — no SciPy)
# ---------------------------------------------------------------------------

def calculate_rate_difference(current_rate_pct: float | None, baseline_rate_pct: float | None) -> float | None:
    """Return difference in percentage points (current - baseline)."""
    return calculate_percentage_point_change(baseline_rate_pct, current_rate_pct, decimals=2)


def calculate_two_proportion_z_score(
    x0: int,
    n0: int,
    x1: int,
    n1: int,
) -> float | None:
    """Pooled two-proportion Z-score comparing current (x1/n1) vs historical (x0/n0)."""
    if n0 <= 0 or n1 <= 0 or x0 < 0 or x1 < 0 or x0 > n0 or x1 > n1:
        return None
    p0 = x0 / n0
    p1 = x1 / n1
    p_pool = (x0 + x1) / (n0 + n1)
    se_sq = p_pool * (1.0 - p_pool) * (1.0 / n0 + 1.0 / n1)
    if se_sq <= 0.0:
        return None
    return (p1 - p0) / math.sqrt(se_sq)


def calculate_p_value(z_score: float | None) -> float | None:
    """Two-sided normal-approximation p-value using math.erfc."""
    if z_score is None or math.isnan(z_score) or math.isinf(z_score):
        return None
    return float(math.erfc(abs(z_score) / math.sqrt(2.0)))


def _reason_breakdown(sub_df: pd.DataFrame) -> dict[str, Any]:
    """Compute counts and percentage distribution across the 6 standard return reasons."""
    ret = sub_df[sub_df["_is_ret_in_window"]]
    total_ret = int(len(ret))
    counts = ret["return_reason"].value_counts().to_dict() if total_ret > 0 else {}
    out: dict[str, Any] = {}
    top_reason = ""
    top_count = 0
    top_pct = 0.0
    for r in STANDARD_RETURN_REASONS:
        cnt = int(counts.get(r, 0))
        pct = round(100.0 * cnt / total_ret, 2) if total_ret > 0 else 0.0
        slug = r.lower().replace("/", "_").replace(" ", "_")
        out[f"reason_cnt_{slug}"] = cnt
        out[f"reason_pct_{slug}"] = pct
        if cnt > top_count or (cnt == top_count and cnt > 0 and r < top_reason):
            top_reason = r
            top_count = cnt
            top_pct = pct
    out["top_observed_return_reason"] = top_reason if top_count > 0 else "None"
    out["top_observed_reason_share_pct"] = top_pct if top_count > 0 else None
    return out


def _select_benchmark(
    dimension: str,
    key_tuple: tuple[str, ...],
    key_cols: list[str],
    baseline_lookup: dict[tuple[str, str], dict[str, Any]],
    hist_extra: dict[str, dict[str, tuple[int, int]]],
    pincode_to_city: dict[str, str],
    min_baseline_n: int,
) -> tuple[str, str, int, int]:
    """Select the appropriate documented historical benchmark (dim, key, n0, x0)."""
    if dimension in ("brand", "sku", "category", "business_type"):
        hit = baseline_lookup.get((dimension, key_tuple[0]))
        if hit is not None:
            return f"{dimension}_historical", hit["segment_key"], hit["n0"], hit["x0"]
        return f"{dimension}_historical", key_tuple[0], 0, 0

    if dimension == "brand_sku":
        sku_val = key_tuple[1]
        hit = baseline_lookup.get(("sku", sku_val))
        if hit is not None:
            return "sku_historical", hit["segment_key"], hit["n0"], hit["x0"]
        return "sku_historical", sku_val, 0, 0

    if dimension in ("warehouse", "brand_warehouse"):
        wh_val = key_tuple[key_cols.index("warehouse_id")]
        n0, x0 = hist_extra["warehouse"].get(wh_val, (0, 0))
        return "warehouse_historical", wh_val, n0, x0

    if dimension in ("city", "brand_city"):
        city_val = key_tuple[key_cols.index("city")]
        n0, x0 = hist_extra["city"].get(city_val, (0, 0))
        return "city_historical", city_val, n0, x0

    if dimension == "pincode":
        pin_val = key_tuple[0]
        n0, x0 = hist_extra["pincode"].get(pin_val, (0, 0))
        if n0 >= min_baseline_n:
            return "pincode_historical", pin_val, n0, x0
        city_val = pincode_to_city.get(pin_val, "")
        cn0, cx0 = hist_extra["city"].get(city_val, (0, 0))
        return "city_historical_fallback", city_val, cn0, cx0

    if dimension == "brand_pincode":
        pin_val = key_tuple[1]
        n0, x0 = hist_extra["pincode"].get(pin_val, (0, 0))
        if n0 >= min_baseline_n:
            return "pincode_historical", pin_val, n0, x0
        city_val = pincode_to_city.get(pin_val, "")
        cn0, cx0 = hist_extra["city"].get(city_val, (0, 0))
        return "city_historical_fallback", city_val, cn0, cx0

    raise ValueError(f"Unsupported dimension: {dimension}")


def _build_hist_extra(hist_df: pd.DataFrame) -> dict[str, dict[str, tuple[int, int]]]:
    out: dict[str, dict[str, tuple[int, int]]] = {}
    for col, name in [("warehouse_id", "warehouse"), ("city", "city"), ("pincode", "pincode")]:
        if hist_df.empty:
            out[name] = {}
            continue
        grp = hist_df.groupby(col).agg(n0=("order_item_id", "count"), x0=("_is_ret_in_window", "sum"))
        out[name] = {str(k): (int(r["n0"]), int(r["x0"])) for k, r in grp.iterrows()}
    return out


def calculate_segment_metrics(
    hist_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    baseline_lookup: dict[tuple[str, str], dict[str, Any]],
    config: dict[str, Any],
    dimensions: list[tuple[str, list[str]]] | None = None,
) -> pd.DataFrame:
    """Compute historical vs current metrics, Z-scores, p-values, and reason patterns."""
    dims = dimensions if dimensions is not None else SEGMENT_DIMENSIONS
    min_n0 = int(config["minimum_baseline_sample_size"])
    min_n1 = int(config["minimum_current_sample_size"])

    hist_extra = _build_hist_extra(hist_df)
    pin_city_src = pd.concat([hist_df[["pincode", "city"]], curr_df[["pincode", "city"]]], ignore_index=True).drop_duplicates()
    pincode_to_city = {str(r["pincode"]): str(r["city"]) for _, r in pin_city_src.iterrows()}

    rows: list[dict[str, Any]] = []
    for dim_name, key_cols in dims:
        if curr_df.empty:
            continue
        grouped = curr_df.groupby(key_cols, as_index=False)
        for keys, grp in grouped:
            key_tuple = (str(keys),) if not isinstance(keys, tuple) else tuple(str(k) for k in keys)
            seg_id = " | ".join(key_tuple)

            n1 = int(len(grp))
            x1 = int(grp["_is_ret_in_window"].sum())
            comp1 = int(grp["_is_comp_in_window"].sum())
            open1 = int(grp["_is_open_in_window"].sum())

            bench_dim, bench_key, n0, x0 = _select_benchmark(
                dim_name, key_tuple, key_cols, baseline_lookup, hist_extra, pincode_to_city, min_n0
            )

            rate0_raw = (100.0 * x0 / n0) if n0 > 0 else None
            rate1_raw = (100.0 * x1 / n1) if n1 > 0 else None
            rate0 = round(rate0_raw, 2) if rate0_raw is not None else None
            rate1 = round(rate1_raw, 2) if rate1_raw is not None else None
            diff_pp = calculate_rate_difference(rate1_raw, rate0_raw)
            rel_pct = calculate_relative_change_pct(rate0_raw, rate1_raw, decimals=2)

            if n0 < min_n0 or n1 < min_n1:
                sample_status = "Not Evaluated"
                z_val = None
                p_val = None
            else:
                sample_status = "Evaluated"
                z_raw = calculate_two_proportion_z_score(x0, n0, x1, n1)
                z_val = round(z_raw, 4) if z_raw is not None else None
                p_raw = calculate_p_value(z_raw)
                p_val = round(p_raw, 6) if p_raw is not None else None

            row: dict[str, Any] = {
                "dimension": dim_name,
                "segment_id": seg_id,
                "brand": key_tuple[key_cols.index("brand")] if "brand" in key_cols else "",
                "sku": key_tuple[key_cols.index("sku")] if "sku" in key_cols else "",
                "warehouse_id": key_tuple[key_cols.index("warehouse_id")] if "warehouse_id" in key_cols else "",
                "city": key_tuple[key_cols.index("city")] if "city" in key_cols else "",
                "pincode": key_tuple[key_cols.index("pincode")] if "pincode" in key_cols else "",
                "category": key_tuple[key_cols.index("category")] if "category" in key_cols else "",
                "business_type": key_tuple[key_cols.index("business_type")] if "business_type" in key_cols else "",
                "benchmark_dimension": bench_dim,
                "benchmark_key": bench_key,
                "hist_delivered_n0": n0,
                "hist_returned_x0": x0,
                "hist_return_rate_pct": rate0,
                "curr_delivered_n1": n1,
                "curr_returned_x1": x1,
                "curr_completed_returns": comp1,
                "curr_open_returns": open1,
                "curr_return_rate_pct": rate1,
                "diff_pp": diff_pp,
                "relative_change_pct": rel_pct,
                "z_score": z_val,
                "p_value": p_val,
                "sample_size_status": sample_status,
            }
            row.update(_reason_breakdown(grp))
            rows.append(row)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 8–12. Four Detection Methods
# ---------------------------------------------------------------------------

def detect_threshold_anomalies(segment_df: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """Method 1: Flag evaluated segments exceeding benchmark by >= configured pp."""
    min_diff = float(config["threshold_method"]["minimum_rate_difference_pp"])
    signals: list[dict[str, Any]] = []
    for _, r in segment_df.iterrows():
        if r["sample_size_status"] != "Evaluated" or pd.isna(r["diff_pp"]):
            continue
        if float(r["diff_pp"]) >= min_diff:
            signals.append({
                "method": "threshold",
                "dimension": r["dimension"],
                "segment_id": r["segment_id"],
                "benchmark_dimension": r["benchmark_dimension"],
                "benchmark_key": r["benchmark_key"],
                "baseline_rate_pct": r["hist_return_rate_pct"],
                "observed_rate_pct": r["curr_return_rate_pct"],
                "diff_pp": r["diff_pp"],
                "relative_change_pct": r["relative_change_pct"],
                "z_score": r["z_score"],
                "p_value": r["p_value"],
                "baseline_n": r["hist_delivered_n0"],
                "current_n": r["curr_delivered_n1"],
                "signal_detail": f"diff_pp {r['diff_pp']:.2f} >= {min_diff:.2f} pp threshold",
            })
    return pd.DataFrame(signals)


def detect_statistical_anomalies(segment_df: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """Method 2: Flag evaluated segments with positive two-proportion Z-score >= watchlist."""
    z_watch = float(config["z_score_method"]["watchlist"])
    signals: list[dict[str, Any]] = []
    for _, r in segment_df.iterrows():
        if r["sample_size_status"] != "Evaluated" or pd.isna(r["z_score"]):
            continue
        if float(r["z_score"]) >= z_watch:
            signals.append({
                "method": "z_score",
                "dimension": r["dimension"],
                "segment_id": r["segment_id"],
                "benchmark_dimension": r["benchmark_dimension"],
                "benchmark_key": r["benchmark_key"],
                "baseline_rate_pct": r["hist_return_rate_pct"],
                "observed_rate_pct": r["curr_return_rate_pct"],
                "diff_pp": r["diff_pp"],
                "relative_change_pct": r["relative_change_pct"],
                "z_score": r["z_score"],
                "p_value": r["p_value"],
                "baseline_n": r["hist_delivered_n0"],
                "current_n": r["curr_delivered_n1"],
                "signal_detail": f"z_score {r['z_score']:.2f} >= {z_watch:.2f} (p={r['p_value']:.6f})",
            })
    return pd.DataFrame(signals)


def calculate_rolling_return_rates(
    mature_df: pd.DataFrame,
    baseline_end_date: str,
    platform_n0: int,
    platform_x0: int,
    config: dict[str, Any],
) -> pd.DataFrame:
    """Method 3 helper: Weighted 7-day rolling cohort return rate by delivered_date."""
    win = int(config["rolling_average"]["window_days"])
    min_n = int(config["rolling_average"]["minimum_window_sample"])
    if mature_df.empty:
        return pd.DataFrame()

    daily = mature_df.groupby("_delivered_ts", as_index=True).agg(
        delivered_items=("order_item_id", "count"),
        returned_in_window=("_is_ret_in_window", "sum"),
        completed_returns_in_window=("_is_comp_in_window", "sum"),
        open_returns_in_window=("_is_open_in_window", "sum"),
    ).sort_index()

    full_idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(full_idx, fill_value=0)
    daily.index.name = "delivered_date"

    roll_n = daily["delivered_items"].rolling(win, min_periods=1).sum().astype(int)
    roll_x = daily["returned_in_window"].rolling(win, min_periods=1).sum().astype(int)
    roll_comp = daily["completed_returns_in_window"].rolling(win, min_periods=1).sum().astype(int)
    roll_open = daily["open_returns_in_window"].rolling(win, min_periods=1).sum().astype(int)

    plat_raw = (100.0 * platform_x0 / platform_n0) if platform_n0 > 0 else None
    end_ts = pd.Timestamp(baseline_end_date)

    rows: list[dict[str, Any]] = []
    for dt in full_idx:
        n1 = int(roll_n.loc[dt])
        x1 = int(roll_x.loc[dt])
        period = "historical" if dt <= end_ts else "monitoring"
        if n1 >= min_n:
            r1_raw = 100.0 * x1 / n1
            r1 = round(r1_raw, 2)
            diff_pp = calculate_rate_difference(r1_raw, plat_raw)
            z_raw = calculate_two_proportion_z_score(platform_x0, platform_n0, x1, n1)
            z_val = round(z_raw, 4) if z_raw is not None else None
            p_val = round(calculate_p_value(z_raw), 6) if z_raw is not None else None
            status = "Evaluated"
        else:
            r1, diff_pp, z_val, p_val = None, None, None, None
            status = "Not Evaluated"

        is_elevated = (
            period == "monitoring"
            and status == "Evaluated"
            and diff_pp is not None
            and z_val is not None
            and diff_pp >= float(config["threshold_method"]["minimum_rate_difference_pp"])
            and z_val >= float(config["z_score_method"]["watchlist"])
        )
        rows.append({
            "delivered_date": dt.strftime("%Y-%m-%d"),
            "period": period,
            "daily_delivered_items": int(daily.loc[dt, "delivered_items"]),
            "daily_returned_in_window": int(daily.loc[dt, "returned_in_window"]),
            "rolling_window_days": win,
            "rolling_delivered_items": n1,
            "rolling_returned_in_window": x1,
            "rolling_completed_returns": int(roll_comp.loc[dt]),
            "rolling_open_returns": int(roll_open.loc[dt]),
            "platform_baseline_pct": round(plat_raw, 2) if plat_raw is not None else None,
            "rolling_return_rate_pct": r1,
            "diff_vs_baseline_pp": diff_pp,
            "z_score": z_val,
            "p_value": p_val,
            "sample_size_status": status,
            "is_rolling_flag": bool(is_elevated),
        })
    return pd.DataFrame(rows)


def detect_rolling_anomalies(rolling_df: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """Method 3: Extract flagged monitoring-period rolling 7-day windows."""
    if rolling_df.empty:
        return pd.DataFrame()
    min_diff = float(config["threshold_method"]["minimum_rate_difference_pp"])
    z_watch = float(config["z_score_method"]["watchlist"])
    flagged = rolling_df[rolling_df["is_rolling_flag"]]
    signals: list[dict[str, Any]] = []
    for _, r in flagged.iterrows():
        signals.append({
            "method": "rolling_7d",
            "dimension": "platform_rolling_7d",
            "segment_id": f"ALL_PLATFORM | {r['delivered_date']}",
            "benchmark_dimension": "platform_historical",
            "benchmark_key": "ALL_PLATFORM",
            "baseline_rate_pct": r["platform_baseline_pct"],
            "observed_rate_pct": r["rolling_return_rate_pct"],
            "diff_pp": r["diff_vs_baseline_pp"],
            "relative_change_pct": calculate_relative_change_pct(r["platform_baseline_pct"], r["rolling_return_rate_pct"]),
            "z_score": r["z_score"],
            "p_value": r["p_value"],
            "baseline_n": None,
            "current_n": int(r["rolling_delivered_items"]),
            "signal_detail": f"7d rolling diff {r['diff_vs_baseline_pp']:.2f} pp >= {min_diff:.2f} & z {r['z_score']:.2f} >= {z_watch:.2f}",
        })
    return pd.DataFrame(signals)


def detect_period_change_anomalies(
    mature_df: pd.DataFrame,
    config: dict[str, Any],
    dimensions: list[tuple[str, list[str]]] | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Method 4: Compare latest 14-day delivered cohort vs immediately preceding 14 days."""
    pc = config["period_comparison"]
    win = int(pc["comparison_window_days"])
    min_n = int(pc["minimum_sample_size"])
    min_pp = float(pc["minimum_rate_increase_pp"])
    min_rel = float(pc["minimum_relative_increase_pct"])

    if mature_df.empty:
        return pd.DataFrame(), {}

    max_dt = mature_df["_delivered_ts"].max()
    curr_start = max_dt - pd.Timedelta(days=win - 1)
    prev_end = curr_start - pd.Timedelta(days=1)
    prev_start = prev_end - pd.Timedelta(days=win - 1)

    window_info = {
        "curr_start": curr_start.strftime("%Y-%m-%d"),
        "curr_end": max_dt.strftime("%Y-%m-%d"),
        "prev_start": prev_start.strftime("%Y-%m-%d"),
        "prev_end": prev_end.strftime("%Y-%m-%d"),
    }

    curr_w = mature_df[(mature_df["_delivered_ts"] >= curr_start) & (mature_df["_delivered_ts"] <= max_dt)]
    prev_w = mature_df[(mature_df["_delivered_ts"] >= prev_start) & (mature_df["_delivered_ts"] <= prev_end)]

    check_dims: list[tuple[str, list[str] | None]] = [("platform", None)]
    for d_name, k_cols in (dimensions if dimensions is not None else SEGMENT_DIMENSIONS):
        check_dims.append((d_name, k_cols))

    signals: list[dict[str, Any]] = []
    for dim_name, key_cols in check_dims:
        if key_cols is None:
            pairs = [(("ALL_PLATFORM",), prev_w, curr_w)]
        else:
            prev_groups = {((str(k),) if not isinstance(k, tuple) else tuple(str(x) for x in k)): g for k, g in prev_w.groupby(key_cols)}
            curr_groups = {((str(k),) if not isinstance(k, tuple) else tuple(str(x) for x in k)): g for k, g in curr_w.groupby(key_cols)}
            all_keys = sorted(set(prev_groups.keys()).union(set(curr_groups.keys())))
            pairs = [(k, prev_groups.get(k, prev_w.iloc[0:0]), curr_groups.get(k, curr_w.iloc[0:0])) for k in all_keys]

        for key_tuple, p_sub, c_sub in pairs:
            n0, x0 = int(len(p_sub)), int(p_sub["_is_ret_in_window"].sum()) if len(p_sub) > 0 else 0
            n1, x1 = int(len(c_sub)), int(c_sub["_is_ret_in_window"].sum()) if len(c_sub) > 0 else 0
            if n0 < min_n or n1 < min_n:
                continue
            p_raw = 100.0 * x0 / n0
            c_raw = 100.0 * x1 / n1
            diff_pp = calculate_rate_difference(c_raw, p_raw)
            rel_pct = calculate_relative_change_pct(p_raw, c_raw, decimals=2)
            if diff_pp is not None and rel_pct is not None and diff_pp >= min_pp and rel_pct >= min_rel:
                z_raw = calculate_two_proportion_z_score(x0, n0, x1, n1)
                signals.append({
                    "method": "period_change_14d",
                    "dimension": dim_name,
                    "segment_id": " | ".join(key_tuple),
                    "benchmark_dimension": f"previous_{win}d_cohort",
                    "benchmark_key": f"{window_info['prev_start']}..{window_info['prev_end']}",
                    "baseline_rate_pct": round(p_raw, 2),
                    "observed_rate_pct": round(c_raw, 2),
                    "diff_pp": diff_pp,
                    "relative_change_pct": rel_pct,
                    "z_score": round(z_raw, 4) if z_raw is not None else None,
                    "p_value": round(calculate_p_value(z_raw), 6) if z_raw is not None else None,
                    "baseline_n": n0,
                    "current_n": n1,
                    "signal_detail": f"14d change +{diff_pp:.2f} pp (>= {min_pp:.2f}) & +{rel_pct:.2f}% (>= {min_rel:.1f}%)",
                })
    return pd.DataFrame(signals), window_info


# ---------------------------------------------------------------------------
# 13–15. Priority Classification, Aggregation & Plain-Language Explanations
# ---------------------------------------------------------------------------

def calculate_anomaly_priority(row: pd.Series | dict[str, Any], config: dict[str, Any]) -> str:
    """Apply highest-to-lowest priority rules; never label insufficient data Normal."""
    min_n0 = int(config["minimum_baseline_sample_size"])
    cls = config["classification"]
    z_cfg = config["z_score_method"]

    n0 = int(row["hist_delivered_n0"])
    n1 = int(row["curr_delivered_n1"])
    diff_pp = row["diff_pp"]
    z_score = row["z_score"]

    if n0 < min_n0 or n1 < int(config["minimum_current_sample_size"]) or diff_pp is None or pd.isna(diff_pp):
        return "Not Evaluated"

    d_val = float(diff_pp)
    z_val = float(z_score) if (z_score is not None and not pd.isna(z_score)) else None

    if z_val is not None:
        if d_val >= float(cls["critical_difference_pp"]) and z_val >= float(z_cfg["critical"]) and n1 >= int(cls["critical_minimum_sample"]):
            return "Critical"
        if d_val >= float(cls["high_priority_difference_pp"]) and z_val >= float(z_cfg["high_priority"]) and n1 >= int(cls["high_priority_minimum_sample"]):
            return "High Priority"
        if d_val >= float(cls["watchlist_difference_pp"]) and z_val >= float(z_cfg["watchlist"]) and n1 >= int(cls["watchlist_minimum_sample"]):
            return "Watchlist"
    return "Normal"


def generate_anomaly_explanations(df: pd.DataFrame) -> pd.Series:
    """Create plain-business-language explanation for every segment row."""
    explanations: list[str] = []
    for _, r in df.iterrows():
        pri = r["priority"]
        if pri == "Not Evaluated":
            explanations.append(
                f"Not evaluated due to insufficient sample size (historical n={r['hist_delivered_n0']}, current n={r['curr_delivered_n1']})."
            )
            continue
        methods = r["methods_triggered"] if r["methods_triggered"] else "none"
        top_r = r["top_observed_return_reason"]
        top_sh = r["top_observed_reason_share_pct"]
        reason_txt = (
            f"Top observed reason: {top_r} ({top_sh:.1f}% of current returns; pattern only, not confirmed cause)."
            if top_r != "None" and pd.notna(top_sh)
            else "No returned items in current window."
        )
        explanations.append(
            f"{pri}: {r['dimension']} '{r['segment_id']}' moved from {r['hist_return_rate_pct']:.2f}% "
            f"(benchmark {r['benchmark_dimension']}='{r['benchmark_key']}', n={r['hist_delivered_n0']}) "
            f"to {r['curr_return_rate_pct']:.2f}% (n={r['curr_delivered_n1']}), diff={r['diff_pp']:+.2f} pp, "
            f"z={r['z_score'] if pd.notna(r['z_score']) else 'N/A'}. Methods: {methods}. {reason_txt}"
        )
    return pd.Series(explanations, index=df.index)


def aggregate_detection_signals(
    segment_df: pd.DataFrame,
    signals_df: pd.DataFrame,
    config: dict[str, Any],
) -> pd.DataFrame:
    """Consolidate method-level signals into one auditable row per segment."""
    out = segment_df.copy()
    method_map: dict[tuple[str, str], list[str]] = {}
    if not signals_df.empty:
        for _, s in signals_df.iterrows():
            key = (str(s["dimension"]), str(s["segment_id"]))
            method_map.setdefault(key, [])
            m_name = str(s["method"])
            if m_name not in method_map[key]:
                method_map[key].append(m_name)

    methods_list = [
        ", ".join(sorted(method_map.get((str(r["dimension"]), str(r["segment_id"])), [])))
        for _, r in out.iterrows()
    ]
    out["methods_triggered"] = methods_list
    out["method_count"] = [len(m.split(", ")) if m else 0 for m in methods_list]
    out["priority"] = [calculate_anomaly_priority(r, config) for _, r in out.iterrows()]
    out["is_anomaly_flagged"] = out["priority"].isin(["Critical", "High Priority", "Watchlist"])

    # Assign stable deterministic Anomaly IDs sorted by severity -> diff -> z_score
    sev_order = {"Critical": 0, "High Priority": 1, "Watchlist": 2, "Normal": 3, "Not Evaluated": 4}
    out["_sev"] = out["priority"].map(sev_order)
    out = out.sort_values(
        ["_sev", "diff_pp", "z_score", "dimension", "segment_id"],
        ascending=[True, False, False, True, True],
        na_position="last",
    ).reset_index(drop=True)
    out = out.drop(columns=["_sev"])

    anomaly_ids: list[str] = []
    seq = 1
    for _, r in out.iterrows():
        if r["is_anomaly_flagged"]:
            anomaly_ids.append(f"ANOM-{seq:04d}")
            seq += 1
        else:
            anomaly_ids.append("")
    out.insert(0, "anomaly_id", anomaly_ids)
    out["explanation"] = generate_anomaly_explanations(out)
    return out


# ---------------------------------------------------------------------------
# 16. Validation
# ---------------------------------------------------------------------------

def validate_detection_results(
    detections_df: pd.DataFrame,
    signals_df: pd.DataFrame,
    rolling_df: pd.DataFrame,
    config: dict[str, Any],
) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(lbl: str, ok: bool, det: str) -> None:
        checks.append((lbl, ok, det))

    valid_priorities = {"Critical", "High Priority", "Watchlist", "Normal", "Not Evaluated"}
    add("All priorities valid", set(detections_df["priority"].unique()).issubset(valid_priorities),
        str(detections_df["priority"].value_counts().to_dict()))

    min_n0 = int(config["minimum_baseline_sample_size"])
    min_n1 = int(config["minimum_current_sample_size"])
    bad_ne = int((
        ((detections_df["hist_delivered_n0"] < min_n0) | (detections_df["curr_delivered_n1"] < min_n1))
        & (detections_df["priority"] != "Not Evaluated")
    ).sum())
    add("Insufficient samples never marked Normal/flagged", bad_ne == 0, f"violations={bad_ne}")

    flagged = detections_df[detections_df["is_anomaly_flagged"]]
    dup_ids = int(flagged["anomaly_id"].duplicated().sum()) if not flagged.empty else 0
    add("Unique anomaly_id for all flagged segments", dup_ids == 0, f"flagged={len(flagged)}, dups={dup_ids}")

    # Verify all 11 dimensions present
    expected_dims = {d for d, _ in SEGMENT_DIMENSIONS}
    present_dims = set(detections_df["dimension"].unique())
    add("All 11 detection dimensions evaluated", expected_dims == present_dims, f"dims={len(present_dims)}/11")

    add("Rolling 7d metrics computed with sample flags", not rolling_df.empty and "is_rolling_flag" in rolling_df.columns,
        f"days={len(rolling_df)}, flagged_days={int(rolling_df['is_rolling_flag'].sum())}")

    add("Method-level signals recorded for auditability", "method" in signals_df.columns and not signals_df.empty,
        f"total_signals={len(signals_df)}")

    # Check completed + open returns == curr_returned_x1
    bad_sum = int((detections_df["curr_completed_returns"] + detections_df["curr_open_returns"] != detections_df["curr_returned_x1"]).sum())
    add("Completed + open returns equal current returned_x1", bad_sum == 0, f"violations={bad_sum}")

    return checks


# ---------------------------------------------------------------------------
# End-to-End Pipeline Runner
# ---------------------------------------------------------------------------

def run_detection_pipeline(
    df: pd.DataFrame | None = None,
    config_path: Path = ANOMALY_CONFIG_PATH,
    baseline_csv: Path = BASELINE_METRICS_CSV,
    db_path: Path = DB_PATH,
    save_outputs: bool = True,
) -> dict[str, Any]:
    config = load_anomaly_config(config_path)
    meta = load_metadata(db_path=db_path)
    obs_days = int(meta["observation_window_days"])
    baselines = load_historical_baselines(baseline_csv=baseline_csv)

    raw_df = load_cleaned_data(CLEANED_CSV) if df is None else df
    hist_df, curr_df = prepare_current_monitoring_data(
        raw_df, baselines["baseline_start_date"], baselines["baseline_end_date"], obs_days
    )
    mature_all = pd.concat([hist_df, curr_df], ignore_index=True)

    segment_df = calculate_segment_metrics(hist_df, curr_df, baselines["lookup"], config)
    sig_thresh = detect_threshold_anomalies(segment_df, config)
    sig_z = detect_statistical_anomalies(segment_df, config)
    rolling_df = calculate_rolling_return_rates(
        mature_all, baselines["baseline_end_date"], baselines["platform_n0"], baselines["platform_x0"], config
    )
    sig_roll = detect_rolling_anomalies(rolling_df, config)
    sig_period, period_windows = detect_period_change_anomalies(mature_all, config)

    signal_parts = [p for p in (sig_thresh, sig_z, sig_roll, sig_period) if not p.empty]
    signals_df = pd.concat(signal_parts, ignore_index=True) if signal_parts else pd.DataFrame(columns=[
        "method", "dimension", "segment_id", "benchmark_dimension", "benchmark_key",
        "baseline_rate_pct", "observed_rate_pct", "diff_pp", "relative_change_pct",
        "z_score", "p_value", "baseline_n", "current_n", "signal_detail",
    ])

    detections_df = aggregate_detection_signals(segment_df, signals_df, config)
    checks = validate_detection_results(detections_df, signals_df, rolling_df, config)

    if save_outputs:
        DETECTIONS_CSV.parent.mkdir(parents=True, exist_ok=True)
        detections_df.to_csv(DETECTIONS_CSV, index=False, encoding="utf-8")
        signals_df.to_csv(SIGNALS_CSV, index=False, encoding="utf-8")
        rolling_df.to_csv(ROLLING_CSV, index=False, encoding="utf-8")

    return {
        "config": config,
        "meta": meta,
        "baselines": baselines,
        "period_windows": period_windows,
        "detections": detections_df,
        "signals": signals_df,
        "rolling": rolling_df,
        "checks": checks,
    }


def main() -> int:
    res = run_detection_pipeline(save_outputs=True)
    det = res["detections"]
    sig = res["signals"]
    rol = res["rolling"]
    checks = res["checks"]
    failed = [c for c in checks if not c[1]]

    print("=== ANOMALY DETECTION SUMMARY ===")
    print(f"Baseline: {res['baselines']['baseline_start_date']} to {res['baselines']['baseline_end_date']} "
          f"({res['baselines']['platform_rate0_pct']:.2f}%, n={res['baselines']['platform_n0']})")
    print(f"14d period windows: prev={res['period_windows'].get('prev_start')}..{res['period_windows'].get('prev_end')} "
          f"vs curr={res['period_windows'].get('curr_start')}..{res['period_windows'].get('curr_end')}")
    print(f"Total evaluated/tracked segments: {len(det)}")
    print("Priority breakdown:", det["priority"].value_counts().to_dict())
    print("Signals by method:", sig["method"].value_counts().to_dict() if not sig.empty else {})
    print(f"Rolling days: {len(rol)} | flagged monitoring days: {int(rol['is_rolling_flag'].sum())}")
    print(f"Validation checks: {len(checks) - len(failed)}/{len(checks)} PASS")
    if failed:
        print(f"FAILED: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
