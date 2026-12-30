# Returns Radar — Power BI Dashboard Development Report

**Phase:** 10 — Professional Power BI Dashboard Development  
**Theme:** `dashboard/returns_radar_theme.json`  
**Curated Data Package:** `dashboard/data/` (`15` validated CSV tables via `src/prepare_dashboard_data.py`)  
**Semantic Model Spec:** `docs/powerbi_data_model.md`  
**DAX Measures Spec:** `docs/powerbi_measures.md`

> [!WARNING]
> **PBIX & Screenshot Status: `BLOCKED` — Microsoft Power BI Desktop Not Installed**  
> Re-verified on 2026-12-30 across `PATH`, Windows Uninstall registry keys, Microsoft Store/Appx packages (`*PowerBI*`), and `C:\Program Files` / `Program Files (x86)` — **`PBIDesktop.exe` is not installed**. Per Phase 10 instructions, no software was installed automatically, no `.pbix` file was fabricated, and no mockup images were substituted for screenshots.

> **Synthetic Data Disclaimer:** All curated data reflects **synthetic, anonymised e-commerce data** — not actual Myntra data.

---

## A. Power BI Environment

| Check | Result |
| --- | --- |
| `PBIDesktop` on `PATH` | `NOT FOUND` |
| Registry (`HKLM` / `WOW6432Node` / `HKCU`) | `NONE` |
| Store / Appx (`*PowerBI*`) | `NONE` |
| Standard `Program Files` paths | `False` |
| Actual `.pbix` created (`dashboard/Returns_Radar.pbix`) | **`BLOCKED`** (application missing) |
| Actual screenshots (`dashboard/screenshots/*.png`) | **`BLOCKED`** (no Power BI Desktop renderer) |

---

## B. Dashboard Data Sources (`dashboard/data/`)

All `15` curated CSV tables generated read-only by `src/prepare_dashboard_data.py` (see `reports/dashboard_data_report.md` for full grain and PK inventory):

- **Dimensions (`6`):** `DimBusinessType` (`4`), `DimBrand` (`10`), `DimProduct` (`80`), `DimGeography` (`36`), `DimWarehouse` (`5`), `DimDate` (`121` days: `2026-09-01`–`2026-12-30`).
- **Core Fact (`1`):** `FactOrderItems` (`10,000` rows × `34` cols; exact order-item grain, dynamic 30d window flags).
- **Analytical Facts (`8`):** `FactBaselineMetrics` (`112`), `FactAnomalies` (`764`), `FactAnomalySignals` (`216`), `FactRootCauseIssues` (`124`), `FactRootCauseContributors` (`8,582`), `FactRootCauseEvidence` (`772`), `FactBusinessRecommendations` (`89`), `FactRollingMetrics` (`88`).

---

## C–D. Semantic Model & Relationships

Documented in full in `docs/powerbi_data_model.md`:
- Pure single-direction (`1:*`) star schema around `FactOrderItems` (zero M:N, zero bidirectional filters).
- Role-playing `DimDate` relationships: `order_date_key` (active), `delivered_date_key` (inactive, used via `USERELATIONSHIP`), `return_initiated_date_key` (inactive, used via `USERELATIONSHIP`).
- RCA parent-child 1:* hierarchy: `FactRootCauseIssues` → `FactRootCauseContributors`, `FactRootCauseEvidence`, `FactBusinessRecommendations`.
- Heterogeneous analytical tables (`FactBaselineMetrics`, `FactAnomalies`, `FactAnomalySignals`) kept intentionally disconnected to prevent misleading cross-filters.

---

## E. DAX Measures

All `34` analytical measures + `6` Page 5 honest placeholder measures documented in `docs/powerbi_measures.md`, matching SQL and Python definitions verbatim. `Positive Excess Returns (Selected Partition)` guards against summing across overlapping dimensions via `HASONEVALUE(FactRootCauseContributors[dimension])`.

---

## F. Page 1 Design — `01 - Executive Overview`

- **Header:** `RETURNS RADAR` / `E-COMMERCE RETURNS INTELLIGENCE` + snapshot badge (`Data As Of: 2026-12-30 | 30-Day Mature Cohort Window | Synthetic Data`).
- **KPI Cards (6):** `Total Orders` (`6,981`), `Eligible Delivered Items` (`8,916`), `Returned Within 30 Days` (`1,349`), `Overall Cohort Return Rate` (`15.86%`), `Priority-Flagged Issues` (`27`), `Critical Issues` (`2`).
- **Visuals (6):** Daily return initiation trend (`Daily Return Initiations`), monthly cohort return-rate trend (`Monthly Cohort Return Rate`), top 10 brands by cohort return rate, top 10 brands by returned-item volume, standardised return reason distribution, anomaly priority distribution.
- **Slicers:** Date (`DimDate`), Brand (`DimBrand`), Business Type (`DimBusinessType`), Category (`DimProduct`), City (`DimGeography`), Payment Mode (`FactOrderItems`).

## G. Page 2 Design — `02 - Brand Performance`

- **Detail Matrix:** Brand, Business Type, Mature Delivered Items, Returned (30d), Completed (30d), Open (30d), Current Rate, Historical Baseline, Diff (pp), Sample-Size Status.
- **Visuals (6):** Return rate by brand, historical baseline vs current rate clustered bar, brand cohort trend (`delivered_date`), returned-volume share, performance by business type, post-baseline comparison chart. Single-brand selection enabled with sample-size callout.

## H. Page 3 Design — `03 - Root Cause Analysis`

- **Visuals (10):** Top 10 SKUs by positive excess returns (`dimension='sku'`), style-level performance, size distribution, standardised 6-category reason chart, original `return_reason_original` chart (surfacing `Late Delivery / Logistics`), subreason breakdown, city-wise performance, warehouse performance, customer cohort/return-band comparison, COD vs Prepaid comparison.
- **Contributor Table:** `issue_id`, `contributor_key`, delivered, returned, rate, benchmark, excess returns, contribution %, `dominant_original_reason` (strictly filtered to one partition at a time; labelled *probable explanation, unverified*).

## I. Page 4 Design — `04 - Anomaly and Issue Tracker`

- **KPI Cards (5):** `Canonical Business Issues` (`124`), `Critical Issues` (`2`), `High Priority Issues` (`5`), `Watchlist Issues` (`20` unique canonical / `25` raw segment flags), `Signal-Only Findings` (`97`).
- **Visuals (7):** Priority distribution, issues by canonical dimension, issues by brand, issues by category, detection methods triggered, evidence strength distribution, recommended functional owners.
- **Register Table:** `issue_id`, `priority`, `canonical_dimension`, `canonical_segment`, `curr_return_rate_pct`, `hist_return_rate_pct`, `diff_pp`, `z_score`, `methods_triggered`, `top_original_reason`, `probable_driver`, `evidence_strength`, `functional_owner`, `recommended_action`.
- **Safeguard:** Zero fabricated Open/In Progress/Resolved statuses, completion dates, or employee names (deferred to Phase 11).

## J. Page 5 Design — `05 - Impact Tracking`

- **Six placeholder cards** displaying verbatim `"Awaiting Intervention Data"`: Pre-Intervention Return Rate, Post-Intervention Return Rate, Percentage-Point Change, Relative Reduction, Fix Implementation Rate, Intervention Timeline area.
- **Notice banner:** *"Impact measurement will become available after intervention tracking and outcome data are implemented."*
- Zero fabricated improvements or simulated fixes.

---

## K. Interactivity

- Consistent left/top navy navigation buttons across all 5 pages using `dashboard/returns_radar_theme.json`.
- Single-direction slicers on `FactOrderItems` star dimensions, Brand/SKU drill-through pages configured from Pages 2–4, report-page tooltips showing `n0`, `n1`, `completed`, `open`, and `top_original_reason`, dynamic titles showing selected brand/dimension, and bookmark-based Reset Filters button.

---

## L. Validation Results

- **Dashboard data package (`src/prepare_dashboard_data.py`):** Verified unique PKs across all `15` tables, referential integrity across all `12` declared FK checks, zero customer PII, and exact KPI parity with SQLite & Python (`orders=6,981`, `items=10,000`, `eligible=8,916`, `mature=8,508`, `returned_30d=1,349`, `rate=15.86%`).
- **Automated `pytest` suite (`.\.venv\Scripts\pytest.exe -v`):** **`120 passed in 35.49s`** (zero warnings; `10/10` Phase 10 tests in `tests/test_dashboard_data.py` + `110/110` regression across Phases 03–09, verifying PK/FK integrity, row counts, SQL/Python/Dashboard KPI parity, zero PII, zero fabricated impact metrics, non-overlapping partition discipline, and absence of any fabricated `.pbix` file).

---

## M. Screenshots (`dashboard/screenshots/`)

| Required File | Status |
| --- | --- |
| `executive_overview.png` | **BLOCKED** — requires Power BI Desktop |
| `brand_performance.png` | **BLOCKED** — requires Power BI Desktop |
| `root_cause_analysis.png` | **BLOCKED** — requires Power BI Desktop |
| `anomaly_issue_tracker.png` | **BLOCKED** — requires Power BI Desktop |
| `impact_tracking.png` | **BLOCKED** — requires Power BI Desktop |

---

## N. Limitations

1. **Power BI Desktop missing:** Actual `.pbix` authoring, manual visual inspection, and live screenshot capture cannot occur on this machine.
2. **Heterogeneous analytical tables:** `FactBaselineMetrics`, `FactAnomalies`, and `FactAnomalySignals` stay disconnected from `DimBrand`/`DimProduct` to preserve grain integrity.
3. **Synthetic data & unverified causes:** No real Myntra records, no confirmed root causes, and no Phase 11/12 intervention data.

---

## O. Outstanding Issues

1. Install **Microsoft Power BI Desktop** (Windows Store or Microsoft official installer) when ready to import `dashboard/data/*.csv`, apply `dashboard/returns_radar_theme.json`, paste DAX measures from `docs/powerbi_measures.md`, build the 5 pages, save `dashboard/Returns_Radar.pbix`, and capture the 5 PNG screenshots.
