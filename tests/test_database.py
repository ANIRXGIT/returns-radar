"""Automated pytest validation suite for the Returns Radar SQLite database (Phase 04)."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import load_database as ld  # noqa: E402
from clean_data import CLEANED_COLUMNS, DATA_AS_OF_DATE, OBSERVATION_WINDOW_DAYS  # noqa: E402


@pytest.fixture(scope="module")
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(str(ld.DB_PATH))
    connection.execute("PRAGMA foreign_keys = ON;")
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def cleaned_df() -> pd.DataFrame:
    return pd.read_csv(ld.SOURCE_CSV, dtype={"pincode": str}, keep_default_na=True)


def test_database_file_exists() -> None:
    assert ld.DB_PATH.exists()
    assert ld.DB_PATH.stat().st_size > 0


def test_both_required_tables_exist(conn: sqlite3.Connection) -> None:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
    assert "order_items" in tables
    assert "dataset_metadata" in tables


def test_order_items_contains_all_31_columns(conn: sqlite3.Connection) -> None:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(order_items);").fetchall()]
    assert len(cols) == 31
    assert cols == CLEANED_COLUMNS


def test_order_item_id_is_primary_key(conn: sqlite3.Connection) -> None:
    pk_cols = [r[1] for r in conn.execute("PRAGMA table_info(order_items);").fetchall() if r[5] > 0]
    assert pk_cols == ["order_item_id"]


def test_database_contains_10000_records(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM order_items;").fetchone()[0]
    assert count == 10_000


def test_no_duplicate_order_item_id(conn: sqlite3.Connection) -> None:
    dups = conn.execute(
        "SELECT COUNT(*) FROM (SELECT order_item_id FROM order_items GROUP BY order_item_id HAVING COUNT(*) > 1);"
    ).fetchone()[0]
    assert dups == 0


def test_database_values_match_cleaned_csv(conn: sqlite3.Connection, cleaned_df: pd.DataFrame) -> None:
    db_df = pd.read_sql_query("SELECT * FROM order_items ORDER BY order_item_id;", conn)
    csv_df = cleaned_df.sort_values("order_item_id").reset_index(drop=True)

    # Align SQLite integer boolean and nullable strings cleanly for exact comparison
    csv_df["is_eligible_delivered"] = csv_df["is_eligible_delivered"].astype(int)
    csv_df["quantity"] = csv_df["quantity"].astype(int)
    csv_df["item_value"] = csv_df["item_value"].round(2)
    csv_df["discount"] = csv_df["discount"].round(2)
    db_df["item_value"] = db_df["item_value"].round(2)
    db_df["discount"] = db_df["discount"].round(2)

    assert list(db_df.columns) == list(csv_df.columns)
    assert len(db_df) == len(csv_df)

    for col in CLEANED_COLUMNS:
        s_db = db_df[col]
        s_csv = csv_df[col]
        assert s_db.isna().equals(s_csv.isna()), f"NULL mask mismatch in column {col}"
        if s_db.dtype.kind in ("i", "f"):
            assert (s_db.dropna() == s_csv.dropna()).all(), f"Numeric mismatch in column {col}"
        else:
            assert (s_db.dropna().astype(str) == s_csv.dropna().astype(str)).all(), f"String mismatch in column {col}"


def test_dataset_metadata_is_correct(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        """
        SELECT dataset_name, source_file, source_sha256, total_records, total_columns,
               data_as_of_date, observation_window_days, database_schema_version, loaded_at_utc
        FROM dataset_metadata;
        """
    ).fetchall()
    assert len(row) == 1
    meta = row[0]
    assert meta[0] == ld.DATASET_NAME
    assert meta[1] == "data/processed/cleaned_orders.csv"
    assert meta[2] == ld.sha256_file(ld.SOURCE_CSV)
    assert meta[3] == 10_000
    assert meta[4] == 31
    assert meta[5] == DATA_AS_OF_DATE.strftime("%Y-%m-%d")
    assert meta[6] == OBSERVATION_WINDOW_DAYS
    assert meta[7] == ld.SCHEMA_VERSION
    assert meta[8].endswith("Z")


def test_required_indexes_exist(conn: sqlite3.Connection) -> None:
    actual = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL;").fetchall()
    }
    missing = set(ld.EXPECTED_INDEXES) - actual
    assert not missing, f"Missing indexes: {sorted(missing)}"


def test_check_constraints_enforce_integrity(conn: sqlite3.Connection) -> None:
    """Confirm SQLite CHECK constraints reject invalid financial, quantity, status, and reason rows."""
    sample = list(conn.execute("SELECT * FROM order_items WHERE delivery_status = 'Delivered' AND return_status = 'Returned' LIMIT 1;").fetchone())
    cols = CLEANED_COLUMNS
    idx = {c: i for i, c in enumerate(cols)}
    placeholders = ", ".join(["?"] * len(cols))
    insert_sql = f"INSERT INTO order_items ({', '.join(cols)}) VALUES ({placeholders});"

    invalid_cases = [
        ("item_value<=0", {idx["order_item_id"]: "OI-TEST-1", idx["item_value"]: 0.0, idx["discount"]: 0.0}),
        ("discount>=item_value", {idx["order_item_id"]: "OI-TEST-2", idx["discount"]: sample[idx["item_value"]]}),
        ("quantity!=1", {idx["order_item_id"]: "OI-TEST-3", idx["quantity"]: 2}),
        ("bad_eligibility", {idx["order_item_id"]: "OI-TEST-4", idx["is_eligible_delivered"]: 0}),
        ("bad_reason", {idx["order_item_id"]: "OI-TEST-5", idx["return_reason"]: "Invalid Reason"}),
        ("cancelled_with_delivery_date", {idx["order_item_id"]: "OI-TEST-6", idx["delivery_status"]: "Cancelled"}),
    ]
    for label, overrides in invalid_cases:
        row = list(sample)
        for pos, val in overrides.items():
            row[pos] = val
        with pytest.raises(sqlite3.IntegrityError, match="CHECK|UNIQUE"):
            conn.execute(insert_sql, row)


def test_pragma_integrity_check_ok(conn: sqlite3.Connection) -> None:
    res = conn.execute("PRAGMA integrity_check;").fetchall()
    assert res == [("ok",)]


def test_pragma_foreign_key_check_empty(conn: sqlite3.Connection) -> None:
    res = conn.execute("PRAGMA foreign_key_check;").fetchall()
    assert res == []


def test_sql_data_quality_script_all_pass() -> None:
    rows = ld.run_sql_quality_checks(ld.DB_PATH, ld.QUALITY_SQL)
    assert len(rows) == 14
    failures = [r for r in rows if r[4] != "PASS"]
    assert not failures, f"sql/data_quality.sql failures: {failures}"


def test_repeated_load_reproducible_and_no_duplicates(tmp_path: Path) -> None:
    temp_db = tmp_path / "returns_radar_rebuild.db"
    info_1 = ld.load_database(source_csv=ld.SOURCE_CSV, schema_sql=ld.SCHEMA_SQL, db_path=temp_db)
    info_2 = ld.load_database(source_csv=ld.SOURCE_CSV, schema_sql=ld.SCHEMA_SQL, db_path=temp_db)
    assert info_1["total_records"] == 10_000
    assert info_2["total_records"] == 10_000
    assert info_2["source_sha256"] == info_1["source_sha256"]

    conn = sqlite3.connect(str(temp_db))
    try:
        assert conn.execute("SELECT COUNT(*) FROM order_items;").fetchone()[0] == 10_000
        assert conn.execute("SELECT COUNT(DISTINCT order_item_id) FROM order_items;").fetchone()[0] == 10_000
        assert conn.execute("SELECT COUNT(*) FROM dataset_metadata;").fetchone()[0] == 1
    finally:
        conn.close()
