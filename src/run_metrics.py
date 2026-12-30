"""CLI runner for Returns Radar Python business metrics and SQL reconciliation (Phase 06).

Executes all metric functions on data/processed/cleaned_orders.csv using
metadata from database/returns_radar.db, reconciles all 12 SQLite views, prints
key summaries, writes reports/python_metrics_report.md, and exits non-zero if
critical reconciliation checks fail.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import metrics as m  # noqa: E402

REPORT_PATH = PROJECT_ROOT / "reports" / "python_metrics_report.md"


def _df_to_md(df: pd.DataFrame, max_rows: int | None = None) -> str:
    view_df = df.head(max_rows) if max_rows is not None else df
    cols = list(view_df.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in view_df.iterrows():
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


def write_report(
    meta: dict,
    exec_kpi: dict,
    brand_df: pd.DataFrame,
    btype_df: pd.DataFrame,
    reason_df: pd.DataFrame,
    prod: dict[str, pd.DataFrame],
    geo: dict[str, pd.DataFrame],
    cust_df: pd.DataFrame,
    pay_df: pd.DataFrame,
    wh_df: pd.DataFrame,
    activity: dict[str, pd.DataFrame],
    monthly_df: pd.DataFrame,
    recon: dict,
    test_note: str = "Run `.\\.venv\\Scripts\\pytest.exe tests/test_metrics.py -v` for automated test status.",
) -> None:
    exec_rows = ["| Metric | Value |", "| --- | ---: |"]
    for k, v in exec_kpi.items():
        if isinstance(v, float):
            exec_rows.append(f"| `{k}` | `{v:.2f}` |")
        else:
            exec_rows.append(f"| `{k}` | `{v}` |")
    exec_md = "\n".join(exec_rows)

    recon_df = pd.DataFrame(recon["summary"])
    disc_md = (
        "None (`0` discrepancies across all `12` views; exact integer equality and float tolerance `<= 0.01`)."
        if recon["all_passed"]
        else "\n".join(f"- {d}" for d in recon["discrepancies"])
    )

    daily = activity["daily"]
    weekly = activity["weekly"]
    daily_summary_md = (
        f"- Active return-initiation dates: `{len(daily)}` (`{daily['activity_date'].min()}` to `{daily['activity_date'].max()}`)\n"
        f"- Total initiations: `{int(daily['return_initiations_count'].sum()):,}` "
        f"(min `{int(daily['return_initiations_count'].min())}`, max `{int(daily['return_initiations_count'].max())}`, "
        f"mean `{daily['return_initiations_count'].mean():.2f}`/day)\n"
        f"- Weekly buckets (`%Y-W%W`): `{len(weekly)}` weeks"
    )

    report = f"""# Returns Radar — Python Business Metrics & Reconciliation Report

**Phase:** 06 — Python Business Metrics and Independent Validation  
**Module:** `src/metrics.py`  
**Runner:** `src/run_metrics.py`  
**Source CSV (read-only):** `{meta['source_file']}` (SHA-256: `{meta['source_sha256']}`)  
**Database (metadata & reconciliation):** `database/returns_radar.db`

> **Synthetic Data Disclaimer:** All metrics represent **synthetic, anonymised e-commerce data** generated for Returns Radar. They do **not** represent actual Myntra data or real operational outcomes.

---

## A. Dataset Overview

| Field | Value |
| --- | --- |
| `dataset_name` | `{meta['dataset_name']}` |
| `total_records` | `{meta['total_records']:,}` |
| `total_columns` | `{meta['total_columns']}` |
| `data_as_of_date` | `{meta['data_as_of_date']}` |
| `observation_window_days` | `{meta['observation_window_days']}` (retrieved from `dataset_metadata`) |
| `database_schema_version` | `{meta['database_schema_version']}` |

---

## B. Executive KPIs (`calculate_executive_metrics`)

{exec_md}

---

## C. Brand Performance (`calculate_brand_performance`)

{_df_to_md(brand_df[['brand', 'business_type', 'mature_delivered_items', 'returned_in_window', 'completed_returns_in_window', 'open_returns_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp', 'rate_rank', 'volume_rank']])}

---

## D. Business Type Performance (`calculate_business_type_performance`)

{_df_to_md(btype_df[['business_type', 'brand_count', 'eligible_delivered_items', 'mature_delivered_items', 'returned_in_window', 'completed_returns_in_window', 'open_returns_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp']])}

---

## E. Return Reason Distribution (`calculate_return_reason_distribution`)

{_df_to_md(reason_df[['return_reason', 'returned_in_window', 'completed_returns_in_window', 'open_returns_in_window', 'return_reason_pct', 'returned_items_all_cohorts', 'reason_rank']])}

---

## F. Product Analysis (`calculate_product_performance`)

### Category

{_df_to_md(prod['category'][['category', 'brand_count', 'sku_count', 'mature_delivered_items', 'returned_in_window', 'cohort_return_rate_pct']])}

### Top 10 SKUs by Cohort Return Rate (80 SKUs total; sample sizes shown)

{_df_to_md(prod['sku'][['brand', 'sku', 'subcategory', 'mature_delivered_items', 'returned_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp']], max_rows=10)}

---

## G. Geographic Analysis (`calculate_geographic_performance`)

### City Level (12 Cities)

{_df_to_md(geo['city'][['city', 'pincode_count', 'eligible_delivered_items', 'mature_delivered_items', 'returned_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp']])}

### Top 10 Pincodes (36 Pincodes total; sample sizes shown)

{_df_to_md(geo['pincode'][['city', 'pincode', 'mature_delivered_items', 'returned_in_window', 'cohort_return_rate_pct']], max_rows=10)}

---

## H. Customer Analysis (`calculate_customer_performance`)

{_df_to_md(cust_df[['segment_dimension', 'segment_value', 'distinct_customers', 'eligible_delivered_items', 'mature_delivered_items', 'returned_in_window', 'cohort_return_rate_pct']])}

*(Descriptive behavioural bands only — no customer group is labelled fraudulent.)*

---

## I. Payment Mode Analysis (`calculate_payment_performance`)

{_df_to_md(pay_df[['payment_mode', 'total_orders', 'cancelled_items', 'rto_items', 'mature_delivered_items', 'returned_in_window', 'completed_returns_in_window', 'open_returns_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp']])}

---

## J. Warehouse Analysis (`calculate_warehouse_performance`)

{_df_to_md(wh_df[['warehouse_id', 'eligible_delivered_items', 'mature_delivered_items', 'returned_in_window', 'completed_returns_in_window', 'open_returns_in_window', 'cohort_return_rate_pct', 'return_rate_diff_pp']])}

---

## K. Time-Series Analysis (`calculate_return_activity` & `calculate_monthly_performance`)

### Daily / Weekly Activity Summary (Operational — NOT Cohort Return Rate)

{daily_summary_md}

### Monthly Cohort Performance vs. Return-Initiation Activity

{_df_to_md(monthly_df)}

*(In `2026-12`, all `408` deliveries are immature; `cohort_return_rate_pct` safely returns `NULL`.)*

---

## L. SQL–Python Reconciliation (All 12 Views)

**Overall status:** `{'PASS' if recon['all_passed'] else 'FAIL'}`  
**Integer counts:** Exact equality required.  
**Floating-point percentages:** Tolerance `<= {recon['pct_tolerance']}` percentage points.

{_df_to_md(recon_df)}

**Discrepancies:** {disc_md}

---

## M. Test Results

{test_note}

---

## N. Analytical Limitations

1. **Synthetic dataset:** Results reflect simulated distributions and four injected scenarios, not real Myntra records.
2. **Observation-window edge cases:** Maximum `return_initiated_date - delivered_date` in the live dataset is `10` days; day-30 inclusion and day-31 exclusion are additionally covered via synthetic unit-test fixtures in `tests/test_metrics.py`.
3. **Descriptive comparators only:** `return_rate_diff_pp` compares slices against the overall `15.86%` mature rate; formal historical baseline modelling and anomaly detection are deferred to Phases 07+.
4. **Rounding convention note:** Python `round()` uses round-half-to-even while SQLite `ROUND()` uses round-half-away-from-zero; tolerance `0.01` safely accounts for theoretical `.xx5` ties (actual `max_pct_diff` reported above).
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> int:
    meta = m.load_metadata()
    obs_days = int(meta["observation_window_days"])
    as_of = str(meta["data_as_of_date"])

    df = m.load_cleaned_data()
    exec_kpi = m.calculate_executive_metrics(df, obs_days, as_of)
    brand_df = m.calculate_brand_performance(df, obs_days)
    btype_df = m.calculate_business_type_performance(df, obs_days)
    reason_df = m.calculate_return_reason_distribution(df, obs_days)
    prod = m.calculate_product_performance(df, obs_days)
    geo = m.calculate_geographic_performance(df, obs_days)
    cust_df = m.calculate_customer_performance(df, obs_days)
    pay_df = m.calculate_payment_performance(df, obs_days)
    wh_df = m.calculate_warehouse_performance(df, obs_days)
    activity = m.calculate_return_activity(df)
    monthly_df = m.calculate_monthly_performance(df, obs_days)

    recon = m.reconcile_with_sql(df, observation_window_days=obs_days, data_as_of_date=as_of)
    write_report(
        meta, exec_kpi, brand_df, btype_df, reason_df, prod, geo,
        cust_df, pay_df, wh_df, activity, monthly_df, recon,
    )

    print("=== EXECUTIVE KPIs ===")
    for k, v in exec_kpi.items():
        print(f"  {k}: {v}")

    print("\n=== BRAND PERFORMANCE ===")
    print(brand_df[["brand", "mature_delivered_items", "returned_in_window", "cohort_return_rate_pct", "return_rate_diff_pp", "rate_rank", "volume_rank"]].to_string(index=False))

    print("\n=== RETURN REASON DISTRIBUTION ===")
    print(reason_df[["return_reason", "returned_in_window", "completed_returns_in_window", "open_returns_in_window", "return_reason_pct"]].to_string(index=False))

    print("\n=== SQL-PYTHON RECONCILIATION ===")
    for row in recon["summary"]:
        print(f"  {row['view']:32s} | {row['status']} | rows={row['rows']:3d} | max_pct_diff={row['max_pct_diff']}")
    print(f"Report -> {REPORT_PATH}")

    if not recon["all_passed"]:
        print("\nRECONCILIATION FAILURES:", file=sys.stderr)
        for d in recon["discrepancies"]:
            print(f"  - {d}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
