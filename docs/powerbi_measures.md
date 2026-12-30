# Power BI DAX Measure Library — Returns Radar

*Status: COMPLETE — all `44` live DAX measures (`34` analytical + `10` Page 5 action/impact) implemented in `dashboard/Returns_Radar.pbix` (Microsoft Power BI Desktop `2.161.851.0`)*

> **Governance Rule:** Every DAX measure below implements the **exact same definitions** as `sql/analytical_views.sql` and `src/metrics.py`. Cohort return rates use ONLY `Mature` eligible delivered items within the 30-day observation window (`returned_in_30d_flag`). **Do not sum** excess returns across overlapping dimensions (`brand`, `sku`, `warehouse`, `city`).

---

## 1. Executive Metrics (`FactOrderItems`)

```dax
Total Orders =
DISTINCTCOUNT ( FactOrderItems[order_id] )

Total Order Items =
COUNTROWS ( FactOrderItems )

Eligible Delivered Items =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[is_eligible_delivered] = 1 )

Mature Delivered Items =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[is_mature_delivered] = 1 )

Immature Delivered Items =
CALCULATE (
    COUNTROWS ( FactOrderItems ),
    FactOrderItems[is_eligible_delivered] = 1,
    FactOrderItems[cohort_maturity_status] = "Immature"
)

Returned Within 30 Days =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[returned_in_30d_flag] = 1 )

Completed Returns Within 30 Days =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[completed_in_30d_flag] = 1 )

Open Returns Within 30 Days =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[open_in_30d_flag] = 1 )

Overall Cohort Return Rate =
DIVIDE ( [Returned Within 30 Days], [Mature Delivered Items], BLANK () )

Cancelled Items =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[delivery_status] = "Cancelled" )

RTO Items =
CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[delivery_status] = "RTO" )
```

*(Format `Overall Cohort Return Rate` as `0.00%`.)*

---

## 2. Anomaly & Canonical Issue Metrics (`FactRootCauseIssues` / `FactAnomalies`)

```dax
Canonical Business Issues =
DISTINCTCOUNT ( FactRootCauseIssues[issue_id] )

Priority-Flagged Issues =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[issue_type] = "priority_flagged"
)

Critical Issues =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[priority] = "Critical",
    FactRootCauseIssues[issue_type] = "priority_flagged"
)

High Priority Issues =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[priority] = "High Priority",
    FactRootCauseIssues[issue_type] = "priority_flagged"
)

Watchlist Issues =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[priority] = "Watchlist",
    FactRootCauseIssues[issue_type] = "priority_flagged"
)

Signal-Only Findings =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[issue_type] = "signal_only"
)

Normal Segments =
CALCULATE ( COUNTROWS ( FactAnomalies ), FactAnomalies[priority] = "Normal" )

Not Evaluated Segments =
CALCULATE ( COUNTROWS ( FactAnomalies ), FactAnomalies[priority] = "Not Evaluated" )
```

---

## 3. Brand Performance Metrics (`FactOrderItems` + `FactBaselineMetrics`)

```dax
Brand Return Rate =
DIVIDE ( [Returned Within 30 Days], [Mature Delivered Items], BLANK () )

Brand Historical Baseline =
VAR SelectedBrand = SELECTEDVALUE ( DimBrand[brand] )
RETURN
IF (
    NOT ISBLANK ( SelectedBrand ),
    DIVIDE (
        CALCULATE (
            MAX ( FactBaselineMetrics[baseline_return_rate_pct] ),
            FactBaselineMetrics[dimension] = "brand",
            FactBaselineMetrics[segment_key] = SelectedBrand
        ),
        100
    ),
    DIVIDE (
        CALCULATE (
            MAX ( FactBaselineMetrics[baseline_return_rate_pct] ),
            FactBaselineMetrics[dimension] = "platform"
        ),
        100
    )
)

Brand Return Rate Difference (pp) =
( [Brand Return Rate] - [Brand Historical Baseline] ) * 100

Brand Returned Item Volume =
[Returned Within 30 Days]

Brand Delivered Item Volume =
[Mature Delivered Items]

Brand Excess Returns =
VAR ExpectedReturns = [Brand Delivered Item Volume] * [Brand Historical Baseline]
RETURN
IF ( NOT ISBLANK ( ExpectedReturns ), [Brand Returned Item Volume] - ExpectedReturns, BLANK () )
```

*(Non-overlap rule: `Brand Excess Returns` is safe at a single `brand` grain. **Never sum** excess returns across overlapping dimensions such as `brand` + `sku` + `warehouse` + `city`.)*

---

## 4. Root Cause Metrics (`FactRootCauseContributors`, `FactRootCauseEvidence`, `FactBusinessRecommendations`)

```dax
Positive Excess Returns (Selected Partition) =
IF (
    HASONEVALUE ( FactRootCauseContributors[dimension] ),
    SUM ( FactRootCauseContributors[positive_excess_returns] ),
    BLANK ()
)

Top Return Reason =
VAR ReasonTable =
    ADDCOLUMNS (
        VALUES ( FactOrderItems[return_reason] ),
        "@cnt", CALCULATE ( COUNTROWS ( FactOrderItems ), FactOrderItems[returned_in_30d_flag] = 1 )
    )
VAR NonBlank = FILTER ( ReasonTable, NOT ISBLANK ( FactOrderItems[return_reason] ) && [@cnt] > 0 )
RETURN
MAXX ( TOPN ( 1, NonBlank, [@cnt], DESC, FactOrderItems[return_reason], ASC ), FactOrderItems[return_reason] )

Contributor Count =
COUNTROWS ( FactRootCauseContributors )

Recommendation Count =
DISTINCTCOUNT ( FactBusinessRecommendations[recommendation_id] )

Strong Evidence Issues =
CALCULATE (
    DISTINCTCOUNT ( FactRootCauseIssues[issue_id] ),
    FactRootCauseIssues[evidence_strength] = "Strong Supporting Evidence"
)
```

*(Notice `Positive Excess Returns (Selected Partition)` deliberately returns `BLANK()` if multiple dimensions are unfiltered together so overlapping partitions are NEVER summed erroneously!)*

---

## 5. Time-Series Metrics (Active & Inactive Role-Playing Date Relationships)

```dax
Daily Return Initiations =
CALCULATE (
    COUNTROWS ( FactOrderItems ),
    FactOrderItems[is_eligible_delivered] = 1,
    NOT ISBLANK ( FactOrderItems[return_initiated_date_key] ),
    USERELATIONSHIP ( DimDate[date_key], FactOrderItems[return_initiated_date_key] )
)

Weekly Return Initiations =
CALCULATE (
    [Daily Return Initiations],
    ALLEXCEPT ( DimDate, DimDate[year_week_monday] )
)

Monthly Return Initiations =
CALCULATE (
    [Daily Return Initiations],
    ALLEXCEPT ( DimDate, DimDate[year_month] )
)

Monthly Cohort Return Rate =
CALCULATE (
    DIVIDE ( [Returned Within 30 Days], [Mature Delivered Items], BLANK () ),
    USERELATIONSHIP ( DimDate[date_key], FactOrderItems[delivered_date_key] )
)
```

*(Never plot `Daily Return Initiations` on the same axis or label it as a cohort return rate.)*

---

## 6. Page 5 — Action Tracking & Intervention Impact Measures (Phases 11–12)

> **Honest Reporting Rule:** Never render `0` or `0.00%` when no actions have been approved or measured. All formulas below return `"Awaiting Intervention Data"` or `"Unavailable"` when counts are zero.

```dax
Approved Actions =
CALCULATE ( COUNTROWS ( FactActions ), FactActions[approval_status] = "Approved" )

Completed Actions =
CALCULATE (
    COUNTROWS ( FactActions ),
    FactActions[approval_status] = "Approved",
    FactActions[action_status] = "Resolved"
)

Implementation Rate =
IF (
    [Approved Actions] = 0,
    "Unavailable",
    FORMAT ( DIVIDE ( [Completed Actions], [Approved Actions] ), "0.00%" )
)

Measured Interventions =
CALCULATE (
    COUNTROWS ( FactInterventionImpact ),
    FactInterventionImpact[measurement_status] = "Measured"
)

Awaiting Intervention Data =
CALCULATE (
    COUNTROWS ( FactInterventionImpact ),
    FactInterventionImpact[measurement_status] IN {
        "Awaiting Approval",
        "Awaiting Intervention",
        "Awaiting Pre-Intervention Data",
        "Awaiting Post-Intervention Data",
        "Awaiting Cohort Maturity"
    }
)

Pre-Intervention Return Rate =
VAR PreDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PreReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
RETURN
IF (
    [Measured Interventions] = 0 || PreDelivered = 0,
    "Awaiting Intervention Data",
    FORMAT ( DIVIDE ( PreReturned, PreDelivered ), "0.00%" )
)

Post-Intervention Return Rate =
VAR PostDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[post_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PostReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[post_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
RETURN
IF (
    [Measured Interventions] = 0 || PostDelivered = 0,
    "Awaiting Intervention Data",
    FORMAT ( DIVIDE ( PostReturned, PostDelivered ), "0.00%" )
)

Percentage-Point Change =
VAR PreDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PreReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PostDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[post_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PostReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[post_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
RETURN
IF (
    [Measured Interventions] = 0 || PreDelivered = 0 || PostDelivered = 0,
    "Awaiting Intervention Data",
    FORMAT ( ( DIVIDE ( PostReturned, PostDelivered ) - DIVIDE ( PreReturned, PreDelivered ) ) * 100, "+0.00;-0.00;0.00" ) & " pp"
)

Relative Return-Rate Reduction =
VAR PreDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PreReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[pre_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PostDelivered =
    CALCULATE (
        SUM ( FactInterventionImpact[post_delivered_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PostReturned =
    CALCULATE (
        SUM ( FactInterventionImpact[post_returned_items] ),
        FactInterventionImpact[measurement_status] = "Measured"
    )
VAR PreRate = DIVIDE ( PreReturned, PreDelivered )
VAR PostRate = DIVIDE ( PostReturned, PostDelivered )
RETURN
IF (
    [Measured Interventions] = 0 || PreDelivered = 0 || PostDelivered = 0 || PreRate = 0,
    "Awaiting Intervention Data",
    FORMAT ( DIVIDE ( PreRate - PostRate, PreRate ), "+0.00%;-0.00%;0.00%" )
)

Impact Page Notice =
IF (
    [Measured Interventions] = 0,
    "Awaiting Intervention Data — no approved, resolved interventions have a confirmed effective date and mature post-intervention cohort yet.",
    "Descriptive pre/post cohort comparison only — does not prove causation."
)
```
