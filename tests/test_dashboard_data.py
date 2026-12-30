"""Automated pytest suite for Phase 10 Power BI dashboard data package."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import prepare_dashboard_data as pdd  # noqa: E402
from metrics import CLEANED_CSV, DB_PATH, calculate_executive_metrics, load_cleaned_data, load_metadata  # noqa: E402

REQUIRED_TABLES = [
    "DimBusinessType", "DimBrand", "DimProduct", "DimGeography", "DimWarehouse", "DimDate",
    "FactOrderItems", "FactBaselineMetrics", "FactAnomalies", "FactAnomalySignals",
    "FactRootCauseIssues", "FactRootCauseContributors", "FactRootCauseEvidence",
    "FactBusinessRecommendations", "FactRollingMetrics",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


@pytest.fixture(scope="module")
def tables() -> dict[str, pd.DataFrame]:
    return {name: pd.read_csv(pdd.DASHBOARD_DATA_DIR / f"{name}.csv") for name in REQUIRED_TABLES}


# 1. Required files exist (plus theme JSON)
def test_required_dashboard_files_exist() -> None:
    for name in REQUIRED_TABLES:
        assert (pdd.DASHBOARD_DATA_DIR / f"{name}.csv").exists()
    theme_path = PROJECT_ROOT / "dashboard" / "returns_radar_theme.json"
    assert theme_path.exists()
    theme = json.loads(theme_path.read_text(encoding="utf-8"))
    assert "dataColors" in theme and len(theme["dataColors"]) >= 6


# 2–3. Required columns & valid data types
def test_required_columns_and_dtypes(tables: dict[str, pd.DataFrame]) -> None:
    foi = tables["FactOrderItems"]
    for col in ("order_item_id", "order_id", "brand_key", "sku_key", "pincode_key",
                "warehouse_key", "order_date_key", "item_value", "discount", "quantity",
                "is_eligible_delivered", "is_mature_delivered", "returned_in_30d_flag"):
        assert col in foi.columns
    assert pd.api.types.is_numeric_dtype(foi["item_value"])
    assert pd.api.types.is_integer_dtype(foi["quantity"])
    assert set(foi["is_eligible_delivered"].unique()) == {0, 1}
    assert set(foi["returned_in_30d_flag"].unique()) == {0, 1}


# 4–5. Unique primary keys & valid foreign keys
def test_primary_keys_and_foreign_keys(tables: dict[str, pd.DataFrame]) -> None:
    _, checks, _ = pdd.prepare_all_dashboard_data(save_outputs=False)
    for lbl, ok, det in checks:
        assert ok, f"Check failed: {lbl} ({det})"


# 6. Row counts reconcile with source artifacts
def test_row_counts_reconcile(tables: dict[str, pd.DataFrame]) -> None:
    assert len(tables["FactOrderItems"]) == 10_000
    assert len(tables["DimBrand"]) == 10
    assert len(tables["DimBusinessType"]) == 4
    assert len(tables["DimProduct"]) == 80
    assert len(tables["DimGeography"]) == 36
    assert len(tables["DimWarehouse"]) == 5
    assert len(tables["FactBaselineMetrics"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "baseline_metrics.csv"))
    assert len(tables["FactAnomalies"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "anomaly_detections.csv"))
    assert len(tables["FactAnomalySignals"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "anomaly_signals.csv"))
    assert len(tables["FactRootCauseIssues"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "root_cause_findings.csv"))
    assert len(tables["FactRootCauseContributors"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "root_cause_contributors.csv"))
    assert len(tables["FactRootCauseEvidence"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "root_cause_evidence.csv"))
    assert len(tables["FactBusinessRecommendations"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "business_recommendations.csv"))
    assert len(tables["FactRollingMetrics"]) == len(pd.read_csv(pdd.PROCESSED_DIR / "rolling_anomaly_metrics.csv"))


# 7–8. KPIs match Python metrics & SQLite vw_overall_metrics
def test_kpi_parity_with_python_and_sql(tables: dict[str, pd.DataFrame]) -> None:
    meta = load_metadata(DB_PATH)
    py_kpi = calculate_executive_metrics(load_cleaned_data(CLEANED_CSV), int(meta["observation_window_days"]), str(meta["data_as_of_date"]))
    conn = sqlite3.connect(str(DB_PATH))
    sql_ov = pd.read_sql_query("SELECT * FROM vw_overall_metrics;", conn).iloc[0]
    conn.close()

    foi = tables["FactOrderItems"]
    assert int(foi["order_id"].nunique()) == py_kpi["total_orders"] == int(sql_ov["total_orders"])
    assert int(foi["is_eligible_delivered"].sum()) == py_kpi["eligible_delivered_items"] == int(sql_ov["eligible_delivered_items"])
    assert int(foi["is_mature_delivered"].sum()) == py_kpi["mature_delivered_items"] == int(sql_ov["mature_delivered_items"])
    assert int(foi["returned_in_30d_flag"].sum()) == py_kpi["returned_in_window"] == int(sql_ov["returned_in_window"])
    assert int(foi["completed_in_30d_flag"].sum()) == py_kpi["completed_returns_in_window"] == int(sql_ov["completed_returns_in_window"])
    assert int(foi["open_in_30d_flag"].sum()) == py_kpi["open_returns_in_window"] == int(sql_ov["open_returns_in_window"])
    rate = round(100.0 * foi["returned_in_30d_flag"].sum() / foi["is_mature_delivered"].sum(), 2)
    assert rate == py_kpi["overall_cohort_return_rate_pct"] == float(sql_ov["overall_cohort_return_rate_pct"])


# 9–11. Baselines, anomaly counts, recommendations match source outputs
def test_baselines_anomalies_and_recommendations_match(tables: dict[str, pd.DataFrame]) -> None:
    f_bm = tables["FactBaselineMetrics"]
    assert float(f_bm.loc[f_bm["dimension"] == "platform", "baseline_return_rate_pct"].iloc[0]) == 14.81
    f_rca = tables["FactRootCauseIssues"]
    assert len(f_rca) == 124
    assert int((f_rca["issue_type"] == "priority_flagged").sum()) == 27
    assert int((f_rca["issue_type"] == "signal_only").sum()) == 97
    assert len(tables["FactBusinessRecommendations"]) == 89


# 12. No PII exposed
def test_no_pii_in_dashboard_data(tables: dict[str, pd.DataFrame]) -> None:
    foi = tables["FactOrderItems"]
    assert foi["customer_id"].str.fullmatch(r"CUST-\d{5}").all()
    for bad_col in ("name", "email", "phone", "mobile", "address"):
        assert bad_col not in foi.columns


# 13. Non-overlapping partition discipline in FactRootCauseContributors & docs
def test_no_overlapping_excess_return_sums_documented(tables: dict[str, pd.DataFrame]) -> None:
    contrib = tables["FactRootCauseContributors"]
    part_sums = contrib.groupby(["issue_id", "dimension"])["share_of_positive_excess_pct"].sum()
    assert (part_sums <= 100.1).all()
    measures_doc = (PROJECT_ROOT / "docs" / "powerbi_measures.md").read_text(encoding="utf-8")
    assert "do not sum" in measures_doc.lower() or "never sum" in measures_doc.lower()


# 14. No fabricated impact/intervention metrics + real PBIX/screenshot archive integrity
def test_no_fabricated_impact_metrics() -> None:
    import zipfile

    assert not (pdd.DASHBOARD_DATA_DIR / "FactInterventions.csv").exists()
    measures_doc = (PROJECT_ROOT / "docs" / "powerbi_measures.md").read_text(encoding="utf-8")
    assert "Awaiting Intervention Data" in measures_doc
    pbix_path = PROJECT_ROOT / "dashboard" / "Returns_Radar.pbix"
    assert pbix_path.exists() and pbix_path.stat().st_size > 100_000
    with zipfile.ZipFile(pbix_path) as zf:
        names = set(zf.namelist())
    for required in (
        "DataModel",
        "DiagramLayout",
        "Report/definition/report.json",
        "Report/definition/pages/pages.json",
        "Report/StaticResources/RegisteredResources/ReturnsRadarTheme.json",
    ):
        assert required in names, f"Missing PBIX entry: {required}"
    shot_dir = PROJECT_ROOT / "dashboard" / "screenshots"
    for shot in (
        "executive_overview.png",
        "brand_performance.png",
        "root_cause_analysis.png",
        "anomaly_issue_tracker.png",
        "impact_tracking.png",
    ):
        sp = shot_dir / shot
        assert sp.exists() and sp.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG: {shot}"


# 15. Reproducibility & upstream immutability
def test_dashboard_prep_reproducible_and_upstream_unchanged() -> None:
    t1, _, _ = pdd.prepare_all_dashboard_data(save_outputs=False)
    t2, _, _ = pdd.prepare_all_dashboard_data(save_outputs=False)
    for name in REQUIRED_TABLES:
        assert t1[name].equals(t2[name]), f"Non-reproducible table {name}"
    assert _sha256(PROJECT_ROOT / "data" / "raw" / "orders.csv") == "63A82C3CB053413CCC74D5D8BA910CAB9CDD748FF15554C47A110E3FC0F73BDB"
    assert _sha256(CLEANED_CSV) == "7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8"
