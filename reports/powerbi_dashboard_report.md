# Returns Radar — Power BI Dashboard Development Report

**Status:** **`COMPLETE`** (genuine binary `.pbix` built, refreshed, reopened & verified in Microsoft Power BI Desktop `2.161.851.0`)  
**Report File:** `dashboard/Returns_Radar.pbix` (`1,095,637` bytes ≈ `1.04 MB`, embedded VertiPaq cache)  
**Theme:** `dashboard/returns_radar_theme.json` (`Returns Radar Enterprise Theme`)  
**Curated Data Package:** `dashboard/data/` (`19` CSV tables: `15` Phase 10 tables + `4` Phase 11/12 action/impact tables)  
**Semantic Model Spec:** `docs/powerbi_data_model.md`  
**DAX Measures Spec:** `docs/powerbi_measures.md`

> **Synthetic Data Disclaimer:** All curated data reflects **synthetic, anonymised e-commerce data** (`SEED = 42`) — not actual Myntra data. Page 5 honestly displays `"Awaiting Intervention Data"` / `"Unavailable"` with zero fabricated outcomes.

---

## A. Power BI Environment

| Check | Result |
| --- | --- |
| Installed Executable | `C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe` |
| Version | `2.161.851.0` (`26.12`, x64) |
| Actual `.pbix` created | **`PASS`** — `dashboard/Returns_Radar.pbix` (`1,095,637` bytes) |
| Reopen Validation | **`PASS`** — reopened directly from disk in a fresh Power BI Desktop session with zero errors and live embedded VertiPaq data |
| Actual screenshots | **`PASS`** — all `5` live-rendered `1657×932` PNG captures saved in `dashboard/screenshots/` |

---

## B. Dashboard Data Sources (`dashboard/data/`)

All `19` tables imported via Power Query M (`Csv.Document`, UTF-8, `en-US` locale, parameterized via `DataFolder`):

- **Dimensions (`6`):** `DimBusinessType` (`4`), `DimBrand` (`10`), `DimProduct` (`80`), `DimGeography` (`36`), `DimWarehouse` (`5`), `DimDate` (`121` days: `2026-09-01`–`2026-12-30`).
- **Core Fact (`1`):** `FactOrderItems` (`10,000 × 34`, exact order-item grain, dynamic 30d window flags).
- **Analytical Facts (`8`):** `FactBaselineMetrics` (`112`), `FactAnomalies` (`764`), `FactAnomalySignals` (`216`), `FactRootCauseIssues` (`124`), `FactRootCauseContributors` (`8,582`), `FactRootCauseEvidence` (`772`), `FactBusinessRecommendations` (`89`), `FactRollingMetrics` (`88`).
- **Action & Impact Facts (`4`):** `FactActions` (`89 × 45`), `FactActionSummary` (`89`), `FactInterventionImpact` (`89 × 26`), `FactImpactSummary` (`16`).

---

## C. Semantic Model & Relationships (`15` Declared)

- **12 `1:*` relationships:** Strictly `oneDirection` (including `DimDate` active on `order_date_key` and inactive on `delivered_date_key` / `return_initiated_date_key` via `USERELATIONSHIP`).
- **3 `1:1` relationships:** `bothDirections` (required by Power BI's Tabular Object Model for `1:1` cardinality: `FactBusinessRecommendations ↔ FactActions`, `FactActions ↔ FactInterventionImpact`, `FactRootCauseIssues ↔ FactActionSummary`).
- **Zero M:N relationships**; heterogeneous analytical tables (`FactBaselineMetrics`, `FactAnomalies`, `FactAnomalySignals`, `FactImpactSummary`) remain intentionally disconnected.

---

## D. Live DAX Measures (`44` Total)

Implemented all `44` live DAX measures documented in `docs/powerbi_measures.md` (`34` analytical + `10` Page 5 action/impact measures):
- `FactOrderItems` (`22`), `FactRootCauseIssues` (`9`), `FactRootCauseContributors` (`2`), `FactBusinessRecommendations` (`1`), `FactActions` (`3`), `FactInterventionImpact` (`7`).

---

## E. Verified Live KPI Parity (Power BI vs SQL vs Python)

| Metric | SQLite | Python | Power BI (Live) | Status |
| --- | ---: | ---: | ---: | --- |
| Total Orders | `6,981` | `6,981` | `6,981` | `PASS` |
| Eligible Delivered Items | `8,916` | `8,916` | `8,916` | `PASS` |
| Mature Delivered Items | `8,508` | `8,508` | `8,508` | `PASS` |
| Returned Within 30 Days (Mature) | `1,349` | `1,349` | `1,349` | `PASS` |
| Completed / Open Returns (30d) | `1,191` / `158` | `1,191` / `158` | `1,191` / `158` | `PASS` |
| Overall Cohort Return Rate | `15.86%` | `15.86%` | `15.86%` | `PASS` |
| Historical Platform Baseline | — | `14.81%` | `14.81%` | `PASS` |
| Brand Excess Returns (Overall) | — | `+89.0` | `+89.0` | `PASS` |
| Canonical Business Issues | — | `124` | `124` | `PASS` |
| Priority-Flagged / Critical / High / Watchlist / Signal-Only | — | `27` / `2` / `5` / `20` / `97` | `27` / `2` / `5` / `20` / `97` | `PASS` |
| Contributor Records / Strong Evidence Issues | — | `8,582` / `15` | `8,582` / `15` | `PASS` |
| Return Reason Totals (6 Categories) | `1,349` | `1,349` | `402+359+222+194+121+51 = 1,349` | `PASS` |
| Implementation Rate / Pre-Post Impact | — | `Unavailable` | `Unavailable` / `Awaiting Intervention Data` | `PASS` |

*(On Page 3, `Positive Excess Returns (Selected Partition)` displays `(Blank)` when multiple partitions are unfiltered, confirming the `HASONEVALUE` anti-double-counting guard works live inside VertiPaq.)*

---

## F. Screenshots (`dashboard/screenshots/`)

| Page | File | Resolution | Size | Status |
| --- | --- | --- | ---: | --- |
| `01 - Executive Overview` | `executive_overview.png` | `1657×932` | `147,551 B` | `VERIFIED` |
| `02 - Brand Performance` | `brand_performance.png` | `1657×932` | `166,807 B` | `VERIFIED` |
| `03 - Root Cause Analysis` | `root_cause_analysis.png` | `1657×932` | `186,378 B` | `VERIFIED` |
| `04 - Anomaly and Issue Tracker` | `anomaly_issue_tracker.png` | `1657×932` | `183,978 B` | `VERIFIED` |
| `05 - Impact Tracking` | `impact_tracking.png` | `1657×932` | `163,834 B` | `VERIFIED` |

All 5 pages use the custom navy/teal/amber/orange/red enterprise theme (`ReturnsRadarTheme.json`), consistent dark navy headers, built-in interactive `pageNavigator` tabs, dropdown slicers, cross-filtering, and exact synthetic-data disclaimers.

---

## G. Limitations

1. **Refresh path:** Opening `Returns_Radar.pbix` requires no refresh to explore (embedded VertiPaq cache). Refreshing from CSV on another machine requires updating the Power Query `DataFolder` parameter to that machine's `dashboard/data` path.
2. **Actual intervention outcomes:** Page 5 honestly remains `"Awaiting Intervention Data"` / `"Unavailable"` until real actions are approved, resolved, assigned a human-confirmed `intervention_effective_date`, and post-intervention cohorts mature.
3. **Synthetic data:** All findings represent simulated e-commerce records and unverified root causes.
