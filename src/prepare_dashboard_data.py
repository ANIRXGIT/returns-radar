"""Prepare curated star-schema CSV datasets for Power BI (Phase 10).

Reads upstream Phase 03–09 outputs strictly read-only, builds 6 dimension
tables and 9 fact tables under dashboard/data/, validates primary keys,
foreign-key integrity, row counts, null handling, and absence of PII, and
writes reports/dashboard_data_report.md.

Does NOT modify any upstream CSV, SQLite database, or analytical engine.
All data is synthetic and anonymised; does not represent actual Myntra data.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from metrics import CLEANED_CSV, DB_PATH, load_cleaned_data, load_metadata  # noqa: E402

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DASHBOARD_DATA_DIR = PROJECT_ROOT / "dashboard" / "data"
DATA_REPORT_PATH = PROJECT_ROOT / "reports" / "dashboard_data_report.md"


def _date_key(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, format="%Y-%m-%d", errors="coerce")
    return dt.dt.strftime("%Y%m%d").astype("Int64") if dt.isna().any() else dt.dt.strftime("%Y%m%d").astype(int)


def build_dimensions(df: pd.DataFrame, data_as_of_date: str) -> dict[str, pd.DataFrame]:
    """Build 6 clean dimension tables from cleaned_orders.csv."""
    btypes = sorted(df["business_type"].unique().tolist())
    dim_business_type = pd.DataFrame({
        "business_type_key": range(1, len(btypes) + 1),
        "business_type": btypes,
    })
    bt_map = dict(zip(dim_business_type["business_type"], dim_business_type["business_type_key"]))

    brand_src = df[["brand", "business_type", "category"]].drop_duplicates().sort_values("brand").reset_index(drop=True)
    dim_brand = pd.DataFrame({
        "brand_key": range(1, len(brand_src) + 1),
        "brand": brand_src["brand"],
        "business_type": brand_src["business_type"],
        "primary_category": brand_src["category"],
        "business_type_key": brand_src["business_type"].map(bt_map),
    })
    br_map = dict(zip(dim_brand["brand"], dim_brand["brand_key"]))

    prod_src = (
        df[["sku", "style_id", "category", "subcategory", "brand", "business_type"]]
        .drop_duplicates()
        .sort_values("sku")
        .reset_index(drop=True)
    )
    dim_product = prod_src.copy()
    dim_product.insert(0, "sku_key", range(1, len(dim_product) + 1))
    dim_product["brand_key"] = dim_product["brand"].map(br_map)
    dim_product["business_type_key"] = dim_product["business_type"].map(bt_map)

    geo_src = df[["pincode", "city"]].drop_duplicates().sort_values(["city", "pincode"]).reset_index(drop=True)
    dim_geography = geo_src.copy()
    dim_geography.insert(0, "pincode_key", range(1, len(dim_geography) + 1))

    whs = sorted(df["warehouse_id"].unique().tolist())
    dim_warehouse = pd.DataFrame({
        "warehouse_key": range(1, len(whs) + 1),
        "warehouse_id": whs,
    })

    # Contiguous calendar from earliest order_date through DATA_AS_OF_DATE
    min_dt = pd.to_datetime(df["order_date"], format="%Y-%m-%d").min()
    max_dt = pd.Timestamp(data_as_of_date)
    all_dates = pd.date_range(min_dt, max_dt, freq="D")
    dim_date = pd.DataFrame({
        "date_key": all_dates.strftime("%Y%m%d").astype(int),
        "date": all_dates.strftime("%Y-%m-%d"),
        "year": all_dates.year,
        "month_num": all_dates.month,
        "month_name": all_dates.strftime("%B"),
        "year_month": all_dates.strftime("%Y-%m"),
        "week_num_iso": all_dates.isocalendar().week.astype(int).to_numpy(),
        "year_week_monday": all_dates.strftime("%Y-W%W"),
        "day_of_week": all_dates.day_of_week + 1,  # 1=Monday .. 7=Sunday
        "day_name": all_dates.strftime("%A"),
        "is_weekend": (all_dates.day_of_week >= 5).astype(int),
    })

    return {
        "DimBusinessType": dim_business_type,
        "DimBrand": dim_brand,
        "DimProduct": dim_product,
        "DimGeography": dim_geography,
        "DimWarehouse": dim_warehouse,
        "DimDate": dim_date,
    }


def build_fact_order_items(
    df: pd.DataFrame,
    dims: dict[str, pd.DataFrame],
    observation_window_days: int,
) -> pd.DataFrame:
    """Build grain-preserving FactOrderItems table (10,000 rows, 1 row per order_item_id)."""
    bt_map = dict(zip(dims["DimBusinessType"]["business_type"], dims["DimBusinessType"]["business_type_key"]))
    br_map = dict(zip(dims["DimBrand"]["brand"], dims["DimBrand"]["brand_key"]))
    sku_map = dict(zip(dims["DimProduct"]["sku"], dims["DimProduct"]["sku_key"]))
    pin_map = dict(zip(dims["DimGeography"]["pincode"].astype(str), dims["DimGeography"]["pincode_key"]))
    wh_map = dict(zip(dims["DimWarehouse"]["warehouse_id"], dims["DimWarehouse"]["warehouse_key"]))

    elig = df["is_eligible_delivered"]
    is_elig = elig if elig.dtype == bool else (pd.to_numeric(elig, errors="coerce").fillna(0).astype(int) == 1)
    is_mature = is_elig & (df["cohort_maturity_status"] == "Mature")
    deliv_ts = pd.to_datetime(df["delivered_date"], format="%Y-%m-%d", errors="coerce")
    ret_ts = pd.to_datetime(df["return_initiated_date"], format="%Y-%m-%d", errors="coerce")
    in_window = is_mature & ret_ts.notna() & (ret_ts <= deliv_ts + pd.Timedelta(days=int(observation_window_days)))

    fact = pd.DataFrame({
        "order_item_id": df["order_item_id"],
        "order_id": df["order_id"],
        "order_date_key": _date_key(df["order_date"]),
        "order_date": df["order_date"],
        "shipped_date_key": _date_key(df["shipped_date"]),
        "delivered_date_key": _date_key(df["delivered_date"]),
        "delivered_date": df["delivered_date"],
        "return_initiated_date_key": _date_key(df["return_initiated_date"]),
        "return_initiated_date": df["return_initiated_date"],
        "return_completed_date_key": _date_key(df["return_completed_date"]),
        "brand_key": df["brand"].map(br_map).astype(int),
        "business_type_key": df["business_type"].map(bt_map).astype(int),
        "sku_key": df["sku"].map(sku_map).astype(int),
        "pincode_key": df["pincode"].astype(str).map(pin_map).astype(int),
        "warehouse_key": df["warehouse_id"].map(wh_map).astype(int),
        "size": df["size"],
        "customer_id": df["customer_id"],
        "customer_cohort": df["customer_cohort"],
        "customer_return_band": df["customer_return_band"],
        "payment_mode": df["payment_mode"],
        "item_value": df["item_value"].round(2),
        "discount": df["discount"].round(2),
        "quantity": df["quantity"].astype(int),
        "delivery_status": df["delivery_status"],
        "return_status": df["return_status"],
        "return_reason": df["return_reason"],
        "return_reason_original": df["return_reason_original"],
        "return_subreason": df["return_subreason"],
        "is_eligible_delivered": is_elig.astype(int),
        "cohort_maturity_status": df["cohort_maturity_status"],
        "is_mature_delivered": is_mature.astype(int),
        "returned_in_30d_flag": in_window.astype(int),
        "completed_in_30d_flag": (in_window & (df["return_status"] == "Returned")).astype(int),
        "open_in_30d_flag": (in_window & (df["return_status"] == "Return Initiated")).astype(int),
    })
    return fact


def build_analytical_facts(processed_dir: Path = PROCESSED_DIR) -> dict[str, pd.DataFrame]:
    """Build 8 analytical fact tables preserving source provenance and explicit PKs."""
    bm = pd.read_csv(processed_dir / "baseline_metrics.csv")
    bm.insert(0, "baseline_metric_id", range(1, len(bm) + 1))

    ad_df = pd.read_csv(processed_dir / "anomaly_detections.csv", dtype={"pincode": str})
    ad_df.insert(0, "segment_record_id", range(1, len(ad_df) + 1))

    sig = pd.read_csv(processed_dir / "anomaly_signals.csv")
    sig.insert(0, "signal_id", range(1, len(sig) + 1))

    rc_issues = pd.read_csv(processed_dir / "root_cause_findings.csv", dtype={"pincode": str})

    rc_contrib = pd.read_csv(processed_dir / "root_cause_contributors.csv")
    rc_contrib.insert(0, "contributor_record_id", range(1, len(rc_contrib) + 1))

    rc_ev = pd.read_csv(processed_dir / "root_cause_evidence.csv")
    rc_ev.insert(0, "evidence_id", range(1, len(rc_ev) + 1))

    recs = pd.read_csv(processed_dir / "business_recommendations.csv")

    rolling = pd.read_csv(processed_dir / "rolling_anomaly_metrics.csv")
    rolling.insert(0, "delivered_date_key", _date_key(rolling["delivered_date"]))

    return {
        "FactBaselineMetrics": bm,
        "FactAnomalies": ad_df,
        "FactAnomalySignals": sig,
        "FactRootCauseIssues": rc_issues,
        "FactRootCauseContributors": rc_contrib,
        "FactRootCauseEvidence": rc_ev,
        "FactBusinessRecommendations": recs,
        "FactRollingMetrics": rolling,
    }


def validate_dashboard_tables(tables: dict[str, pd.DataFrame]) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(lbl: str, ok: bool, det: str) -> None:
        checks.append((lbl, ok, det))

    pk_map = {
        "DimBusinessType": "business_type_key",
        "DimBrand": "brand_key",
        "DimProduct": "sku_key",
        "DimGeography": "pincode_key",
        "DimWarehouse": "warehouse_key",
        "DimDate": "date_key",
        "FactOrderItems": "order_item_id",
        "FactBaselineMetrics": "baseline_metric_id",
        "FactAnomalies": "segment_record_id",
        "FactAnomalySignals": "signal_id",
        "FactRootCauseIssues": "issue_id",
        "FactRootCauseContributors": "contributor_record_id",
        "FactRootCauseEvidence": "evidence_id",
        "FactBusinessRecommendations": "recommendation_id",
        "FactRollingMetrics": "delivered_date_key",
    }

    pk_ok = True
    pk_bad: list[str] = []
    for tname, pk_col in pk_map.items():
        tdf = tables[tname]
        if tdf[pk_col].isna().any() or tdf[pk_col].duplicated().any():
            pk_ok = False
            pk_bad.append(tname)
    add("All 15 tables have unique non-null primary keys", pk_ok, f"tables={len(pk_map)}, bad={pk_bad}")

    # Referential integrity checks
    foi = tables["FactOrderItems"]
    fk_checks = [
        ("FactOrderItems.brand_key -> DimBrand", foi["brand_key"].isin(tables["DimBrand"]["brand_key"]).all()),
        ("FactOrderItems.business_type_key -> DimBusinessType", foi["business_type_key"].isin(tables["DimBusinessType"]["business_type_key"]).all()),
        ("FactOrderItems.sku_key -> DimProduct", foi["sku_key"].isin(tables["DimProduct"]["sku_key"]).all()),
        ("FactOrderItems.pincode_key -> DimGeography", foi["pincode_key"].isin(tables["DimGeography"]["pincode_key"]).all()),
        ("FactOrderItems.warehouse_key -> DimWarehouse", foi["warehouse_key"].isin(tables["DimWarehouse"]["warehouse_key"]).all()),
        ("FactOrderItems.order_date_key -> DimDate", foi["order_date_key"].isin(tables["DimDate"]["date_key"]).all()),
        ("FactOrderItems.delivered_date_key -> DimDate", foi["delivered_date_key"].dropna().isin(tables["DimDate"]["date_key"]).all()),
        ("FactOrderItems.return_initiated_date_key -> DimDate", foi["return_initiated_date_key"].dropna().isin(tables["DimDate"]["date_key"]).all()),
        ("FactRollingMetrics.delivered_date_key -> DimDate", tables["FactRollingMetrics"]["delivered_date_key"].isin(tables["DimDate"]["date_key"]).all()),
        ("FactRootCauseContributors.issue_id -> FactRootCauseIssues", tables["FactRootCauseContributors"]["issue_id"].isin(tables["FactRootCauseIssues"]["issue_id"]).all()),
        ("FactRootCauseEvidence.issue_id -> FactRootCauseIssues", tables["FactRootCauseEvidence"]["issue_id"].isin(tables["FactRootCauseIssues"]["issue_id"]).all()),
        ("FactBusinessRecommendations.issue_id -> FactRootCauseIssues", tables["FactBusinessRecommendations"]["issue_id"].isin(tables["FactRootCauseIssues"]["issue_id"]).all()),
    ]
    bad_fks = [name for name, ok in fk_checks if not ok]
    add("Referential integrity across all declared relationships", len(bad_fks) == 0, f"checked={len(fk_checks)}, failed={bad_fks}")

    # PII check on FactOrderItems
    cust_ok = bool(foi["customer_id"].str.fullmatch(r"CUST-\d{5}").all())
    email_pat = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    bad_email = False
    for col in foi.select_dtypes(include=["object", "string"]).columns:
        if foi[col].dropna().astype(str).str.contains(email_pat, regex=True).any():
            bad_email = True
            break
    add("No customer PII exposed", cust_ok and not bad_email, f"cust_anonymised={cust_ok}, emails={bad_email}")

    # KPI parity check on FactOrderItems
    orders = int(foi["order_id"].nunique())
    items = int(len(foi))
    elig = int(foi["is_eligible_delivered"].sum())
    mature = int(foi["is_mature_delivered"].sum())
    ret30 = int(foi["returned_in_30d_flag"].sum())
    rate = round(100.0 * ret30 / mature, 2)
    add(
        "FactOrderItems KPI reconciliation",
        (items == 10_000 and orders == 6_981 and elig == 8_916 and mature == 8_508 and ret30 == 1_349 and rate == 15.86),
        f"orders={orders}, items={items}, elig={elig}, mature={mature}, ret30={ret30}, rate={rate}%",
    )
    return checks


def write_data_report(tables: dict[str, pd.DataFrame], checks: list[tuple[str, bool, str]], meta: dict[str, Any]) -> None:
    grains = {
        "DimBusinessType": ("business_type_key", "One row per sourcing model (4 rows)"),
        "DimBrand": ("brand_key", "One row per synthetic brand (10 rows)"),
        "DimProduct": ("sku_key", "One row per SKU / style / category (80 rows)"),
        "DimGeography": ("pincode_key", "One row per 6-digit pincode and city (36 rows)"),
        "DimWarehouse": ("warehouse_key", "One row per fulfillment warehouse (5 rows)"),
        "DimDate": ("date_key", f"Contiguous calendar through {meta['data_as_of_date']}"),
        "FactOrderItems": ("order_item_id", "One row per order line item (transaction grain)"),
        "FactBaselineMetrics": ("baseline_metric_id", "One row per baseline dimension & segment"),
        "FactAnomalies": ("segment_record_id", "One row per evaluated/tracked segment across 11 dims"),
        "FactAnomalySignals": ("signal_id", "One row per detection-method audit signal"),
        "FactRootCauseIssues": ("issue_id", "One row per canonical consolidated business issue"),
        "FactRootCauseContributors": ("contributor_record_id", "One row per (issue_id, dimension, contributor_key)"),
        "FactRootCauseEvidence": ("evidence_id", "One row per supporting evidence observation"),
        "FactBusinessRecommendations": ("recommendation_id", "One row per evidence-linked recommendation"),
        "FactRollingMetrics": ("delivered_date_key", "One row per calendar delivered_date (7d rolling cohort)"),
    }
    t_rows = ["| Table | Type | Rows | Columns | Primary Key | Grain |", "| --- | --- | ---: | ---: | --- | --- |"]
    for name, df in tables.items():
        ttype = "Dimension" if name.startswith("Dim") else "Fact"
        pk, grain = grains[name]
        t_rows.append(f"| `{name}.csv` | {ttype} | {len(df):,} | {len(df.columns)} | `{pk}` | {grain} |")

    v_rows = ["| # | Check | Result | Details |", "| ---: | --- | --- | --- |"]
    for i, (lbl, ok, det) in enumerate(checks, start=1):
        v_rows.append(f"| {i} | {lbl} | {'PASS' if ok else 'FAIL'} | `{det}` |")

    report = f"""# Returns Radar — Dashboard Data Preparation Report

**Phase:** 10 — Power BI Dashboard Development (Data Package)  
**Script:** `src/prepare_dashboard_data.py`  
**Output Directory:** `dashboard/data/`  
**Observation Window Metadata:** `data_as_of_date = {meta['data_as_of_date']}`, `observation_window_days = {meta['observation_window_days']}`

> **Synthetic Data Disclaimer:** All curated tables contain **synthetic, anonymised e-commerce data** — not actual Myntra data. No customer PII or fabricated intervention/impact outcomes are included.

---

## 1. Curated Star-Schema Tables (15 Tables)

{chr(10).join(t_rows)}

---

## 2. Validation Results

{chr(10).join(v_rows)}
"""
    DATA_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_REPORT_PATH.write_text(report, encoding="utf-8")


def prepare_all_dashboard_data(save_outputs: bool = True) -> tuple[dict[str, pd.DataFrame], list[tuple[str, bool, str]], dict[str, Any]]:
    meta = load_metadata(db_path=DB_PATH)
    cleaned_df = load_cleaned_data(CLEANED_CSV)
    dims = build_dimensions(cleaned_df, data_as_of_date=str(meta["data_as_of_date"]))
    fact_order_items = build_fact_order_items(cleaned_df, dims, observation_window_days=int(meta["observation_window_days"]))
    other_facts = build_analytical_facts(PROCESSED_DIR)

    tables: dict[str, pd.DataFrame] = {}
    tables.update(dims)
    tables["FactOrderItems"] = fact_order_items
    tables.update(other_facts)

    checks = validate_dashboard_tables(tables)

    if save_outputs:
        DASHBOARD_DATA_DIR.mkdir(parents=True, exist_ok=True)
        for name, tdf in tables.items():
            tdf.to_csv(DASHBOARD_DATA_DIR / f"{name}.csv", index=False, encoding="utf-8")
        write_data_report(tables, checks, meta)

    return tables, checks, meta


def main() -> int:
    tables, checks, _ = prepare_all_dashboard_data(save_outputs=True)
    failed = [c for c in checks if not c[1]]
    print(f"Prepared {len(tables)} curated Power BI CSV tables -> {DASHBOARD_DATA_DIR}")
    for name, tdf in tables.items():
        print(f"  - {name}.csv: {len(tdf):,} rows x {len(tdf.columns)} cols")
    print(f"Validation checks: {len(checks) - len(failed)}/{len(checks)} PASS")
    if failed:
        print(f"FAILED: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
