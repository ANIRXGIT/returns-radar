"""Install and validate all 12 reusable analytical SQLite views (Phase 05).

Reads sql/analytical_views.sql and applies it idempotently to
database/returns_radar.db without modifying any base tables or source CSVs.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "returns_radar.db"
VIEWS_SQL = PROJECT_ROOT / "sql" / "analytical_views.sql"

REQUIRED_TABLES = {"order_items", "dataset_metadata"}

REQUIRED_VIEWS = [
    "vw_overall_metrics",
    "vw_brand_performance",
    "vw_business_type_performance",
    "vw_return_reason_distribution",
    "vw_daily_return_activity",
    "vw_monthly_return_performance",
    "vw_category_performance",
    "vw_sku_performance",
    "vw_geographic_performance",
    "vw_customer_performance",
    "vw_payment_mode_performance",
    "vw_warehouse_performance",
]


def install_analytical_views(db_path: Path = DB_PATH, views_sql: Path = VIEWS_SQL) -> dict:
    """Create or rebuild all 12 analytical views in the target SQLite database."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    if not views_sql.exists():
        raise FileNotFoundError(f"Analytical views SQL file not found: {views_sql}")

    ddl = views_sql.read_text(encoding="utf-8")
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        existing_tables = {
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }
        missing_tables = REQUIRED_TABLES - existing_tables
        if missing_tables:
            raise RuntimeError(f"Required base tables missing in {db_path}: {sorted(missing_tables)}")

        conn.executescript(ddl)

        installed_views = sorted(
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view';").fetchall()
        )
        missing_views = [v for v in REQUIRED_VIEWS if v not in installed_views]
        if missing_views:
            raise RuntimeError(f"Missing required views after execution: {missing_views}")

        sample_counts: dict[str, int] = {}
        for view_name in REQUIRED_VIEWS:
            # Safe: view_name comes strictly from REQUIRED_VIEWS allow-list
            cnt = conn.execute(f"SELECT COUNT(*) FROM {view_name};").fetchone()[0]
            sample_counts[view_name] = int(cnt)

        overall_row = conn.execute("SELECT * FROM vw_overall_metrics;").fetchone()
        overall_cols = [d[0] for d in conn.execute("SELECT * FROM vw_overall_metrics LIMIT 1;").description]
        overall_dict = dict(zip(overall_cols, overall_row))
    finally:
        conn.close()

    return {
        "db_path": str(db_path),
        "installed_views": installed_views,
        "sample_counts": sample_counts,
        "overall_metrics": overall_dict,
    }


def main() -> None:
    result = install_analytical_views()
    print(f"Installed {len(result['installed_views'])} analytical views into {result['db_path']}")
    for view in REQUIRED_VIEWS:
        print(f"  - {view}: {result['sample_counts'][view]} rows")
    ov = result["overall_metrics"]
    print(
        f"Overall check -> orders={ov['total_orders']}, eligible={ov['eligible_delivered_items']}, "
        f"mature={ov['mature_delivered_items']}, returned_30d={ov['returned_in_window']}, "
        f"cohort_rate={ov['overall_cohort_return_rate_pct']}%"
    )


if __name__ == "__main__":
    main()
