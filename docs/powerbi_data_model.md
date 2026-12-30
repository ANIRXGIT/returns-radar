# Power BI Semantic Data Model — Returns Radar

*Status: COMPLETE — implemented in `dashboard/Returns_Radar.pbix` (Microsoft Power BI Desktop `2.161.851.0`)*

> **Synthetic Data Disclaimer:** All tables contain **synthetic, anonymised e-commerce data** — not actual Myntra data. No customer PII or fabricated intervention outcomes exist.

## 1. Star-Schema Architecture

```mermaid
flowchart LR
    DB["DimBrand (brand_key)"] -->|1:M single| FOI["FactOrderItems (order_item_id)"]
    DBT["DimBusinessType (business_type_key)"] -->|1:M single| FOI
    DP["DimProduct (sku_key)"] -->|1:M single| FOI
    DG["DimGeography (pincode_key)"] -->|1:M single| FOI
    DW["DimWarehouse (warehouse_key)"] -->|1:M single| FOI
    DD["DimDate (date_key)"] -->|1:M active: order_date_key| FOI
    DD -.->|1:M inactive: delivered_date_key| FOI
    DD -.->|1:M inactive: return_initiated_date_key| FOI
    DD -->|1:M active: delivered_date_key| FRM["FactRollingMetrics"]

    FRCI["FactRootCauseIssues (issue_id)"] -->|1:M single| FRCC["FactRootCauseContributors"]
    FRCI -->|1:M single| FRCE["FactRootCauseEvidence"]
    FRCI -->|1:M single| FBR["FactBusinessRecommendations"]
    FBR -->|1:1 single| FA["FactActions (action_id)"]
    FA -->|1:1 single| FII["FactInterventionImpact (action_id)"]
    FRCI -->|1:M single| FII
```

## 2. Table Inventory, Grain & Keys

| Table (`dashboard/data/*.csv`) | Role | Rows | Primary Key | Grain |
| --- | --- | ---: | --- | --- |
| `FactOrderItems` | Core Transactional Fact | `10,000` | `order_item_id` | One order line item (`quantity = 1`) |
| `DimBrand` | Dimension | `10` | `brand_key` | One synthetic brand |
| `DimBusinessType` | Dimension | `4` | `business_type_key` | One sourcing model |
| `DimProduct` | Dimension | `80` | `sku_key` | One SKU / style / category / subcategory |
| `DimGeography` | Dimension | `36` | `pincode_key` | One 6-digit pincode and city |
| `DimWarehouse` | Dimension | `5` | `warehouse_key` | One fulfillment warehouse |
| `DimDate` | Dimension | `121` | `date_key` | One calendar day (`2026-09-01` to `2026-12-30`) |
| `FactRollingMetrics` | Time-Series Fact | `88` | `delivered_date_key` | One mature `delivered_date` (7d rolling cohort) |
| `FactRootCauseIssues` | RCA Parent Fact | `124` | `issue_id` | One canonical consolidated business issue |
| `FactRootCauseContributors` | RCA Child Fact | `8,582` | `contributor_record_id` | One `(issue_id, dimension, contributor_key)` |
| `FactRootCauseEvidence` | RCA Child Fact | `772` | `evidence_id` | One supporting evidence observation |
| `FactBusinessRecommendations` | RCA Child Fact | `89` | `recommendation_id` | One evidence-linked recommendation |
| `FactBaselineMetrics` | Standalone Analytical Table | `112` | `baseline_metric_id` | Heterogeneous dimensions (`platform`, `brand`, `sku`, `peer_group`, etc.) |
| `FactAnomalies` | Standalone Analytical Table | `764` | `segment_record_id` | Heterogeneous 11-dimension segment detection register |
| `FactAnomalySignals` | Standalone Audit Table | `216` | `signal_id` | Individual detection-method audit signals |
| `FactActions` | Action Register Fact (Phase 11/12) | `89` | `action_id` | One proposed/tracked action (`45` cols incl. `intervention_effective_date`, `impact_measurement_status`, `impact_last_calculated_date`) |
| `FactActionSummary` | Issue-Level Action Fact (Phase 11) | `89` | `issue_id` | One canonical business issue with aggregated action counts |
| `FactInterventionImpact` | Impact Fact (Phase 12) | `89` | `action_id` | One action's pre/post impact evaluation (`26` cols; blank rates when unmeasured) |
| `FactImpactSummary` | Standalone KPI Summary (Phase 12) | `16` | `metric` | Key-value impact readiness, weighted pre/post rates, and implementation rate |

## 3. Declared Relationships (No M:N, Single-Direction Only)

| From (1-side) | To (*-side) | Cardinality | Cross-Filter Direction | Active? | Purpose |
| --- | --- | --- | --- | --- | --- |
| `DimBrand[brand_key]` | `FactOrderItems[brand_key]` | 1 : * | Single (`Dim → Fact`) | Active | Brand slicing |
| `DimBusinessType[business_type_key]` | `FactOrderItems[business_type_key]` | 1 : * | Single (`Dim → Fact`) | Active | Sourcing-model slicing |
| `DimProduct[sku_key]` | `FactOrderItems[sku_key]` | 1 : * | Single (`Dim → Fact`) | Active | Category / subcategory / style / SKU slicing |
| `DimGeography[pincode_key]` | `FactOrderItems[pincode_key]` | 1 : * | Single (`Dim → Fact`) | Active | City / pincode slicing |
| `DimWarehouse[warehouse_key]` | `FactOrderItems[warehouse_key]` | 1 : * | Single (`Dim → Fact`) | Active | Warehouse slicing |
| `DimDate[date_key]` | `FactOrderItems[order_date_key]` | 1 : * | Single (`Dim → Fact`) | Active | Order-date filtering |
| `DimDate[date_key]` | `FactOrderItems[delivered_date_key]` | 1 : * | Single (`Dim → Fact`) | **Inactive** (`USERELATIONSHIP`) | Cohort delivery-date analysis |
| `DimDate[date_key]` | `FactOrderItems[return_initiated_date_key]` | 1 : * | Single (`Dim → Fact`) | **Inactive** (`USERELATIONSHIP`) | Daily/weekly/monthly return-initiation activity |
| `DimDate[date_key]` | `FactRollingMetrics[delivered_date_key]` | 1 : 1 / 1 : * | Single (`Dim → Fact`) | Active | 7-day rolling cohort series |
| `FactRootCauseIssues[issue_id]` | `FactRootCauseContributors[issue_id]` | 1 : * | Single (`Parent → Child`) | Active | Drill from canonical issue to contributors |
| `FactRootCauseIssues[issue_id]` | `FactRootCauseEvidence[issue_id]` | 1 : * | Single (`Parent → Child`) | Active | Drill from canonical issue to evidence |
| `FactRootCauseIssues[issue_id]` | `FactBusinessRecommendations[issue_id]` | 1 : * | Single (`Parent → Child`) | Active | Drill from canonical issue to actions |
| `FactBusinessRecommendations[recommendation_id]` | `FactActions[recommendation_id]` | 1 : 1 | Both *(TOM requires `bothDirections` on 1:1)* | Active | Map recommendation to tracked intervention |
| `FactActions[action_id]` | `FactInterventionImpact[action_id]` | 1 : 1 | Both *(TOM requires `bothDirections` on 1:1)* | Active | Join operational status to measured pre/post evaluation |
| `FactRootCauseIssues[issue_id]` | `FactActionSummary[issue_id]` | 1 : 1 | Both *(TOM requires `bothDirections` on 1:1)* | Active | Avoid double-counting multi-action issues |

## 4. Known Modeling Limitations & Safeguards

- **Intentionally disconnected tables:** `FactBaselineMetrics`, `FactAnomalies`, `FactAnomalySignals`, and `FactImpactSummary` store heterogeneous grains (`platform`, `brand`, `sku`, `warehouse`, `city`, `pincode`, `category`, `business_type`, or summary metric rows) in a single label column. Linking them directly to `DimBrand` or `DimProduct` would create misleading cross-filters and risk accidental double-counting. Slice them via explicit `dimension` or `metric` filters instead.
- **No direct duplicate link:** Do not activate both `FactRootCauseIssues → FactBusinessRecommendations → FactActions → FactInterventionImpact` and `FactRootCauseIssues → FactInterventionImpact` simultaneously (to avoid ambiguous filter paths); keep `FactActions[action_id] → FactInterventionImpact[action_id]` active and any `FactRootCauseIssues[issue_id] → FactInterventionImpact[issue_id]` link inactive or omitted.
- **No many-to-many joins; `1:*` strictly single-direction:** All `12` `1:*` relationships propagate strictly single-direction (`1 → *`) to prevent ambiguous filter paths and transaction inflation. Power BI's Tabular Object Model (TOM) requires `bothDirections` on the `3` strict `1:1` relationships (`FactBusinessRecommendations ↔ FactActions`, `FactActions ↔ FactInterventionImpact`, `FactRootCauseIssues ↔ FactActionSummary`).
- **Degenerate `size` attribute:** `size` resides on `FactOrderItems` rather than `DimProduct` because one SKU spans multiple order-item sizes.
- **No overlapping excess-return sums:** `FactRootCauseContributors[positive_excess_returns]` may only be summed within a single `(issue_id, dimension)` partition.
- **SQLite optional connectivity:** Power BI Desktop users can either load `dashboard/data/*.csv` directly (zero ODBC driver needed) or connect to `database/returns_radar.db` via a local SQLite ODBC driver.
