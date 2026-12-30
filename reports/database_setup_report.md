# Returns Radar — Database Setup Report

**Phase:** 04 — SQLite Database Setup and Data Ingestion  
**Builder Script:** `src/load_database.py`  
**Schema DDL:** `sql/schema.sql`  
**Integrity Queries:** `sql/data_quality.sql`

---

## SECTION A: Database Overview

| Property | Value |
| --- | --- |
| Database location | `database/returns_radar.db` |
| SQLite version | `3.45.3` |
| Database file size | `5,607,424` bytes (`5.35 MB`) |
| Tables | `dataset_metadata, order_items` |
| Total records (`order_items`) | `10,000` |
| Total columns (`order_items`) | `31` |
| Analytical indexes | `15` |
| Schema version | `1.0.0` |

---

## SECTION B: Schema Details

### Table: `order_items`

| cid | Column | SQLite Type | Not Null | Primary Key |
| ---: | --- | --- | --- | --- |
| 0 | `order_id` | `TEXT` | YES |  |
| 1 | `order_item_id` | `TEXT` | NO | PK |
| 2 | `order_date` | `TEXT` | YES |  |
| 3 | `shipped_date` | `TEXT` | NO |  |
| 4 | `delivered_date` | `TEXT` | NO |  |
| 5 | `return_initiated_date` | `TEXT` | NO |  |
| 6 | `return_completed_date` | `TEXT` | NO |  |
| 7 | `brand` | `TEXT` | YES |  |
| 8 | `business_type` | `TEXT` | YES |  |
| 9 | `category` | `TEXT` | YES |  |
| 10 | `subcategory` | `TEXT` | YES |  |
| 11 | `style_id` | `TEXT` | YES |  |
| 12 | `sku` | `TEXT` | YES |  |
| 13 | `size` | `TEXT` | YES |  |
| 14 | `customer_id` | `TEXT` | YES |  |
| 15 | `customer_cohort` | `TEXT` | YES |  |
| 16 | `customer_return_band` | `TEXT` | YES |  |
| 17 | `city` | `TEXT` | YES |  |
| 18 | `pincode` | `TEXT` | YES |  |
| 19 | `payment_mode` | `TEXT` | YES |  |
| 20 | `warehouse_id` | `TEXT` | YES |  |
| 21 | `item_value` | `REAL` | YES |  |
| 22 | `discount` | `REAL` | YES |  |
| 23 | `delivery_status` | `TEXT` | YES |  |
| 24 | `return_status` | `TEXT` | YES |  |
| 25 | `return_reason` | `TEXT` | NO |  |
| 26 | `return_reason_original` | `TEXT` | NO |  |
| 27 | `return_subreason` | `TEXT` | NO |  |
| 28 | `quantity` | `INTEGER` | YES |  |
| 29 | `is_eligible_delivered` | `INTEGER` | YES |  |
| 30 | `cohort_maturity_status` | `TEXT` | YES |  |

**Key Constraints (`sql/schema.sql`):**
- `PRIMARY KEY (order_item_id)`
- ISO date format checks (`YYYY-MM-DD`) on all 5 date columns
- `item_value > 0`, `discount >= 0`, `discount < item_value`, `quantity = 1`
- `is_eligible_delivered IN (0, 1)` matched strictly to `delivery_status = 'Delivered'`
- Anonymised `customer_id` (`CUST-XXXXX`) and 6-digit `pincode` checks
- Enum checks for `business_type`, `customer_cohort`, `customer_return_band`, `payment_mode`, `delivery_status`, `return_status`, `return_reason` (6 standard categories), and `cohort_maturity_status`
- Conditional chronological checks and delivery/return lifecycle pairing checks (preserving legitimate `NULL`s)

### Table: `dataset_metadata`

| cid | Column | SQLite Type | Not Null | Primary Key |
| ---: | --- | --- | --- | --- |
| 0 | `dataset_name` | `TEXT` | NO | PK |
| 1 | `source_file` | `TEXT` | YES |  |
| 2 | `source_sha256` | `TEXT` | YES |  |
| 3 | `total_records` | `INTEGER` | YES |  |
| 4 | `total_columns` | `INTEGER` | YES |  |
| 5 | `data_as_of_date` | `TEXT` | YES |  |
| 6 | `observation_window_days` | `INTEGER` | YES |  |
| 7 | `database_schema_version` | `TEXT` | YES |  |
| 8 | `loaded_at_utc` | `TEXT` | YES |  |

### Analytical Indexes

| Index Name | Table | Purpose |
| --- | --- | --- |
| `idx_order_items_brand` | `order_items` | Brand-level slicing and comparison |
| `idx_order_items_business_type` | `order_items` | Sourcing-model grouping |
| `idx_order_items_city` | `order_items` | City-level geographic slicing |
| `idx_order_items_cohort_maturity_status` | `order_items` | Mature vs Immature cohort filtering |
| `idx_order_items_customer_id` | `order_items` | Customer history and repeat-order lookups |
| `idx_order_items_delivered_date` | `order_items` | Delivered-date cohort and maturity cutoffs |
| `idx_order_items_delivery_status` | `order_items` | Delivered vs Cancelled vs RTO filtering |
| `idx_order_items_order_date` | `order_items` | Order-date trend and window filtering |
| `idx_order_items_payment_mode` | `order_items` | Prepaid vs COD segmentation |
| `idx_order_items_pincode` | `order_items` | Pincode-level last-mile drill-downs |
| `idx_order_items_return_initiated_date` | `order_items` | Daily return-initiation activity scans |
| `idx_order_items_return_status` | `order_items` | Separate return lifecycle filtering |
| `idx_order_items_sku` | `order_items` | SKU-level issue diagnostics |
| `idx_order_items_style_id` | `order_items` | Style-level rollups across variants |
| `idx_order_items_warehouse_id` | `order_items` | Warehouse-level operational diagnostics |

---

## SECTION C: Data Ingestion

| Field | Value |
| --- | --- |
| Source CSV | `data/processed/cleaned_orders.csv` |
| Source SHA-256 | `7762CA08CBC2F51F7774EC3F2C28E395870D1F223D4E5FBB1453C5A97F4F20D8` |
| Imported records | `10,000` |
| Failed records | `0` |
| Atomic load strategy | Temporary DB in `database/` + transactional parameterised `executemany` + `os.replace` |
| `dataset_name` | `orders_cleaned` |
| `data_as_of_date` | `2026-12-30` |
| `observation_window_days` | `30` |
| `database_schema_version` | `1.0.0` |
| `loaded_at_utc` | `2026-12-30T04:17:54Z` |

---

## SECTION D: Integrity Validation (`sql/data_quality.sql`)

| # | Validation Check | Actual | Expected | Result |
| ---: | --- | ---: | ---: | --- |
| 1 | Total record count | `10000` | `10000` | PASS |
| 2 | Unique order_item_id count | `10000` | `10000` | PASS |
| 3 | Duplicate order_item_id identifiers | `0` | `0` | PASS |
| 4 | Missing mandatory identifiers | `0` | `0` | PASS |
| 5 | Invalid financial values (item_value / discount) | `0` | `0` | PASS |
| 6 | Incorrect quantity values (MVP quantity != 1) | `0` | `0` | PASS |
| 7 | Invalid delivery statuses | `0` | `0` | PASS |
| 8 | Invalid return statuses | `0` | `0` | PASS |
| 9 | Returned / Return Initiated items missing valid return info | `0` | `0` | PASS |
| 10 | Non-returned items with populated return fields | `0` | `0` | PASS |
| 11 | Invalid standardised return-reason categories | `0` | `0` | PASS |
| 12 | Incorrect cohort maturity classifications (vs metadata window) | `0` | `0` | PASS |
| 13 | Cancelled or RTO records incorrectly marked eligible delivered | `0` | `0` | PASS |
| 14 | Invalid chronological date sequences | `0` | `0` | PASS |
| 15 | `PRAGMA integrity_check` | `ok` | `ok` | PASS |
| 16 | `PRAGMA foreign_key_check` | `0` | `0` | PASS |

**Failed checks:** `0`

---

## SECTION E: Automated Tests (`tests/test_database.py`)

Executed via `.\.venv\Scripts\pytest.exe -v` (full suite including Phase 03 regression tests):

| Suite | Executed | Passed | Failed | Runtime |
| --- | ---: | ---: | ---: | --- |
| `tests/test_database.py` | 14 | 14 | 0 | — |
| `tests/test_clean_data.py` (regression) | 13 | 13 | 0 | — |
| **Total** | **27** | **27** | **0** | `2.13s` |

All 14 Phase 04 database tests passed: database file existence, both required tables present, 31 columns matching `cleaned_orders.csv`, `order_item_id` primary key, 10,000 records, zero duplicate IDs, exact CSV-to-DB cell matching (values + NULL masks), metadata accuracy, all 15 analytical indexes present, `CHECK` constraint enforcement (6 invalid-row mutations rejected with `IntegrityError`), `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, all 14 `sql/data_quality.sql` checks passing, and reproducible atomic reload with zero duplicates.

---

## SECTION F: Outstanding Issues

1. **No dedicated SQLite CLI/GUI client detected:** Python's stdlib `sqlite3` (`3.45.3`) handles building and querying `database/returns_radar.db` programmatically. Install DB Browser for SQLite, DBeaver, or a VS Code SQLite extension later if interactive inspection is desired.
2. **Microsoft Power BI Desktop not yet installed:** Required in the dashboard phase (noted since Phase 01).
3. **No business KPIs or anomaly detection implemented yet:** Deferred to subsequent analytical phases as required.
