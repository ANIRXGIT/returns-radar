# Returns Radar — Final Cross-Layer Metric Reconciliation

**Phase:** 13 — Final Integration, Quality Assurance and Portfolio Preparation  
**Layers Compared:**
- **A. SQLite Views:** `database/returns_radar.db` (`12` reusable views, `observation_window_days = 30`, `data_as_of_date = 2026-12-30`)
- **B. Python Metrics Engine:** `src/metrics.py` over `data/processed/cleaned_orders.csv`
- **C. Power BI Curated Data:** `dashboard/data/FactOrderItems.csv` joined to `DimBrand`, `DimBusinessType`, `DimProduct`, `DimGeography`, and `DimWarehouse`

> **Governance:** Exact equality is required for all integer counts; percentage tolerance is `<= 0.01 pp`. All data is **synthetic and anonymised** — not actual Myntra data.

## 1. Executive Overall Metrics

| Metric | SQL Value | Python Value | Dashboard Value | Difference | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| `total_orders` | `6,981` | `6,981` | `6,981` | `0` | `PASS` |
| `total_order_items` | `10,000` | `10,000` | `10,000` | `0` | `PASS` |
| `eligible_delivered_items` | `8,916` | `8,916` | `8,916` | `0` | `PASS` |
| `mature_delivered_items` | `8,508` | `8,508` | `8,508` | `0` | `PASS` |
| `immature_delivered_items` | `408` | `408` | `408` | `0` | `PASS` |
| `cancelled_items` | `507` | `507` | `507` | `0` | `PASS` |
| `rto_items` | `577` | `577` | `577` | `0` | `PASS` |
| `completed_returns_all` | `1,239` | `1,239` | `1,239` | `0` | `PASS` |
| `open_return_requests_all` | `170` | `170` | `170` | `0` | `PASS` |
| `returned_in_window` (30d mature) | `1,349` | `1,349` | `1,349` | `0` | `PASS` |
| `completed_returns_in_window` | `1,191` | `1,191` | `1,191` | `0` | `PASS` |
| `open_returns_in_window` | `158` | `158` | `158` | `0` | `PASS` |
| `overall_cohort_return_rate_pct` | `15.86%` | `15.86%` | `15.86%` | `0.00 pp` | `PASS` |

*(Operational check: `return_initiations_all = 1,409 = 1,239 + 170`; `eligible_delivered + cancelled + rto = 8,916 + 507 + 577 = 10,000`; `mature + immature = 8,508 + 408 = 8,916`.)*

## 2. Dimensional Reconciliation (SQL vs Python vs Dashboard)

| Dimension | Rows (SQL / Py / Dash) | Max `mature_delivered` Diff | Max `returned_in_window` Diff | Max Rate Diff (`pp`) | Status |
| --- | :---: | ---: | ---: | ---: | --- |
| Brand (`vw_brand_performance`) | `10 / 10 / 10` | `0` | `0` | `0.0000` | `PASS` |
| Business Type (`vw_business_type_performance`) | `4 / 4 / 4` | `0` | `0` | `0.0000` | `PASS` |
| Return Reason (`vw_return_reason_distribution`) | `6 / 6 / 6` | n/a | `0` *(sum `1,349`)* | `0.0000` | `PASS` |
| Category (`vw_category_performance`) | `7 / 7 / 7` | `0` | `0` | `0.0000` | `PASS` |
| SKU (`vw_sku_performance`) | `80 / 80 / 80` | `0` | `0` | `0.0000` | `PASS` |
| City (`vw_geographic_performance`) | `12 / 12 / 12` | `0` | `0` | `0.0000` | `PASS` |
| Pincode *(Python vs Dashboard only — see note)* | `n/a / 36 / 36` | `0` | `0` | `0.0000` | `PASS` |
| Payment Mode (`vw_payment_mode_performance`) | `2 / 2 / 2` | `0` | `0` | `0.0000` | `PASS` |
| Warehouse (`vw_warehouse_performance`) | `5 / 5 / 5` | `0` | `0` | `0.0000` | `PASS` |

> **Grain-Difference Note:** `vw_geographic_performance` in SQLite is defined at the **`city` grain** (`12` rows), whereas `src/metrics.py` additionally produces a `pincode` slice (`36` rows) and `DimGeography` stores `pincode_key` (`36` rows). Pincode totals are reconciled strictly between Python and Dashboard (`max_diff = 0`) and aggregate identically to `city` grain across all three layers.

## 3. Built-In 12-View SQL–Python Reconciliation (`src/metrics.py::reconcile_with_sql`)

| View | Rows | Issues | Max Pct Diff | Status |
| --- | ---: | ---: | ---: | --- |
| `vw_overall_metrics` | `1` | `0` | `0.0` | `PASS` |
| `vw_brand_performance` | `10` | `0` | `0.0` | `PASS` |
| `vw_business_type_performance` | `4` | `0` | `0.0` | `PASS` |
| `vw_return_reason_distribution` | `6` | `0` | `0.0` | `PASS` |
| `vw_category_performance` | `7` | `0` | `0.0` | `PASS` |
| `vw_sku_performance` | `80` | `0` | `0.0` | `PASS` |
| `vw_geographic_performance` | `12` | `0` | `0.0` | `PASS` |
| `vw_customer_performance` | `5` | `0` | `0.0` | `PASS` |
| `vw_payment_mode_performance` | `2` | `0` | `0.0` | `PASS` |
| `vw_warehouse_performance` | `5` | `0` | `0.0` | `PASS` |
| `vw_daily_return_activity` | `101` | `0` | `0.0` | `PASS` |
| `vw_monthly_return_performance` | `4` | `0` | `0.0` | `PASS` |

**Overall Reconciliation Result:** `all_passed = True`, `discrepancies = 0`.
