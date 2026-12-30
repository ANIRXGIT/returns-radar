"""Reproducible SQLite database builder and loader for Returns Radar (Phase 04).

Reads data/processed/cleaned_orders.csv (read-only), creates a fresh temporary
SQLite database using sql/schema.sql, loads all rows via parameterised SQL
inside a transaction, records provenance metadata, runs integrity checks, and
atomically replaces database/returns_radar.db only if every step succeeds.

Outputs:
- database/returns_radar.db
- reports/database_setup_report.md (when invoked as CLI)
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from clean_data import CLEANED_COLUMNS, DATA_AS_OF_DATE, OBSERVATION_WINDOW_DAYS  # noqa: E402

SOURCE_CSV = PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv"
SCHEMA_SQL = PROJECT_ROOT / "sql" / "schema.sql"
QUALITY_SQL = PROJECT_ROOT / "sql" / "data_quality.sql"
DB_PATH = PROJECT_ROOT / "database" / "returns_radar.db"
REPORT_PATH = PROJECT_ROOT / "reports" / "database_setup_report.md"

DATASET_NAME = "orders_cleaned"
SCHEMA_VERSION = "1.0.0"

EXPECTED_INDEXES = [
    "idx_order_items_brand",
    "idx_order_items_business_type",
    "idx_order_items_order_date",
    "idx_order_items_delivered_date",
    "idx_order_items_return_initiated_date",
    "idx_order_items_sku",
    "idx_order_items_style_id",
    "idx_order_items_customer_id",
    "idx_order_items_city",
    "idx_order_items_pincode",
    "idx_order_items_payment_mode",
    "idx_order_items_warehouse_id",
    "idx_order_items_delivery_status",
    "idx_order_items_return_status",
    "idx_order_items_cohort_maturity_status",
]

DATE_COLS = {
    "order_date",
    "shipped_date",
    "delivered_date",
    "return_initiated_date",
    "return_completed_date",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _to_sqlite_value(col: str, val: object) -> object:
    """Convert pandas/numpy scalars to native SQLite parameter values, preserving NULLs."""
    if pd.isna(val):
        return None
    if col == "is_eligible_delivered":
        return int(bool(val))
    if col == "quantity":
        return int(val)
    if col in ("item_value", "discount"):
        return round(float(val), 2)
    if col == "pincode":
        return str(val).zfill(6)
    return str(val)


def load_database(
    source_csv: Path = SOURCE_CSV,
    schema_sql: Path = SCHEMA_SQL,
    db_path: Path = DB_PATH,
) -> dict:
    """Atomically build and populate a SQLite database from cleaned_orders.csv."""
    if not source_csv.exists():
        raise FileNotFoundError(f"Cleaned CSV not found: {source_csv}")
    if not schema_sql.exists():
        raise FileNotFoundError(f"Schema SQL not found: {schema_sql}")

    source_sha = sha256_file(source_csv)
    df = pd.read_csv(source_csv, dtype={"pincode": str}, keep_default_na=True)
    if list(df.columns) != CLEANED_COLUMNS:
        raise ValueError(
            f"Cleaned CSV columns mismatch expected schema. "
            f"Got {len(df.columns)} columns; expected {len(CLEANED_COLUMNS)}."
        )

    schema_ddl = schema_sql.read_text(encoding="utf-8")
    loaded_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".returns_radar_", suffix=".tmp.db", dir=str(db_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(tmp_path))
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_ddl)

        placeholders = ", ".join(["?"] * len(CLEANED_COLUMNS))
        col_list_sql = ", ".join(CLEANED_COLUMNS)
        insert_order_items_sql = f"INSERT INTO order_items ({col_list_sql}) VALUES ({placeholders});"

        records = [
            tuple(_to_sqlite_value(col, row[i]) for i, col in enumerate(CLEANED_COLUMNS))
            for row in df.itertuples(index=False, name=None)
        ]

        insert_meta_sql = """
            INSERT INTO dataset_metadata (
                dataset_name,
                source_file,
                source_sha256,
                total_records,
                total_columns,
                data_as_of_date,
                observation_window_days,
                database_schema_version,
                loaded_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """
        rel_source = str(source_csv.relative_to(PROJECT_ROOT)).replace("\\", "/") if source_csv.is_relative_to(PROJECT_ROOT) else str(source_csv)
        meta_row = (
            DATASET_NAME,
            rel_source,
            source_sha,
            len(df),
            len(CLEANED_COLUMNS),
            DATA_AS_OF_DATE.strftime("%Y-%m-%d"),
            int(OBSERVATION_WINDOW_DAYS),
            SCHEMA_VERSION,
            loaded_at_utc,
        )

        with conn:
            conn.executemany(insert_order_items_sql, records)
            conn.execute(insert_meta_sql, meta_row)

        actual_count = conn.execute("SELECT COUNT(*) FROM order_items;").fetchone()[0]
        if actual_count != len(df):
            raise RuntimeError(f"Row count mismatch after load: inserted={actual_count}, expected={len(df)}")

        integrity = conn.execute("PRAGMA integrity_check;").fetchall()
        if integrity != [("ok",)]:
            raise RuntimeError(f"SQLite integrity_check failed: {integrity}")

        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_violations:
            raise RuntimeError(f"SQLite foreign_key_check violations: {fk_violations}")

        conn.close()
        conn = None

        # Atomic replacement: target DB is never left partially populated
        os.replace(tmp_path, db_path)
    except Exception:
        if conn is not None:
            conn.close()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    return {
        "db_path": db_path,
        "source_csv": source_csv,
        "source_file_rel": rel_source,
        "source_sha256": source_sha,
        "total_records": len(df),
        "total_columns": len(CLEANED_COLUMNS),
        "failed_records": 0,
        "data_as_of_date": DATA_AS_OF_DATE.strftime("%Y-%m-%d"),
        "observation_window_days": int(OBSERVATION_WINDOW_DAYS),
        "database_schema_version": SCHEMA_VERSION,
        "loaded_at_utc": loaded_at_utc,
        "sqlite_version": sqlite3.sqlite_version,
        "db_size_bytes": db_path.stat().st_size,
    }


def run_sql_quality_checks(db_path: Path = DB_PATH, quality_sql: Path = QUALITY_SQL) -> list[tuple]:
    """Execute sql/data_quality.sql against db_path and return validation rows."""
    query = quality_sql.read_text(encoding="utf-8")
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        rows = conn.execute(query).fetchall()
    finally:
        conn.close()
    return rows


def write_database_report(info: dict, sql_checks: list[tuple], pytest_summary: str | None = None) -> None:
    """Write reports/database_setup_report.md covering Sections A through F."""
    conn = sqlite3.connect(str(info["db_path"]))
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;").fetchall()]
        order_cols = conn.execute("PRAGMA table_info(order_items);").fetchall()
        meta_cols = conn.execute("PRAGMA table_info(dataset_metadata);").fetchall()
        indexes = conn.execute(
            "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name;"
        ).fetchall()
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        fk_count = len(conn.execute("PRAGMA foreign_key_check;").fetchall())
    finally:
        conn.close()

    col_rows = ["| cid | Column | SQLite Type | Not Null | Primary Key |", "| ---: | --- | --- | --- | --- |"]
    for cid, name, ctype, notnull, _dflt, pk in order_cols:
        col_rows.append(f"| {cid} | `{name}` | `{ctype}` | {'YES' if notnull else 'NO'} | {'PK' if pk else ''} |")
    order_cols_md = "\n".join(col_rows)

    meta_rows = ["| cid | Column | SQLite Type | Not Null | Primary Key |", "| ---: | --- | --- | --- | --- |"]
    for cid, name, ctype, notnull, _dflt, pk in meta_cols:
        meta_rows.append(f"| {cid} | `{name}` | `{ctype}` | {'YES' if notnull else 'NO'} | {'PK' if pk else ''} |")
    meta_cols_md = "\n".join(meta_rows)

    idx_purposes = {
        "idx_order_items_brand": "Brand-level slicing and comparison",
        "idx_order_items_business_type": "Sourcing-model grouping",
        "idx_order_items_order_date": "Order-date trend and window filtering",
        "idx_order_items_delivered_date": "Delivered-date cohort and maturity cutoffs",
        "idx_order_items_return_initiated_date": "Daily return-initiation activity scans",
        "idx_order_items_sku": "SKU-level issue diagnostics",
        "idx_order_items_style_id": "Style-level rollups across variants",
        "idx_order_items_customer_id": "Customer history and repeat-order lookups",
        "idx_order_items_city": "City-level geographic slicing",
        "idx_order_items_pincode": "Pincode-level last-mile drill-downs",
        "idx_order_items_payment_mode": "Prepaid vs COD segmentation",
        "idx_order_items_warehouse_id": "Warehouse-level operational diagnostics",
        "idx_order_items_delivery_status": "Delivered vs Cancelled vs RTO filtering",
        "idx_order_items_return_status": "Separate return lifecycle filtering",
        "idx_order_items_cohort_maturity_status": "Mature vs Immature cohort filtering",
    }
    idx_lines = ["| Index Name | Table | Purpose |", "| --- | --- | --- |"]
    for name, tbl, _sql in indexes:
        idx_lines.append(f"| `{name}` | `{tbl}` | {idx_purposes.get(name, 'Analytical query index')} |")
    idx_md = "\n".join(idx_lines)

    val_lines = ["| # | Validation Check | Actual | Expected | Result |", "| ---: | --- | ---: | ---: | --- |"]
    failed_sql = 0
    for cid, name, actual, expected, status in sql_checks:
        if status != "PASS":
            failed_sql += 1
        val_lines.append(f"| {cid} | {name} | `{actual}` | `{expected}` | {status} |")
    val_lines.append(f"| 15 | `PRAGMA integrity_check` | `{integrity}` | `ok` | {'PASS' if integrity == 'ok' else 'FAIL'} |")
    val_lines.append(f"| 16 | `PRAGMA foreign_key_check` | `{fk_count}` | `0` | {'PASS' if fk_count == 0 else 'FAIL'} |")
    val_md = "\n".join(val_lines)

    test_section = pytest_summary or "Run `pytest tests/test_database.py -v` to record final automated test results."

    size_mb = info["db_size_bytes"] / (1024 * 1024)
    report = f"""# Returns Radar — Database Setup Report

**Phase:** 04 — SQLite Database Setup and Data Ingestion  
**Builder Script:** `src/load_database.py`  
**Schema DDL:** `sql/schema.sql`  
**Integrity Queries:** `sql/data_quality.sql`

---

## SECTION A: Database Overview

| Property | Value |
| --- | --- |
| Database location | `database/returns_radar.db` |
| SQLite version | `{info['sqlite_version']}` |
| Database file size | `{info['db_size_bytes']:,}` bytes (`{size_mb:.2f} MB`) |
| Tables | `{', '.join(tables)}` |
| Total records (`order_items`) | `{info['total_records']:,}` |
| Total columns (`order_items`) | `{info['total_columns']}` |
| Analytical indexes | `{len(indexes)}` |
| Schema version | `{info['database_schema_version']}` |

---

## SECTION B: Schema Details

### Table: `order_items`

{order_cols_md}

**Key Constraints (`sql/schema.sql`):**
- `PRIMARY KEY (order_item_id)`
- ISO date format checks (`YYYY-MM-DD`) on all 5 date columns
- `item_value > 0`, `discount >= 0`, `discount < item_value`, `quantity = 1`
- `is_eligible_delivered IN (0, 1)` matched strictly to `delivery_status = 'Delivered'`
- Anonymised `customer_id` (`CUST-XXXXX`) and 6-digit `pincode` checks
- Enum checks for `business_type`, `customer_cohort`, `customer_return_band`, `payment_mode`, `delivery_status`, `return_status`, `return_reason` (6 standard categories), and `cohort_maturity_status`
- Conditional chronological checks and delivery/return lifecycle pairing checks (preserving legitimate `NULL`s)

### Table: `dataset_metadata`

{meta_cols_md}

### Analytical Indexes

{idx_md}

---

## SECTION C: Data Ingestion

| Field | Value |
| --- | --- |
| Source CSV | `{info['source_file_rel']}` |
| Source SHA-256 | `{info['source_sha256']}` |
| Imported records | `{info['total_records']:,}` |
| Failed records | `{info['failed_records']}` |
| Atomic load strategy | Temporary DB in `database/` + transactional parameterised `executemany` + `os.replace` |
| `dataset_name` | `{DATASET_NAME}` |
| `data_as_of_date` | `{info['data_as_of_date']}` |
| `observation_window_days` | `{info['observation_window_days']}` |
| `database_schema_version` | `{info['database_schema_version']}` |
| `loaded_at_utc` | `{info['loaded_at_utc']}` |

---

## SECTION D: Integrity Validation (`sql/data_quality.sql`)

{val_md}

**Failed checks:** `{failed_sql + (0 if integrity == 'ok' else 1) + (0 if fk_count == 0 else 1)}`

---

## SECTION E: Automated Tests (`tests/test_database.py`)

{test_section}

---

## SECTION F: Outstanding Issues

1. **No dedicated SQLite CLI/GUI client detected:** Python's stdlib `sqlite3` (`{info['sqlite_version']}`) handles building and querying `database/returns_radar.db` programmatically. Install DB Browser for SQLite, DBeaver, or a VS Code SQLite extension later if interactive inspection is desired.
2. **Microsoft Power BI Desktop not yet installed:** Required in the dashboard phase (noted since Phase 01).
3. **No business KPIs or anomaly detection implemented yet:** Deferred to subsequent analytical phases as required.
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> None:
    info = load_database()
    sql_checks = run_sql_quality_checks(info["db_path"], QUALITY_SQL)
    failed = [row for row in sql_checks if row[4] != "PASS"]
    write_database_report(info, sql_checks)

    print(f"Loaded {info['total_records']:,} rows into {info['db_path']}")
    print(f"Database size: {info['db_size_bytes']:,} bytes ({info['db_size_bytes'] / (1024 * 1024):.2f} MB)")
    print(f"Source SHA-256: {info['source_sha256']}")
    print(f"SQL quality checks: {len(sql_checks) - len(failed)}/{len(sql_checks)} PASS")
    print(f"Report -> {REPORT_PATH}")
    if failed:
        raise ValueError(f"SQL integrity validation failures: {failed}")


if __name__ == "__main__":
    main()
