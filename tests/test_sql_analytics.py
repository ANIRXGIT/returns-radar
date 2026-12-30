"""Automated pytest validation suite for Phase 05 SQL business analytics."""

from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import build_analytical_views as bav  # noqa: E402
from clean_data import CLEANED_OUTPUT  # noqa: E402


@pytest.fixture(scope="module")
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(str(bav.DB_PATH))
    connection.row_factory = sqlite3.Row
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def source_df() -> pd.DataFrame:
    df = pd.read_csv(CLEANED_OUTPUT, dtype={"pincode": str}, keep_default_na=True)
    df["delivered_ts"] = pd.to_datetime(df["delivered_date"])
    df["ret_init_ts"] = pd.to_datetime(df["return_initiated_date"])
    df["in_window_30d"] = (
        df["is_eligible_delivered"]
        & (df["cohort_maturity_status"] == "Mature")
        & df["ret_init_ts"].notna()
        & (df["ret_init_ts"] <= df["delivered_ts"] + pd.Timedelta(days=30))
    )
    return df


def _fetch_one(conn: sqlite3.Connection, sql: str) -> dict:
    row = conn.execute(sql).fetchone()
    assert row is not None
    return dict(row)


def _fetch_all(conn: sqlite3.Connection, sql: str) -> list[dict]:
    return [dict(r) for r in conn.execute(sql).fetchall()]


def test_all_12_views_exist(conn: sqlite3.Connection) -> None:
    views = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view';").fetchall()}
    missing = set(bav.REQUIRED_VIEWS) - views
    assert not missing, f"Missing views: {sorted(missing)}"


def test_executive_metrics_valid(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    assert ov["total_order_items"] == len(source_df) == 10_000
    assert ov["cancelled_items"] == int((source_df["delivery_status"] == "Cancelled").sum())
    assert ov["rto_items"] == int((source_df["delivery_status"] == "RTO").sum())
    assert ov["eligible_delivered_items"] + ov["cancelled_items"] + ov["rto_items"] == ov["total_order_items"]
    assert ov["mature_delivered_items"] + ov["immature_delivered_items"] == ov["eligible_delivered_items"]
    assert 0.0 <= ov["overall_cohort_return_rate_pct"] <= 100.0
    assert ov["data_as_of_date"] == "2026-12-30"
    assert ov["observation_window_days"] == 30


def test_total_orders_matches_source(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT total_orders FROM vw_overall_metrics;")
    assert ov["total_orders"] == int(source_df["order_id"].nunique())


def test_delivered_item_count_correct(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT eligible_delivered_items FROM vw_overall_metrics;")
    assert ov["eligible_delivered_items"] == int(source_df["is_eligible_delivered"].sum())


def test_mature_delivered_item_count_correct(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT mature_delivered_items, immature_delivered_items FROM vw_overall_metrics;")
    expected_mature = int((source_df["is_eligible_delivered"] & (source_df["cohort_maturity_status"] == "Mature")).sum())
    expected_immature = int((source_df["is_eligible_delivered"] & (source_df["cohort_maturity_status"] == "Immature")).sum())
    assert ov["mature_delivered_items"] == expected_mature
    assert ov["immature_delivered_items"] == expected_immature


def test_completed_and_initiated_returns_separate(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    assert ov["completed_returns_all"] == int((source_df["return_status"] == "Returned").sum())
    assert ov["open_return_requests_all"] == int((source_df["return_status"] == "Return Initiated").sum())
    assert ov["completed_returns_all"] + ov["open_return_requests_all"] == ov["return_initiations_all"]
    assert ov["completed_returns_in_window"] + ov["open_returns_in_window"] == ov["returned_in_window"]


def test_cohort_return_rate_uses_only_mature_cohorts(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    expected_num = int(source_df["in_window_30d"].sum())
    expected_den = int((source_df["is_eligible_delivered"] & (source_df["cohort_maturity_status"] == "Mature")).sum())
    expected_rate = round(100.0 * expected_num / expected_den, 2)
    assert ov["returned_in_window"] == expected_num
    assert ov["overall_cohort_return_rate_pct"] == expected_rate
    # Immature cohort returns must not inflate mature in-window count
    assert ov["returned_in_window"] <= ov["return_initiations_all"]


def test_return_initiations_after_30_days_excluded(tmp_path: Path) -> None:
    """Inject a synthetic >30-day return initiation in a temp DB copy and confirm exclusion."""
    tmp_db = tmp_path / "test_window.db"
    shutil.copy2(bav.DB_PATH, tmp_db)
    c = sqlite3.connect(str(tmp_db))
    try:
        base_ov = c.execute("SELECT mature_delivered_items, returned_in_window, return_initiations_all FROM vw_overall_metrics;").fetchone()
        # Pick one Mature Not Returned item delivered in Sep 2026 and add a day-31 return initiation
        row = list(
            c.execute(
                "SELECT * FROM order_items WHERE cohort_maturity_status = 'Mature' AND return_status = 'Not Returned' AND delivered_date <= '2026-10-01' LIMIT 1;"
            ).fetchone()
        )
        cols = [r[1] for r in c.execute("PRAGMA table_info(order_items);").fetchall()]
        idx = {col: i for i, col in enumerate(cols)}
        row[idx["order_item_id"]] = "OI-LATE-001"
        delivered = pd.Timestamp(row[idx["delivered_date"]])
        row[idx["return_initiated_date"]] = (delivered + pd.Timedelta(days=31)).strftime("%Y-%m-%d")
        row[idx["return_completed_date"]] = (delivered + pd.Timedelta(days=35)).strftime("%Y-%m-%d")
        row[idx["return_status"]] = "Returned"
        row[idx["return_reason"]] = "Other"
        row[idx["return_reason_original"]] = "Changed Mind"
        row[idx["return_subreason"]] = "No Longer Needed"
        placeholders = ", ".join(["?"] * len(cols))
        with c:
            c.execute(f"INSERT INTO order_items ({', '.join(cols)}) VALUES ({placeholders});", row)

        new_ov = c.execute("SELECT mature_delivered_items, returned_in_window, return_initiations_all FROM vw_overall_metrics;").fetchone()
        assert new_ov[0] == base_ov[0] + 1  # mature denominator increments by 1
        assert new_ov[1] == base_ov[1]      # day-31 return MUST be excluded from 30-day window
        assert new_ov[2] == base_ov[2] + 1  # still counted in overall return_initiations_all
    finally:
        c.close()


def test_cancelled_and_rto_excluded_from_denominators(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    brand_sum_elig = conn.execute("SELECT SUM(eligible_delivered_items) FROM vw_brand_performance;").fetchone()[0]
    assert ov["eligible_delivered_items"] == brand_sum_elig == ov["total_order_items"] - ov["cancelled_items"] - ov["rto_items"]


def test_brand_counts_reconcile_with_overall(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_brand_performance;")
    assert len(rows) == 10
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    assert sum(r["completed_returns_in_window"] for r in rows) == ov["completed_returns_in_window"]
    assert sum(r["open_returns_in_window"] for r in rows) == ov["open_returns_in_window"]
    # Spot-check against pandas
    pd_grp = source_df.groupby("brand")["in_window_30d"].sum().to_dict()
    for r in rows:
        assert r["returned_in_window"] == int(pd_grp[r["brand"]])


def test_business_type_counts_reconcile_with_overall(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_business_type_performance;")
    assert len(rows) == 4
    assert sum(r["brand_count"] for r in rows) == 10
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]


def test_return_reason_percentages_sum_to_100(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT returned_in_window FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_return_reason_distribution;")
    assert len(rows) == 6
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    total_pct = sum(r["return_reason_pct"] for r in rows)
    assert 99.9 <= total_pct <= 100.1


def test_daily_activity_matches_initiation_dates(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    rows = _fetch_all(conn, "SELECT * FROM vw_daily_return_activity ORDER BY activity_date;")
    pd_daily = (
        source_df[source_df["is_eligible_delivered"] & source_df["return_initiated_date"].notna()]
        .groupby("return_initiated_date")
        .size()
        .to_dict()
    )
    assert len(rows) == len(pd_daily)
    assert sum(r["return_initiations_count"] for r in rows) == sum(pd_daily.values())
    for r in rows:
        assert r["return_initiations_count"] == int(pd_daily[r["activity_date"]])


def test_monthly_aggregations_consistent(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_monthly_return_performance ORDER BY year_month;")
    assert sum(r["delivered_items"] for r in rows) == ov["eligible_delivered_items"]
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["immature_delivered_items"] for r in rows) == ov["immature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    assert sum(r["return_initiations_activity"] for r in rows) == ov["return_initiations_all"]
    # Month with zero mature deliveries (2026-12) must return NULL rate (no division-by-zero)
    dec_rows = [r for r in rows if r["year_month"] == "2026-12"]
    assert len(dec_rows) == 1
    assert dec_rows[0]["mature_delivered_items"] == 0
    assert dec_rows[0]["cohort_return_rate_pct"] is None


def test_sku_metrics_valid_denominators(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_sku_performance;")
    assert len(rows) == 80
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    for r in rows:
        assert r["mature_delivered_items"] >= r["returned_in_window"] >= 0
        if r["mature_delivered_items"] > 0:
            assert 0.0 <= r["cohort_return_rate_pct"] <= 100.0
        else:
            assert r["cohort_return_rate_pct"] is None


def test_geographic_metrics_reconcile(conn: sqlite3.Connection, source_df: pd.DataFrame) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_geographic_performance;")
    assert len(rows) == 12
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    pd_city = source_df.groupby("city")["in_window_30d"].sum().to_dict()
    for r in rows:
        assert r["returned_in_window"] == int(pd_city[r["city"]])


def test_payment_mode_metrics_valid(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_payment_mode_performance;")
    assert {r["payment_mode"] for r in rows} == {"COD", "Prepaid"}
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    assert sum(r["rto_items"] for r in rows) == ov["rto_items"]


def test_warehouse_metrics_valid(conn: sqlite3.Connection) -> None:
    ov = _fetch_one(conn, "SELECT * FROM vw_overall_metrics;")
    rows = _fetch_all(conn, "SELECT * FROM vw_warehouse_performance;")
    assert len(rows) == 5
    assert sum(r["mature_delivered_items"] for r in rows) == ov["mature_delivered_items"]
    assert sum(r["returned_in_window"] for r in rows) == ov["returned_in_window"]
    assert sum(r["completed_returns_all"] for r in rows) == ov["completed_returns_all"]
    assert sum(r["open_returns_all"] for r in rows) == ov["open_return_requests_all"]


def test_no_division_by_zero_in_all_views(conn: sqlite3.Connection) -> None:
    for view_name in bav.REQUIRED_VIEWS:
        rows = conn.execute(f"SELECT * FROM {view_name};").fetchall()
        assert len(rows) >= 1, f"View {view_name} returned no rows"


def test_views_rebuild_idempotently(tmp_path: Path) -> None:
    tmp_db = tmp_path / "rebuild_views.db"
    shutil.copy2(bav.DB_PATH, tmp_db)
    res_1 = bav.install_analytical_views(db_path=tmp_db, views_sql=bav.VIEWS_SQL)
    res_2 = bav.install_analytical_views(db_path=tmp_db, views_sql=bav.VIEWS_SQL)
    assert res_1["installed_views"] == res_2["installed_views"]
    assert res_1["overall_metrics"] == res_2["overall_metrics"]
    assert res_1["sample_counts"] == res_2["sample_counts"]
