"""Generic, evidence-based Root Cause Analysis & Recommendations engine (Phase 09).

Investigates both priority-flagged anomaly records (Critical, High Priority,
Watchlist) and threshold/method signal-only findings without discarding sparse
signals or hardcoding any entity/scenario identities.

Strictly distinguishes:
- Observed return pattern / correlation
- Probable operational explanation
- Confirmed root cause (always Unverified on synthetic data without independent
  operational confirmation)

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

RCA_CONFIG_PATH = PROJECT_ROOT / "config" / "root_cause_config.json"
BASELINE_CONFIG_PATH = PROJECT_ROOT / "config" / "baseline_config.json"
DETECTIONS_CSV = PROJECT_ROOT / "data" / "processed" / "anomaly_detections.csv"
SIGNALS_CSV = PROJECT_ROOT / "data" / "processed" / "anomaly_signals.csv"
BASELINE_METRICS_CSV = PROJECT_ROOT / "data" / "processed" / "baseline_metrics.csv"

FINDINGS_CSV = PROJECT_ROOT / "data" / "processed" / "root_cause_findings.csv"
CONTRIBUTORS_CSV = PROJECT_ROOT / "data" / "processed" / "root_cause_contributors.csv"
EVIDENCE_CSV = PROJECT_ROOT / "data" / "processed" / "root_cause_evidence.csv"
RECOMMENDATIONS_CSV = PROJECT_ROOT / "data" / "processed" / "business_recommendations.csv"
REPORT_PATH = PROJECT_ROOT / "reports" / "root_cause_analysis.md"

PRIORITY_ORDER = {
    "Critical": 0,
    "High Priority": 1,
    "Watchlist": 2,
    "Normal": 3,
    "Not Evaluated": 4,
}


# ---------------------------------------------------------------------------
# 1–3. Input Loading & Cohort Preparation
# ---------------------------------------------------------------------------

def load_root_cause_config(config_path: Path = RCA_CONFIG_PATH) -> dict[str, Any]:
    """Load generic RCA configuration JSON."""
    if not config_path.exists():
        raise FileNotFoundError(f"RCA config not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def load_root_cause_inputs(
    cleaned_csv: Path = CLEANED_CSV,
    detections_csv: Path = DETECTIONS_CSV,
    signals_csv: Path = SIGNALS_CSV,
    baseline_csv: Path = BASELINE_METRICS_CSV,
    baseline_config_path: Path = BASELINE_CONFIG_PATH,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Load read-only Phase 03–08 datasets and metadata."""
    meta = load_metadata(db_path=db_path)
    b_cfg = json.loads(baseline_config_path.read_text(encoding="utf-8"))
    return {
        "cleaned_df": load_cleaned_data(cleaned_csv),
        "detections_df": pd.read_csv(detections_csv, dtype={"pincode": str}),
        "signals_df": pd.read_csv(signals_csv),
        "baseline_df": pd.read_csv(baseline_csv),
        "baseline_config": b_cfg,
        "meta": meta,
    }


def prepare_investigation_dataset(
    cleaned_df: pd.DataFrame,
    baseline_end_date: str,
    observation_window_days: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split mature eligible delivered cohorts into (historical_df, current_df)."""
    work = cleaned_df.copy()
    elig = work["is_eligible_delivered"]
    work["_is_eligible"] = elig if elig.dtype == bool else (pd.to_numeric(elig, errors="coerce").fillna(0).astype(int) == 1)

    deliv_ts = pd.to_datetime(work["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_ts = pd.to_datetime(work["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    work["_delivered_ts"] = deliv_ts
    work["_ret_init_ts"] = ret_ts
    work["_is_mature"] = work["_is_eligible"] & (work["cohort_maturity_status"] == "Mature") & deliv_ts.notna()

    win_end = deliv_ts + pd.Timedelta(days=int(observation_window_days))
    work["_is_ret_in_window"] = work["_is_mature"] & ret_ts.notna() & (ret_ts <= win_end)
    work["_is_comp_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Returned")
    work["_is_open_in_window"] = work["_is_ret_in_window"] & (work["return_status"] == "Return Initiated")

    cutoff = pd.Timestamp(baseline_end_date)
    mature = work[work["_is_mature"]].copy()
    hist_df = mature[mature["_delivered_ts"] <= cutoff].copy().reset_index(drop=True)
    curr_df = mature[mature["_delivered_ts"] > cutoff].copy().reset_index(drop=True)
    return hist_df, curr_df


# ---------------------------------------------------------------------------
# 4. Business-Issue Consolidation (deduplicates sku / brand_sku grain)
# ---------------------------------------------------------------------------

def _canonical_physical_key(row: pd.Series) -> tuple[str, str]:
    """Map duplicate physical grains (e.g., sku and brand_sku) to one canonical key."""
    dim = str(row["dimension"])
    if dim in ("sku", "brand_sku"):
        sku_val = str(row["sku"]) if (pd.notna(row["sku"]) and str(row["sku"]) != "") else str(row["segment_id"]).split("|")[-1].strip()
        return ("sku_canonical", sku_val)
    return (dim, str(row["segment_id"]))


def consolidate_business_issues(
    detections_df: pd.DataFrame,
    signals_df: pd.DataFrame,
    include_signal_only: bool = True,
) -> pd.DataFrame:
    """Consolidate priority-flagged and signal-only records into canonical issues."""
    det = detections_df.copy()
    det["is_anomaly_flagged"] = det["is_anomaly_flagged"].astype(bool)
    det["method_count"] = pd.to_numeric(det["method_count"], errors="coerce").fillna(0).astype(int)

    if include_signal_only:
        scope = det[det["is_anomaly_flagged"] | (det["method_count"] > 0)].copy()
    else:
        scope = det[det["is_anomaly_flagged"]].copy()

    if scope.empty:
        return pd.DataFrame()

    # Build lookup of method signals per (dimension, segment_id)
    sig_map: dict[tuple[str, str], set[str]] = {}
    if not signals_df.empty:
        for _, s in signals_df.iterrows():
            key = (str(s["dimension"]), str(s["segment_id"]))
            sig_map.setdefault(key, set()).add(str(s["method"]))

    grouped: dict[tuple[str, str], list[pd.Series]] = {}
    for _, row in scope.iterrows():
        ckey = _canonical_physical_key(row)
        grouped.setdefault(ckey, []).append(row)

    consolidated_rows: list[dict[str, Any]] = []
    for (can_dim, can_seg), recs in grouped.items():
        # Choose highest-priority row (then largest diff_pp, preferring brand_sku metadata when tied)
        recs_sorted = sorted(
            recs,
            key=lambda r: (
                PRIORITY_ORDER.get(str(r["priority"]), 9),
                -(float(r["diff_pp"]) if pd.notna(r["diff_pp"]) else -999.0),
                0 if str(r["dimension"]) == "brand_sku" else 1,
            ),
        )
        rep = recs_sorted[0]
        orig_ids = sorted({str(r["anomaly_id"]) for r in recs if pd.notna(r["anomaly_id"]) and str(r["anomaly_id"]) != ""})
        orig_dims = sorted({str(r["dimension"]) for r in recs})
        orig_segs = sorted({str(r["segment_id"]) for r in recs})
        all_methods: set[str] = set()
        for r in recs:
            ms = "" if pd.isna(r["methods_triggered"]) else str(r["methods_triggered"])
            for token in [t.strip() for t in ms.split(",") if t.strip()]:
                all_methods.add(token)
            all_methods.update(sig_map.get((str(r["dimension"]), str(r["segment_id"])), set()))

        any_flagged = any(bool(r["is_anomaly_flagged"]) for r in recs)
        issue_type = "priority_flagged" if any_flagged else "signal_only"

        # Fill brand / sku cleanly from whichever merged row has them populated
        brand_val = next((str(r["brand"]) for r in recs if pd.notna(r["brand"]) and str(r["brand"]) != ""), "")
        sku_val = next((str(r["sku"]) for r in recs if pd.notna(r["sku"]) and str(r["sku"]) != ""), "")
        wh_val = next((str(r["warehouse_id"]) for r in recs if pd.notna(r["warehouse_id"]) and str(r["warehouse_id"]) != ""), "")
        city_val = next((str(r["city"]) for r in recs if pd.notna(r["city"]) and str(r["city"]) != ""), "")
        pin_val = next((str(r["pincode"]) for r in recs if pd.notna(r["pincode"]) and str(r["pincode"]) != ""), "")
        cat_val = next((str(r["category"]) for r in recs if pd.notna(r["category"]) and str(r["category"]) != ""), "")
        btype_val = next((str(r["business_type"]) for r in recs if pd.notna(r["business_type"]) and str(r["business_type"]) != ""), "")

        consolidated_rows.append({
            "canonical_dimension": can_dim,
            "canonical_segment": f"{brand_val} | {sku_val}" if (can_dim == "sku_canonical" and brand_val) else can_seg,
            "issue_type": issue_type,
            "original_anomaly_ids": ", ".join(orig_ids),
            "original_dimensions": ", ".join(orig_dims),
            "original_segment_ids": " || ".join(orig_segs),
            "duplicate_count_merged": len(recs),
            "brand": brand_val,
            "sku": sku_val,
            "warehouse_id": wh_val,
            "city": city_val,
            "pincode": pin_val,
            "category": cat_val,
            "business_type": btype_val,
            "priority": str(rep["priority"]),
            "methods_triggered": ", ".join(sorted(all_methods)),
            "method_count": len(all_methods),
            "benchmark_dimension": str(rep["benchmark_dimension"]),
            "benchmark_key": str(rep["benchmark_key"]),
            "hist_delivered_n0": int(rep["hist_delivered_n0"]),
            "hist_returned_x0": int(rep["hist_returned_x0"]),
            "hist_return_rate_pct": None if pd.isna(rep["hist_return_rate_pct"]) else float(rep["hist_return_rate_pct"]),
            "curr_delivered_n1": int(rep["curr_delivered_n1"]),
            "curr_returned_x1": int(rep["curr_returned_x1"]),
            "curr_completed_returns": int(rep["curr_completed_returns"]),
            "curr_open_returns": int(rep["curr_open_returns"]),
            "curr_return_rate_pct": None if pd.isna(rep["curr_return_rate_pct"]) else float(rep["curr_return_rate_pct"]),
            "diff_pp": None if pd.isna(rep["diff_pp"]) else float(rep["diff_pp"]),
            "relative_change_pct": None if pd.isna(rep["relative_change_pct"]) else float(rep["relative_change_pct"]),
            "z_score": None if pd.isna(rep["z_score"]) else float(rep["z_score"]),
            "p_value": None if pd.isna(rep["p_value"]) else float(rep["p_value"]),
        })

    out = pd.DataFrame(consolidated_rows)
    out["_pri_rank"] = out["priority"].map(lambda p: PRIORITY_ORDER.get(p, 9))
    out["_type_rank"] = out["issue_type"].map({"priority_flagged": 0, "signal_only": 1})
    out = out.sort_values(
        ["_type_rank", "_pri_rank", "diff_pp", "z_score", "canonical_dimension", "canonical_segment"],
        ascending=[True, True, False, False, True, True],
        na_position="last",
    ).reset_index(drop=True)
    out = out.drop(columns=["_pri_rank", "_type_rank"])
    out.insert(0, "issue_id", [f"ISSUE-{i:04d}" for i in range(1, len(out) + 1)])
    return out


# ---------------------------------------------------------------------------
# 5. Excess Return Calculation
# ---------------------------------------------------------------------------

def calculate_excess_returns(
    actual_returns: int,
    current_delivered: int,
    benchmark_rate_pct: float | None,
) -> dict[str, float | None]:
    """Compute expected returns, excess returns, positive excess, diff pp, and rel %."""
    if current_delivered <= 0 or benchmark_rate_pct is None or pd.isna(benchmark_rate_pct):
        return {
            "expected_returns": None,
            "excess_returns": None,
            "positive_excess_returns": None,
            "current_rate_pct": round(100.0 * actual_returns / current_delivered, 2) if current_delivered > 0 else None,
            "diff_pp": None,
            "relative_increase_pct": None,
        }

    bench = float(benchmark_rate_pct)
    expected = float(current_delivered) * (bench / 100.0)
    excess = float(actual_returns) - expected
    pos_excess = max(0.0, excess)
    curr_rate_raw = 100.0 * float(actual_returns) / float(current_delivered)
    return {
        "expected_returns": round(expected, 2),
        "excess_returns": round(excess, 2),
        "positive_excess_returns": round(pos_excess, 2),
        "current_rate_pct": round(curr_rate_raw, 2),
        "diff_pp": calculate_percentage_point_change(bench, curr_rate_raw, decimals=2),
        "relative_increase_pct": calculate_relative_change_pct(bench, curr_rate_raw, decimals=2),
    }


def _filter_cohort_for_issue(df: pd.DataFrame, issue: pd.Series) -> pd.DataFrame:
    """Select the exact subset of mature cohort rows belonging to a canonical issue."""
    mask = pd.Series(True, index=df.index)
    if issue["brand"]:
        mask &= df["brand"] == issue["brand"]
    if issue["sku"]:
        mask &= df["sku"] == issue["sku"]
    if issue["warehouse_id"]:
        mask &= df["warehouse_id"] == issue["warehouse_id"]
    if issue["city"]:
        mask &= df["city"] == issue["city"]
    if issue["pincode"]:
        mask &= df["pincode"].astype(str) == str(issue["pincode"])
    if issue["category"]:
        mask &= df["category"] == issue["category"]
    if issue["business_type"]:
        mask &= df["business_type"] == issue["business_type"]
    return df.loc[mask].copy()


# ---------------------------------------------------------------------------
# 6–13. Dimensional Root Cause Analyses
# ---------------------------------------------------------------------------

def _group_excess_table(
    hist_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    group_col: str,
    dimension_label: str,
    min_sample_size: int = 30,
    fallback_bench_pct: float | None = None,
    fallback_source: str = "segment_historical",
    extra_cols: list[str] | None = None,
) -> pd.DataFrame:
    """Generic non-overlapping partition excess-return table with reason & sample flags."""
    if curr_df.empty:
        return pd.DataFrame()

    cols = [group_col] + (extra_cols or [])
    h_map: dict[str, tuple[int, int]] = {}
    if not hist_df.empty:
        hg = hist_df.groupby(group_col).agg(n0=("order_item_id", "count"), x0=("_is_ret_in_window", "sum"))
        h_map = {str(k): (int(r["n0"]), int(r["x0"])) for k, r in hg.iterrows()}

    rows: list[dict[str, Any]] = []
    for keys, grp in curr_df.groupby(cols, dropna=False):
        key_val = str(keys[0] if isinstance(keys, tuple) else keys)
        n1 = int(len(grp))
        x1 = int(grp["_is_ret_in_window"].sum())
        c1 = int(grp["_is_comp_in_window"].sum())
        o1 = int(grp["_is_open_in_window"].sum())

        n0, x0 = h_map.get(key_val, (0, 0))
        if n0 >= min_sample_size:
            bench_pct = 100.0 * x0 / n0
            bench_src = f"{group_col}_historical"
        elif fallback_bench_pct is not None:
            bench_pct = fallback_bench_pct
            bench_src = fallback_source
        else:
            bench_pct = None
            bench_src = "unavailable"

        ex = calculate_excess_returns(x1, n1, bench_pct)

        # Dominant observed return reason & original reason
        ret_sub = grp[grp["_is_ret_in_window"]]
        dom_reason = str(ret_sub["return_reason"].value_counts().index[0]) if not ret_sub.empty else "None"
        dom_orig = str(ret_sub["return_reason_original"].value_counts().index[0]) if not ret_sub.empty else "None"
        dom_sub = str(ret_sub["return_subreason"].value_counts().index[0]) if not ret_sub.empty else "None"

        rows.append({
            "dimension": dimension_label,
            "contributor_key": key_val,
            "hist_delivered_n0": n0,
            "hist_returned_x0": x0,
            "benchmark_rate_pct": round(bench_pct, 2) if bench_pct is not None else None,
            "benchmark_source": bench_src,
            "curr_delivered_n1": n1,
            "curr_returned_x1": x1,
            "curr_completed_returns": c1,
            "curr_open_returns": o1,
            "curr_return_rate_pct": ex["current_rate_pct"],
            "expected_returns": ex["expected_returns"],
            "excess_returns": ex["excess_returns"],
            "positive_excess_returns": ex["positive_excess_returns"],
            "diff_pp": ex["diff_pp"],
            "relative_increase_pct": ex["relative_increase_pct"],
            "sample_status": "Sufficient Sample" if n1 >= min_sample_size else "Insufficient Sample",
            "dominant_return_reason": dom_reason,
            "dominant_original_reason": dom_orig,
            "dominant_subreason": dom_sub,
        })

    out = pd.DataFrame(rows)
    if not out.empty:
        total_pos = float(out["positive_excess_returns"].dropna().sum())
        out["share_of_positive_excess_pct"] = (
            (100.0 * out["positive_excess_returns"].astype(float) / total_pos).round(2)
            if total_pos > 0
            else 0.0
        )
        out = out.sort_values(
            ["positive_excess_returns", "curr_returned_x1", "diff_pp"],
            ascending=[False, False, False],
            na_position="last",
        ).reset_index(drop=True)
        out["rank_in_dimension"] = range(1, len(out) + 1)
    return out


def analyse_sku_contributors(
    hist_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    min_sample_size: int = 30,
    supplemental_parent_min_n: int = 100,
) -> pd.DataFrame:
    """Rank SKU contributors by positive excess returns + supplemental category benchmark."""
    sku_tbl = _group_excess_table(hist_df, curr_df, "sku", "sku", min_sample_size=min_sample_size)
    if sku_tbl.empty:
        return sku_tbl

    # Add brand/style/category metadata & supplemental parent-category z-score when hist_n0 < threshold
    meta_map = curr_df[["sku", "brand", "style_id", "category"]].drop_duplicates("sku").set_index("sku").to_dict("index")
    cat_hist = {}
    if not hist_df.empty:
        cg = hist_df.groupby("category").agg(n0=("order_item_id", "count"), x0=("_is_ret_in_window", "sum"))
        cat_hist = {str(k): (int(r["n0"]), int(r["x0"])) for k, r in cg.iterrows()}

    supp_rates: list[float | None] = []
    supp_zs: list[float | None] = []
    supp_notes: list[str] = []
    brands, styles = [], []
    for _, r in sku_tbl.iterrows():
        info = meta_map.get(r["contributor_key"], {})
        brands.append(info.get("brand", ""))
        styles.append(info.get("style_id", ""))
        cat = str(info.get("category", ""))
        cn0, cx0 = cat_hist.get(cat, (0, 0))
        if int(r["hist_delivered_n0"]) < supplemental_parent_min_n and cn0 >= min_sample_size:
            c_rate = 100.0 * cx0 / cn0
            p0, p1 = cx0 / cn0, int(r["curr_returned_x1"]) / int(r["curr_delivered_n1"])
            n0, n1 = cn0, int(r["curr_delivered_n1"])
            pp = (cx0 + int(r["curr_returned_x1"])) / (n0 + n1)
            se_sq = pp * (1 - pp) * (1 / n0 + 1 / n1)
            z_cat = round((p1 - p0) / math.sqrt(se_sq), 2) if se_sq > 0 else None
            supp_rates.append(round(c_rate, 2))
            supp_zs.append(z_cat)
            supp_notes.append(f"Supplemental {cat} category baseline (n0={cn0}, {c_rate:.2f}%, z={z_cat}); primary SKU baseline preserved.")
        else:
            supp_rates.append(None)
            supp_zs.append(None)
            supp_notes.append("")
    sku_tbl["brand"] = brands
    sku_tbl["style_id"] = styles
    sku_tbl["supplemental_category_rate_pct"] = supp_rates
    sku_tbl["supplemental_category_z_score"] = supp_zs
    sku_tbl["supplemental_note"] = supp_notes
    return sku_tbl


def analyse_style_contributors(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> pd.DataFrame:
    """Aggregate mature cohort performance and excess returns at style_id level."""
    tbl = _group_excess_table(hist_df, curr_df, "style_id", "style", min_sample_size=min_sample_size)
    if not tbl.empty:
        sku_cnt = curr_df.groupby("style_id")["sku"].nunique().to_dict()
        tbl["sku_count"] = tbl["contributor_key"].map(lambda s: int(sku_cnt.get(s, 0)))
    return tbl


def analyse_size_patterns(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> pd.DataFrame:
    """Evaluate size-specific return rates, excess returns, and size-reason shares."""
    tbl = _group_excess_table(hist_df, curr_df, "size", "size", min_sample_size=min_sample_size)
    if not tbl.empty:
        size_ret_share: list[float] = []
        for _, r in tbl.iterrows():
            sub = curr_df[(curr_df["size"] == r["contributor_key"]) & curr_df["_is_ret_in_window"]]
            share = round(100.0 * sub["return_reason"].eq("Size/Fit").mean(), 2) if not sub.empty else 0.0
            size_ret_share.append(share)
        tbl["size_fit_reason_share_pct"] = size_ret_share
    return tbl


def analyse_return_reasons(curr_df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Analyse standardised return_reason, return_reason_original, and return_subreason."""
    ret = curr_df[curr_df["_is_ret_in_window"]].copy()
    total_ret = int(len(ret))

    # Standardised 6 categories (always include zeros)
    std_rows = []
    for reason in STANDARD_RETURN_REASONS:
        sub = ret[ret["return_reason"] == reason]
        cnt = int(len(sub))
        std_rows.append({
            "return_reason": reason,
            "returned_count": cnt,
            "completed_returns": int(sub["_is_comp_in_window"].sum()),
            "open_returns": int(sub["_is_open_in_window"].sum()),
            "share_pct": round(100.0 * cnt / total_ret, 2) if total_ret > 0 else 0.0,
        })
    std_df = pd.DataFrame(std_rows).sort_values(["returned_count", "return_reason"], ascending=[False, True]).reset_index(drop=True)

    # Original unmapped reasons (preserves Late Delivery / Logistics vs Changed Mind!)
    orig_rows = []
    if not ret.empty:
        for (orig, std), sub in ret.groupby(["return_reason_original", "return_reason"]):
            cnt = int(len(sub))
            orig_rows.append({
                "return_reason_original": str(orig),
                "standardised_reason": str(std),
                "returned_count": cnt,
                "completed_returns": int(sub["_is_comp_in_window"].sum()),
                "open_returns": int(sub["_is_open_in_window"].sum()),
                "share_pct": round(100.0 * cnt / total_ret, 2),
            })
    orig_df = pd.DataFrame(orig_rows).sort_values(["returned_count", "return_reason_original"], ascending=[False, True]).reset_index(drop=True) if orig_rows else pd.DataFrame(columns=["return_reason_original", "standardised_reason", "returned_count", "completed_returns", "open_returns", "share_pct"])

    # Detailed subreasons
    sub_rows = []
    if not ret.empty:
        for (orig, subr), sub in ret.groupby(["return_reason_original", "return_subreason"]):
            cnt = int(len(sub))
            sub_rows.append({
                "return_reason_original": str(orig),
                "return_subreason": str(subr),
                "returned_count": cnt,
                "completed_returns": int(sub["_is_comp_in_window"].sum()),
                "open_returns": int(sub["_is_open_in_window"].sum()),
                "share_pct": round(100.0 * cnt / total_ret, 2),
            })
    sub_df = pd.DataFrame(sub_rows).sort_values(["returned_count", "return_subreason"], ascending=[False, True]).reset_index(drop=True) if sub_rows else pd.DataFrame(columns=["return_reason_original", "return_subreason", "returned_count", "completed_returns", "open_returns", "share_pct"])

    return {"standardised": std_df, "original": orig_df, "subreason": sub_df}


def analyse_geographic_patterns(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> dict[str, pd.DataFrame]:
    """Geographic concentration at city and pincode levels (non-overlapping partitions)."""
    return {
        "city": _group_excess_table(hist_df, curr_df, "city", "city", min_sample_size=min_sample_size),
        "pincode": _group_excess_table(hist_df, curr_df, "pincode", "pincode", min_sample_size=min_sample_size),
    }


def analyse_warehouse_patterns(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> pd.DataFrame:
    """Warehouse-level excess returns and operational-reason counts (no supplier claims)."""
    tbl = _group_excess_table(hist_df, curr_df, "warehouse_id", "warehouse", min_sample_size=min_sample_size)
    if not tbl.empty:
        for reason_name, col_out in [
            ("Product Quality", "quality_returns"),
            ("Damaged Product", "damaged_returns"),
            ("Wrong Product Delivered", "wrong_product_returns"),
        ]:
            counts = curr_df[curr_df["_is_ret_in_window"] & (curr_df["return_reason"] == reason_name)].groupby("warehouse_id").size().to_dict()
            tbl[col_out] = tbl["contributor_key"].map(lambda w: int(counts.get(w, 0)))
    return tbl


def analyse_customer_patterns(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> pd.DataFrame:
    """Segment-level customer cohort and return-band comparison (no PII, no fraud labels)."""
    parts = [
        _group_excess_table(hist_df, curr_df, "customer_cohort", "customer_cohort", min_sample_size=min_sample_size),
        _group_excess_table(hist_df, curr_df, "customer_return_band", "customer_return_band", min_sample_size=min_sample_size),
    ]
    non_empty = [p for p in parts if not p.empty]
    return pd.concat(non_empty, ignore_index=True) if non_empty else pd.DataFrame()


def analyse_payment_patterns(hist_df: pd.DataFrame, curr_df: pd.DataFrame, min_sample_size: int = 30) -> pd.DataFrame:
    """Payment-mode comparison (COD vs Prepaid) without claiming causation."""
    return _group_excess_table(hist_df, curr_df, "payment_mode", "payment_mode", min_sample_size=min_sample_size)


# ---------------------------------------------------------------------------
# 14–17. Ranking, Evidence Strength, Probable Root Causes & Recommendations
# ---------------------------------------------------------------------------

def rank_root_cause_contributors(contrib_df: pd.DataFrame) -> pd.DataFrame:
    """Rank contributors strictly within each (issue_id, dimension) partition."""
    if contrib_df.empty:
        return contrib_df
    out = contrib_df.sort_values(
        ["issue_id", "dimension", "positive_excess_returns", "curr_returned_x1", "diff_pp"],
        ascending=[True, True, False, False, False],
        na_position="last",
    ).reset_index(drop=True)
    out["rank_in_partition"] = out.groupby(["issue_id", "dimension"]).cumcount() + 1
    return out


def _classify_evidence_strength(
    curr_n: int,
    hist_n: int,
    diff_pp: float | None,
    z_score: float | None,
    top_reason_share_pct: float,
    positive_excess: float | None,
    cfg: dict[str, Any],
) -> str:
    rules = cfg["evidence_strength_rules"]
    min_n = int(cfg["minimum_sample_size"])
    if curr_n < min_n or hist_n < min_n or diff_pp is None or positive_excess is None:
        return "Insufficient Evidence"

    s = rules["strong"]
    m = rules["moderate"]
    z_val = z_score if (z_score is not None and not pd.isna(z_score)) else None

    if (
        curr_n >= int(s["min_current_n"])
        and hist_n >= int(s["min_baseline_n"])
        and diff_pp >= float(s["min_diff_pp"])
        and top_reason_share_pct >= float(s["min_reason_share_pct"])
        and positive_excess >= float(s["min_positive_excess"])
        and z_val is not None
        and z_val >= float(s["min_z_score"])
    ):
        return "Strong Supporting Evidence"

    if (
        curr_n >= int(m["min_current_n"])
        and hist_n >= int(m["min_baseline_n"])
        and diff_pp >= float(m["min_diff_pp"])
        and (top_reason_share_pct >= float(m["min_reason_share_pct"]) or positive_excess >= float(m["min_positive_excess"]))
    ):
        return "Moderate Supporting Evidence"

    if positive_excess > 0:
        return "Limited Supporting Evidence"

    return "Insufficient Evidence"


def _reason_to_driver_and_action(
    top_std: str,
    top_orig: str,
    top_sub: str,
    dim: str,
) -> tuple[str, str, str, str, str]:
    """Map observed original/standardised reason + dimension to probable driver, investigation, action, owner, benefit."""
    if top_orig == "Late Delivery / Logistics":
        return (
            "Logistics / Transit Delay Pattern",
            f"Inspect transit SLAs, delivery routes, and carrier performance (subreason: {top_sub}).",
            "Review affected delivery lanes and courier escalation procedures; examine delayed-delivery patterns.",
            "Logistics Operations",
            "Reduce late-delivery and logistics-driven returns in affected lanes.",
        )
    if top_orig == "Size / Fit Issue" or top_std == "Size/Fit":
        return (
            "Sizing / Fit Discrepancy Pattern",
            f"Verify size charts, garment measurements, and fit feedback (subreason: {top_sub}).",
            "Review size charts, audit size descriptions, and reconcile physical garment measurements against listed specs.",
            "Brand Management",
            "Improve size-selection accuracy and lower size/fit return volume.",
        )
    if top_orig == "Product Quality Issue" or top_std == "Product Quality":
        inv = (
            "Inspect affected product batches and warehouse handling/storage protocols."
            if "warehouse" in dim
            else "Inspect affected product batches and review quality-control checklists."
        )
        owner = "Warehouse Operations" if "warehouse" in dim else "Quality Assurance"
        return (
            "Product Quality / Defect Pattern",
            f"{inv} (subreason: {top_sub}).",
            "Conduct quality-control audit on affected SKUs/batches and verify pre-dispatch inspection procedures.",
            owner,
            "Reduce defect-related returns and protect customer satisfaction.",
        )
    if top_orig == "Image / Description Mismatch" or top_std == "Image Mismatch":
        return (
            "Catalogue Representation Mismatch Pattern",
            f"Audit product photography, color grading, and written descriptions (subreason: {top_sub}).",
            "Update misleading catalogue photos and descriptions so online listings accurately reflect delivered items.",
            "Catalogue Operations",
            "Align customer expectations before purchase and lower mismatch returns.",
        )
    if top_orig == "Damaged Product" or top_std == "Damaged Product":
        owner = "Logistics Operations" if ("city" in dim or "pincode" in dim) else "Warehouse Operations"
        return (
            "Packaging / Transit Damage Pattern",
            f"Review protective packaging standards, warehouse handling, and last-mile damage rates (subreason: {top_sub}).",
            "Upgrade packaging integrity and inspect handling checkpoints along the fulfillment and delivery chain.",
            owner,
            "Decrease arrival-damage and damaged-packaging returns.",
        )
    if top_orig == "Wrong Product Delivered" or top_std == "Wrong Product Delivered":
        return (
            "Fulfillment Picking / Packing Error Pattern",
            f"Audit warehouse picking workflows, SKU labelling, and packing accuracy (subreason: {top_sub}).",
            "Introduce or tighten barcode verification during picking and packing before dispatch.",
            "Warehouse Operations",
            "Lower wrong-item fulfillment errors and reverse-logistics cost.",
        )
    return (
        "Mixed / Non-Specific Return Pattern",
        f"Review customer experience, product expectations, and original subreasons (top original: {top_orig}, subreason: {top_sub}).",
        "Run targeted operational review across pricing, product copy, and post-delivery experience; avoid punitive customer or COD restrictions.",
        "Customer Experience",
        "Clarify non-specific drivers before deploying operational fixes.",
    )


def generate_evidence_explanations(row: dict[str, Any]) -> str:
    """Plain-language summary strictly separating observed correlation from unverified cause."""
    ex_txt = f"{row['excess_returns']:+.2f}" if row["excess_returns"] is not None else "N/A"
    return (
        f"Observed pattern: {row['canonical_dimension']} '{row['canonical_segment']}' "
        f"({row['curr_delivered_n1']} mature delivered) recorded {row['curr_returned_x1']} returns "
        f"({row['curr_return_rate_pct']:.2f}% vs {row['hist_return_rate_pct']:.2f}% benchmark, "
        f"diff={row['diff_pp']:+.2f} pp, excess={ex_txt} items). "
        f"Top original reason: '{row['top_original_reason']}' ({row['top_original_reason_share_pct']:.1f}% of returns; "
        f"top subreason: '{row['top_subreason']}'). "
        f"Probable explanation: {row['probable_driver']} ({row['evidence_strength']}). "
        f"Confirmed root cause: {row['confirmed_root_cause']}."
    )


def identify_probable_root_causes(
    issues_df: pd.DataFrame,
    hist_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    cfg: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run full multi-dimensional RCA per canonical business issue."""
    finding_rows: list[dict[str, Any]] = []
    contrib_parts: list[pd.DataFrame] = []
    evidence_rows: list[dict[str, Any]] = []
    min_n = int(cfg["minimum_sample_size"])
    supp_n = int(cfg["supplemental_parent_benchmark_min_n"])
    confirmed_policy = str(cfg["confirmed_root_cause_policy"])

    for _, iss in issues_df.iterrows():
        iid = str(iss["issue_id"])
        h_sub = _filter_cohort_for_issue(hist_df, iss)
        c_sub = _filter_cohort_for_issue(curr_df, iss)

        ex = calculate_excess_returns(
            actual_returns=int(iss["curr_returned_x1"]),
            current_delivered=int(iss["curr_delivered_n1"]),
            benchmark_rate_pct=iss["hist_return_rate_pct"],
        )

        # Detailed return reason analysis (standardised + original + subreason)
        reason_res = analyse_return_reasons(c_sub)
        std_r = reason_res["standardised"]
        orig_r = reason_res["original"]
        sub_r = reason_res["subreason"]

        top_std = str(std_r.iloc[0]["return_reason"]) if (not std_r.empty and int(std_r.iloc[0]["returned_count"]) > 0) else "None"
        top_std_sh = float(std_r.iloc[0]["share_pct"]) if not std_r.empty else 0.0
        top_orig = str(orig_r.iloc[0]["return_reason_original"]) if not orig_r.empty else "None"
        top_orig_sh = float(orig_r.iloc[0]["share_pct"]) if not orig_r.empty else 0.0
        top_sub = str(sub_r.iloc[0]["return_subreason"]) if not sub_r.empty else "None"

        # Supplemental parent-category check for sparse SKU baselines (resolve category from actual cohort rows)
        supp_note = ""
        resolved_cat = str(iss["category"]) if iss["category"] else (str(c_sub["category"].iloc[0]) if not c_sub.empty else "")
        if iss["canonical_dimension"] == "sku_canonical" and int(iss["hist_delivered_n0"]) < supp_n and resolved_cat:
            cat_h = hist_df[hist_df["category"] == resolved_cat]
            cn0, cx0 = int(len(cat_h)), int(cat_h["_is_ret_in_window"].sum())
            if cn0 >= min_n:
                c_rate = 100.0 * cx0 / cn0
                n1, x1 = int(iss["curr_delivered_n1"]), int(iss["curr_returned_x1"])
                p0, p1 = cx0 / cn0, x1 / n1
                pp = (cx0 + x1) / (cn0 + n1)
                se_sq = pp * (1 - pp) * (1 / cn0 + 1 / n1)
                z_cat = round((p1 - p0) / math.sqrt(se_sq), 2) if se_sq > 0 else None
                supp_note = f"Supplemental {resolved_cat} category baseline: {c_rate:.2f}% (n0={cn0}), z_vs_category={z_cat}."
                evidence_rows.append({
                    "issue_id": iid,
                    "evidence_type": "supplemental_parent_benchmark",
                    "metric_name": f"{resolved_cat}_category_z_score",
                    "metric_value": z_cat,
                    "detail": supp_note,
                })

        # Multi-dimensional contributor breakdowns (detailed tables for all priority + SKU/brand issues)
        # Keep non-overlapping partition discipline inside each dimension!
        sku_c = analyse_sku_contributors(h_sub, c_sub, min_sample_size=min_n, supplemental_parent_min_n=supp_n) if not iss["sku"] else pd.DataFrame()
        style_c = analyse_style_contributors(h_sub, c_sub, min_sample_size=min_n) if not iss["sku"] else pd.DataFrame()
        size_c = analyse_size_patterns(h_sub, c_sub, min_sample_size=min_n)
        geo_res = analyse_geographic_patterns(h_sub, c_sub, min_sample_size=min_n)
        wh_c = analyse_warehouse_patterns(h_sub, c_sub, min_sample_size=min_n) if not iss["warehouse_id"] else pd.DataFrame()
        cust_c = analyse_customer_patterns(h_sub, c_sub, min_sample_size=min_n)
        pay_c = analyse_payment_patterns(h_sub, c_sub, min_sample_size=min_n)

        for tbl in (sku_c, style_c, size_c, geo_res["city"], geo_res["pincode"], wh_c, cust_c, pay_c):
            if tbl is not None and not tbl.empty:
                t_copy = tbl.copy()
                t_copy.insert(0, "issue_id", iid)
                contrib_parts.append(t_copy)

        # Record concise reason evidence rows
        for _, rr in orig_r.head(3).iterrows():
            evidence_rows.append({
                "issue_id": iid,
                "evidence_type": "original_return_reason",
                "metric_name": str(rr["return_reason_original"]),
                "metric_value": float(rr["share_pct"]),
                "detail": f"count={int(rr['returned_count'])} (completed={int(rr['completed_returns'])}, open={int(rr['open_returns'])}), std='{rr['standardised_reason']}'",
            })
        for _, sr in sub_r.head(3).iterrows():
            evidence_rows.append({
                "issue_id": iid,
                "evidence_type": "return_subreason",
                "metric_name": str(sr["return_subreason"]),
                "metric_value": float(sr["share_pct"]),
                "detail": f"count={int(sr['returned_count'])}, orig='{sr['return_reason_original']}'",
            })

        # Evidence strength & probable driver
        strength = _classify_evidence_strength(
            curr_n=int(iss["curr_delivered_n1"]),
            hist_n=int(iss["hist_delivered_n0"]),
            diff_pp=ex["diff_pp"],
            z_score=iss["z_score"],
            top_reason_share_pct=top_orig_sh,
            positive_excess=ex["positive_excess_returns"],
            cfg=cfg,
        )
        driver, investigation, action, owner, benefit = _reason_to_driver_and_action(
            top_std, top_orig, top_sub, str(iss["canonical_dimension"])
        )

        # Scope pattern (SKU-specific vs style-specific vs geographic vs broad)
        scope_pattern = "Single-segment"
        if not sku_c.empty and sku_c.iloc[0]["share_of_positive_excess_pct"] >= 50.0:
            scope_pattern = f"SKU-concentrated ({sku_c.iloc[0]['contributor_key']})"
        elif not style_c.empty and style_c.iloc[0]["share_of_positive_excess_pct"] >= 50.0:
            scope_pattern = f"Style-concentrated ({style_c.iloc[0]['contributor_key']})"
        elif not size_c.empty and size_c.iloc[0]["share_of_positive_excess_pct"] >= 50.0:
            scope_pattern = f"Size-concentrated ({size_c.iloc[0]['contributor_key']})"
        elif not geo_res["city"].empty and geo_res["city"].iloc[0]["share_of_positive_excess_pct"] >= 50.0:
            scope_pattern = f"City-concentrated ({geo_res['city'].iloc[0]['contributor_key']})"
        elif not wh_c.empty and wh_c.iloc[0]["share_of_positive_excess_pct"] >= 50.0:
            scope_pattern = f"Warehouse-concentrated ({wh_c.iloc[0]['contributor_key']})"

        row_dict: dict[str, Any] = {
            "issue_id": iid,
            "canonical_dimension": iss["canonical_dimension"],
            "canonical_segment": iss["canonical_segment"],
            "issue_type": iss["issue_type"],
            "original_anomaly_ids": iss["original_anomaly_ids"],
            "original_dimensions": iss["original_dimensions"],
            "duplicate_count_merged": int(iss["duplicate_count_merged"]),
            "brand": iss["brand"],
            "sku": iss["sku"],
            "warehouse_id": iss["warehouse_id"],
            "city": iss["city"],
            "pincode": iss["pincode"],
            "category": iss["category"],
            "business_type": iss["business_type"],
            "priority": iss["priority"],
            "methods_triggered": iss["methods_triggered"],
            "benchmark_dimension": iss["benchmark_dimension"],
            "benchmark_key": iss["benchmark_key"],
            "hist_delivered_n0": int(iss["hist_delivered_n0"]),
            "hist_returned_x0": int(iss["hist_returned_x0"]),
            "hist_return_rate_pct": iss["hist_return_rate_pct"],
            "curr_delivered_n1": int(iss["curr_delivered_n1"]),
            "curr_returned_x1": int(iss["curr_returned_x1"]),
            "curr_completed_returns": int(iss["curr_completed_returns"]),
            "curr_open_returns": int(iss["curr_open_returns"]),
            "curr_return_rate_pct": ex["current_rate_pct"],
            "expected_returns": ex["expected_returns"],
            "excess_returns": ex["excess_returns"],
            "positive_excess_returns": ex["positive_excess_returns"],
            "diff_pp": ex["diff_pp"],
            "relative_increase_pct": ex["relative_increase_pct"],
            "z_score": iss["z_score"],
            "p_value": iss["p_value"],
            "top_std_reason": top_std,
            "top_std_reason_share_pct": top_std_sh,
            "top_original_reason": top_orig,
            "top_original_reason_share_pct": top_orig_sh,
            "top_subreason": top_sub,
            "concentration_pattern": scope_pattern,
            "probable_driver": driver,
            "evidence_strength": strength,
            "confirmed_root_cause": confirmed_policy,
            "recommended_investigation": investigation,
            "recommended_action": action,
            "functional_owner": owner,
            "expected_benefit": benefit,
            "supplemental_note": supp_note,
            "analytical_limitations": (
                "Correlation only (synthetic data); single-window snapshot without independent operational verification."
                + (f" Sparse historical self-baseline (n0={int(iss['hist_delivered_n0'])})." if int(iss["hist_delivered_n0"]) < 100 else "")
            ),
        }
        row_dict["evidence_explanation"] = generate_evidence_explanations(row_dict)
        finding_rows.append(row_dict)

    findings_df = pd.DataFrame(finding_rows)
    contrib_df = pd.concat(contrib_parts, ignore_index=True) if contrib_parts else pd.DataFrame()
    contrib_df = rank_root_cause_contributors(contrib_df)
    evidence_df = pd.DataFrame(evidence_rows)
    return findings_df, contrib_df, evidence_df


def generate_business_recommendations(findings_df: pd.DataFrame) -> pd.DataFrame:
    """Create evidence-linked recommendations (functional owners only, no employee names)."""
    if findings_df.empty:
        return pd.DataFrame()

    # Generate actionable recommendations for all priority-flagged issues AND
    # signal-only issues with Moderate/Strong evidence or positive excess >= 3 items
    rec_rows: list[dict[str, Any]] = []
    rec_seq = 1
    for _, r in findings_df.iterrows():
        is_priority = str(r["issue_type"]) == "priority_flagged"
        pos_ex = float(r["positive_excess_returns"]) if pd.notna(r["positive_excess_returns"]) else 0.0
        strength = str(r["evidence_strength"])
        if not is_priority and not (strength in ("Strong Supporting Evidence", "Moderate Supporting Evidence") and pos_ex >= 3.0):
            continue

        rec_rows.append({
            "recommendation_id": f"REC-{rec_seq:04d}",
            "issue_id": r["issue_id"],
            "issue_type": r["issue_type"],
            "priority": r["priority"],
            "evidence_strength": strength,
            "dimension": r["canonical_dimension"],
            "segment": r["canonical_segment"],
            "probable_driver": r["probable_driver"],
            "supporting_evidence": (
                f"rate={r['curr_return_rate_pct']:.2f}% vs {r['hist_return_rate_pct']:.2f}% "
                f"(diff={r['diff_pp']:+.2f} pp, excess={r['excess_returns']:+.2f}, "
                f"orig_reason='{r['top_original_reason']}' {r['top_original_reason_share_pct']:.1f}%)"
            ),
            "recommended_investigation": r["recommended_investigation"],
            "recommended_action": r["recommended_action"],
            "expected_benefit": r["expected_benefit"],
            "functional_owner": r["functional_owner"],
            "confirmed_root_cause": r["confirmed_root_cause"],
        })
        rec_seq += 1

    return pd.DataFrame(rec_rows)


# ---------------------------------------------------------------------------
# 18. Validation
# ---------------------------------------------------------------------------

def validate_root_cause_results(
    findings_df: pd.DataFrame,
    contrib_df: pd.DataFrame,
    recs_df: pd.DataFrame,
    detections_df: pd.DataFrame,
) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(lbl: str, ok: bool, det: str) -> None:
        checks.append((lbl, ok, det))

    add("Canonical issue IDs unique", int(findings_df["issue_id"].duplicated().sum()) == 0, f"issues={len(findings_df)}")

    # Verify all flagged original anomaly IDs preserved across findings
    expected_ids = set(detections_df.loc[detections_df["is_anomaly_flagged"], "anomaly_id"].astype(str))
    preserved_ids: set[str] = set()
    for val in findings_df["original_anomaly_ids"].fillna(""):
        for tok in [t.strip() for t in str(val).split(",") if t.strip()]:
            preserved_ids.add(tok)
    add("All original flagged anomaly IDs preserved", expected_ids == preserved_ids, f"preserved={len(preserved_ids)}/{len(expected_ids)}")

    # Verify no duplicate physical sku_canonical rows
    sku_rows = findings_df[findings_df["canonical_dimension"] == "sku_canonical"]
    add("Duplicate sku / brand_sku consolidated cleanly", int(sku_rows["sku"].duplicated().sum()) == 0, f"unique_skus={len(sku_rows)}")

    # Verify completed + open == curr_returned_x1
    bad_ret = int((findings_df["curr_completed_returns"] + findings_df["curr_open_returns"] != findings_df["curr_returned_x1"]).sum())
    add("Completed + open returns reconcile", bad_ret == 0, f"violations={bad_ret}")

    # Verify no causal overclaim ("confirmed") in confirmed_root_cause
    all_unverified = bool(findings_df["confirmed_root_cause"].str.contains("Unverified", case=False).all())
    add("Confirmed root cause remains Unverified", all_unverified, f"rows={len(findings_df)}")

    # Verify recommendations linked to valid issue_ids
    valid_issues = set(findings_df["issue_id"])
    bad_links = int((~recs_df["issue_id"].isin(valid_issues)).sum()) if not recs_df.empty else 0
    add("All recommendations linked to valid issue IDs", bad_links == 0, f"recs={len(recs_df)}, bad_links={bad_links}")

    # Verify non-overlapping partition shares <= 100.1%
    if not contrib_df.empty:
        part_sums = contrib_df.groupby(["issue_id", "dimension"])["share_of_positive_excess_pct"].sum()
        bad_part = int((part_sums > 100.1).sum())
        add("Non-overlapping contributor partition shares <= 100%", bad_part == 0, f"partitions={len(part_sums)}, violations={bad_part}")

    # Verify no forbidden customer-fraud or COD-ban recommendations
    rec_text = " ".join(recs_df["recommended_action"].astype(str).tolist()).lower() if not recs_df.empty else ""
    safe_recs = ("ban cod" not in rec_text) and ("block customer" not in rec_text) and ("fraud" not in rec_text)
    add("Recommendations avoid punitive/fraud overclaims", safe_recs, f"checked={len(recs_df)}")

    return checks


# ---------------------------------------------------------------------------
# Report Generation & CLI Runner
# ---------------------------------------------------------------------------

def _df_md(df: pd.DataFrame, max_rows: int | None = None) -> str:
    if df.empty:
        return "(no records)"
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
                cells.append(str(v).replace("|", "\\|"))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_rca_report(
    meta: dict[str, Any],
    b_cfg: dict[str, Any],
    hist_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    findings_df: pd.DataFrame,
    contrib_df: pd.DataFrame,
    recs_df: pd.DataFrame,
    checks: list[tuple[str, bool, str]],
    test_note: str = "Run `.\\.venv\\Scripts\\pytest.exe tests/test_root_cause_analysis.py -v` for automated test results.",
) -> None:
    n_flagged = int((findings_df["issue_type"] == "priority_flagged").sum())
    n_sig_only = int((findings_df["issue_type"] == "signal_only").sum())
    n_merged = int(findings_df["duplicate_count_merged"].sum() - len(findings_df))

    # Platform-wide non-overlapping dimensional analyses for Sections E–L
    sku_all = analyse_sku_contributors(hist_df, curr_df)
    style_all = analyse_style_contributors(hist_df, curr_df)
    size_all = analyse_size_patterns(hist_df, curr_df)
    reason_all = analyse_return_reasons(curr_df)
    geo_all = analyse_geographic_patterns(hist_df, curr_df)
    wh_all = analyse_warehouse_patterns(hist_df, curr_df)
    cust_all = analyse_customer_patterns(hist_df, curr_df)
    pay_all = analyse_payment_patterns(hist_df, curr_df)

    # Top issues by excess returns (non-overlapping note explicitly attached!)
    top_issues = findings_df.sort_values("positive_excess_returns", ascending=False).head(15)
    sig_only_sku = findings_df[(findings_df["issue_type"] == "signal_only") & (findings_df["canonical_dimension"] == "sku_canonical")].sort_values("positive_excess_returns", ascending=False).head(10)

    val_lines = ["| # | Check | Result | Details |", "| ---: | --- | --- | --- |"]
    for i, (lbl, ok, det) in enumerate(checks, start=1):
        val_lines.append(f"| {i} | {lbl} | {'PASS' if ok else 'FAIL'} | `{det}` |")

    ev_dist = findings_df["evidence_strength"].value_counts().to_dict()
    ev_md = "\n".join(f"| `{k}` | {v} |" for k, v in ev_dist.items())

    report = f"""# Returns Radar — Root Cause Analysis & Business Recommendations Report

**Phase:** 09 — Root Cause Analysis and Business Recommendations  
**Config:** `config/root_cause_config.json` (zero hardcoded entity/scenario names)  
**Engine:** `src/root_cause_analysis.py`  
**Outputs:** `data/processed/root_cause_findings.csv`, `data/processed/root_cause_contributors.csv`, `data/processed/root_cause_evidence.csv`, `data/processed/business_recommendations.csv`

> **Synthetic Data & Causality Disclaimer:** All results come from **synthetic, anonymised e-commerce data** and do **not** represent actual Myntra data. Correlations, dominant return reasons, and probable operational explanations are **not confirmed root causes** (`confirmed_root_cause = Unverified` pending independent operational investigation).

---

## A. Executive Summary

- **Canonical business issues investigated:** **`{len(findings_df)}`** (`{n_flagged}` priority-flagged + `{n_sig_only}` signal-only; `{n_merged}` duplicate `sku`/`brand_sku` alerts consolidated while preserving all original `anomaly_id`s).
- **Evidence-linked recommendations generated:** **`{len(recs_df)}`** (functional owners only — zero invented employee names, zero punitive customer or COD restrictions).
- **Monitoring window:** `delivered_date > {b_cfg['baseline_end_date']}` (`{len(curr_df):,}` mature delivered items vs `{len(hist_df):,}` historical baseline items; `observation_window_days = {meta['observation_window_days']}` from `dataset_metadata`).

---

## B. Methodology

- **Generic ingestion:** Consumes both priority-flagged Phase 08 anomalies (`Critical`, `High Priority`, `Watchlist`) and method signal-only findings without altering Phase 08 thresholds.
- **Physical-grain consolidation:** Deduplicates `sku` + `brand_sku` into `sku_canonical` while preserving all original `anomaly_id`s, dimensions, and detection methods.
- **Excess returns:** `expected = curr_delivered_n1 × benchmark_rate`, `excess = actual - expected`, `positive_excess = max(0, excess)`. Overlapping dimensions (`brand`, `sku`, `warehouse`, `city`) are **never summed together**.
- **Original-reason preservation:** Evaluates `return_reason` (6 categories), `return_reason_original` (separating `Late Delivery / Logistics` from `Changed Mind` inside `Other`), and `return_subreason`.

---

## C. Investigated Anomalies & D. Consolidated Business Issues

- Total Phase 08 priority-flagged rows consolidated: `32` → **`{n_flagged}`** canonical priority-flagged issues.
- Total signal-only rows consolidated: `125` → **`{n_sig_only}`** canonical signal-only issues.

### Top 15 Canonical Issues Ranked by Positive Excess Returns

{_df_md(top_issues[['issue_id', 'issue_type', 'priority', 'canonical_dimension', 'canonical_segment', 'curr_delivered_n1', 'curr_returned_x1', 'expected_returns', 'excess_returns', 'diff_pp', 'top_original_reason', 'evidence_strength']])}

*(Note: Individual issues span overlapping dimensions; do NOT sum `excess_returns` across rows.)*

### Notable Signal-Only SKU Findings (Retained Without Upgrading Priority)

{_df_md(sig_only_sku[['issue_id', 'canonical_segment', 'hist_delivered_n0', 'hist_return_rate_pct', 'curr_delivered_n1', 'curr_return_rate_pct', 'excess_returns', 'z_score', 'top_original_reason', 'supplemental_note']])}

---

## E. SKU-Level Analysis (Monitoring Period vs Historical Baseline — Top 10 by Excess Returns)

{_df_md(sku_all[['contributor_key', 'brand', 'style_id', 'hist_delivered_n0', 'benchmark_rate_pct', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'expected_returns', 'positive_excess_returns', 'share_of_positive_excess_pct', 'dominant_original_reason']], max_rows=10)}

---

## F. Style-Level Analysis (Top 10 by Positive Excess Returns)

{_df_md(style_all[['contributor_key', 'sku_count', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'expected_returns', 'positive_excess_returns', 'share_of_positive_excess_pct', 'dominant_original_reason']], max_rows=10)}

---

## G. Size-Level Analysis (Top 10 by Positive Excess Returns)

{_df_md(size_all[['contributor_key', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'positive_excess_returns', 'size_fit_reason_share_pct', 'dominant_original_reason']], max_rows=10)}

---

## H. Return Reason Analysis (Standardised, Original & Subreasons — Monitoring Period)

### Standardised 6 Categories

{_df_md(reason_all['standardised'])}

### Original Unmapped Categories (Surfacing `Late Delivery / Logistics` vs `Changed Mind`)

{_df_md(reason_all['original'])}

### Top 10 Detailed Subreasons

{_df_md(reason_all['subreason'], max_rows=10)}

---

## I. Geographic Analysis (Monitoring Period — Cities & Top Pincodes)

### Cities (12)

{_df_md(geo_all['city'][['contributor_key', 'hist_delivered_n0', 'benchmark_rate_pct', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'positive_excess_returns', 'share_of_positive_excess_pct', 'dominant_original_reason']])}

### Top 10 Pincodes by Positive Excess Returns

{_df_md(geo_all['pincode'][['contributor_key', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'positive_excess_returns', 'dominant_original_reason']], max_rows=10)}

---

## J. Warehouse Analysis (Monitoring Period — No Unverified Supplier Claims)

{_df_md(wh_all[['contributor_key', 'hist_delivered_n0', 'benchmark_rate_pct', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'positive_excess_returns', 'quality_returns', 'damaged_returns', 'wrong_product_returns', 'dominant_original_reason']])}

---

## K. Customer Analysis (Anonymised Segments Only — No Fraud Labels)

{_df_md(cust_all[['dimension', 'contributor_key', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'benchmark_rate_pct', 'excess_returns', 'dominant_original_reason']])}

---

## L. Payment Mode Analysis (Descriptive — No Causal Claim or COD Restriction)

{_df_md(pay_all[['contributor_key', 'hist_delivered_n0', 'benchmark_rate_pct', 'curr_delivered_n1', 'curr_returned_x1', 'curr_return_rate_pct', 'excess_returns', 'diff_pp', 'dominant_original_reason']])}

---

## M. Excess Return Contribution

Shares (`share_of_positive_excess_pct`) are calculated strictly **within each non-overlapping dimension partition** (`sku`, `style`, `size`, `city`, `pincode`, `warehouse`, `customer_cohort`, `customer_return_band`, `payment_mode`). Cross-dimension sums are intentionally prohibited to avoid double-counting identical physical returns.

---

## N. Probable Root Causes (Priority-Flagged Issues — Top 15)

{_df_md(findings_df[findings_df['issue_type'] == 'priority_flagged'][['issue_id', 'priority', 'canonical_segment', 'concentration_pattern', 'top_original_reason', 'probable_driver', 'evidence_strength', 'confirmed_root_cause']], max_rows=15)}

---

## O. Business Recommendations (Top 20 Evidence-Linked Actions)

{_df_md(recs_df[['recommendation_id', 'issue_id', 'priority', 'evidence_strength', 'segment', 'recommended_action', 'functional_owner']], max_rows=20)}

*(Full recommendation register saved to `data/processed/business_recommendations.csv`.)*

---

## P. Evidence Strength Assessment

| Evidence Strength | Canonical Issues |
| --- | ---: |
{ev_md}

---

## Q. Limitations

1. **Correlation vs causation:** Statistical concentration and dominant return reasons do not confirm operational root causes.
2. **No supplier data:** The dataset contains `warehouse_id` only; supplier-level hypotheses cannot be tested directly.
3. **Synthetic data:** Findings reflect simulated e-commerce records, not actual Myntra performance.
4. **Overlapping dimensions:** Excess returns across `brand`, `sku`, `warehouse`, and `city` represent overlapping slices of the same orders and cannot be summed.
5. **Sparse historical self-baselines:** Short 36-day SKU baselines reduce statistical power; supplemental parent-category z-scores are logged separately in `root_cause_evidence.csv`.

---

## R. Validation Results

| # | Check | Result | Details |
| ---: | --- | --- | --- |
{chr(10).join(val_lines[2:])}

### Automated Tests (`tests/test_root_cause_analysis.py`)

{test_note}
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def run_rca_pipeline(save_outputs: bool = True) -> dict[str, Any]:
    cfg = load_root_cause_config()
    inputs = load_root_cause_inputs()
    obs_days = int(inputs["meta"]["observation_window_days"])
    b_end = str(inputs["baseline_config"]["baseline_end_date"])

    hist_df, curr_df = prepare_investigation_dataset(inputs["cleaned_df"], b_end, obs_days)
    issues_df = consolidate_business_issues(
        inputs["detections_df"],
        inputs["signals_df"],
        include_signal_only=bool(cfg["include_signal_only_findings"]),
    )
    findings_df, contrib_df, evidence_df = identify_probable_root_causes(issues_df, hist_df, curr_df, cfg)
    recs_df = generate_business_recommendations(findings_df)
    checks = validate_root_cause_results(findings_df, contrib_df, recs_df, inputs["detections_df"])

    if save_outputs:
        FINDINGS_CSV.parent.mkdir(parents=True, exist_ok=True)
        findings_df.to_csv(FINDINGS_CSV, index=False, encoding="utf-8")
        contrib_df.to_csv(CONTRIBUTORS_CSV, index=False, encoding="utf-8")
        evidence_df.to_csv(EVIDENCE_CSV, index=False, encoding="utf-8")
        recs_df.to_csv(RECOMMENDATIONS_CSV, index=False, encoding="utf-8")
        write_rca_report(inputs["meta"], inputs["baseline_config"], hist_df, curr_df, findings_df, contrib_df, recs_df, checks)

    return {
        "cfg": cfg,
        "inputs": inputs,
        "hist_df": hist_df,
        "curr_df": curr_df,
        "findings": findings_df,
        "contributors": contrib_df,
        "evidence": evidence_df,
        "recommendations": recs_df,
        "checks": checks,
    }


def main() -> int:
    res = run_rca_pipeline(save_outputs=True)
    f = res["findings"]
    c = res["contributors"]
    e = res["evidence"]
    r = res["recommendations"]
    checks = res["checks"]
    failed = [x for x in checks if not x[1]]

    print("=== ROOT CAUSE ANALYSIS SUMMARY ===")
    print(f"Canonical issues: {len(f)} (priority_flagged={int((f['issue_type']=='priority_flagged').sum())}, signal_only={int((f['issue_type']=='signal_only').sum())})")
    print(f"Duplicate rows merged: {int(f['duplicate_count_merged'].sum() - len(f))}")
    print("Evidence strength:", f["evidence_strength"].value_counts().to_dict())
    print(f"Contributors rows: {len(c)} | Evidence rows: {len(e)} | Recommendations: {len(r)}")
    print(f"Validation checks: {len(checks) - len(failed)}/{len(checks)} PASS")
    if failed:
        print(f"FAILED: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
