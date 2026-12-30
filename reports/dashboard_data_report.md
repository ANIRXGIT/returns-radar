# Returns Radar — Dashboard Data Preparation Report

**Phase:** 10 — Power BI Dashboard Development (Data Package)  
**Script:** `src/prepare_dashboard_data.py`  
**Output Directory:** `dashboard/data/`  
**Observation Window Metadata:** `data_as_of_date = 2026-12-30`, `observation_window_days = 30`

> **Synthetic Data Disclaimer:** All curated tables contain **synthetic, anonymised e-commerce data** — not actual Myntra data. No customer PII or fabricated intervention/impact outcomes are included.

---

## 1. Curated Star-Schema Tables (15 Tables)

| Table | Type | Rows | Columns | Primary Key | Grain |
| --- | --- | ---: | ---: | --- | --- |
| `DimBusinessType.csv` | Dimension | 4 | 2 | `business_type_key` | One row per sourcing model (4 rows) |
| `DimBrand.csv` | Dimension | 10 | 5 | `brand_key` | One row per synthetic brand (10 rows) |
| `DimProduct.csv` | Dimension | 80 | 9 | `sku_key` | One row per SKU / style / category (80 rows) |
| `DimGeography.csv` | Dimension | 36 | 3 | `pincode_key` | One row per 6-digit pincode and city (36 rows) |
| `DimWarehouse.csv` | Dimension | 5 | 2 | `warehouse_key` | One row per fulfillment warehouse (5 rows) |
| `DimDate.csv` | Dimension | 121 | 11 | `date_key` | Contiguous calendar through 2026-12-30 |
| `FactOrderItems.csv` | Fact | 10,000 | 34 | `order_item_id` | One row per order line item (transaction grain) |
| `FactBaselineMetrics.csv` | Fact | 112 | 18 | `baseline_metric_id` | One row per baseline dimension & segment |
| `FactAnomalies.csv` | Fact | 764 | 45 | `segment_record_id` | One row per evaluated/tracked segment across 11 dims |
| `FactAnomalySignals.csv` | Fact | 216 | 15 | `signal_id` | One row per detection-method audit signal |
| `FactRootCauseIssues.csv` | Fact | 124 | 49 | `issue_id` | One row per canonical consolidated business issue |
| `FactRootCauseContributors.csv` | Fact | 8,582 | 35 | `contributor_record_id` | One row per (issue_id, dimension, contributor_key) |
| `FactRootCauseEvidence.csv` | Fact | 772 | 6 | `evidence_id` | One row per supporting evidence observation |
| `FactBusinessRecommendations.csv` | Fact | 89 | 14 | `recommendation_id` | One row per evidence-linked recommendation |
| `FactRollingMetrics.csv` | Fact | 88 | 17 | `delivered_date_key` | One row per calendar delivered_date (7d rolling cohort) |

---

## 2. Validation Results

| # | Check | Result | Details |
| ---: | --- | --- | --- |
| 1 | All 15 tables have unique non-null primary keys | PASS | `tables=15, bad=[]` |
| 2 | Referential integrity across all declared relationships | PASS | `checked=12, failed=[]` |
| 3 | No customer PII exposed | PASS | `cust_anonymised=True, emails=False` |
| 4 | FactOrderItems KPI reconciliation | PASS | `orders=6981, items=10000, elig=8916, mature=8508, ret30=1349, rate=15.86%` |
