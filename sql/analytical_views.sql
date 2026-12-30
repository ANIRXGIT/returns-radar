-- Returns Radar — Reusable Analytical SQLite Views (Phase 05)
-- Idempotently rebuildable: drops and recreates all 12 analytical views.
-- All cohort return rates use ONLY Mature eligible delivered items and retrieve
-- observation_window_days dynamically from dataset_metadata ('orders_cleaned').
-- Synthetic dataset only — does NOT represent actual Myntra data.

DROP VIEW IF EXISTS vw_warehouse_performance;
DROP VIEW IF EXISTS vw_payment_mode_performance;
DROP VIEW IF EXISTS vw_customer_performance;
DROP VIEW IF EXISTS vw_geographic_performance;
DROP VIEW IF EXISTS vw_sku_performance;
DROP VIEW IF EXISTS vw_category_performance;
DROP VIEW IF EXISTS vw_monthly_return_performance;
DROP VIEW IF EXISTS vw_daily_return_activity;
DROP VIEW IF EXISTS vw_return_reason_distribution;
DROP VIEW IF EXISTS vw_business_type_performance;
DROP VIEW IF EXISTS vw_brand_performance;
DROP VIEW IF EXISTS vw_overall_metrics;

-- -----------------------------------------------------------------------------
-- 1. vw_overall_metrics
-- Single-row executive summary reconciling orders, items, lifecycle states,
-- mature cohorts, in-window returns, and overall cohort return rate.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_overall_metrics AS
WITH cfg AS (
    SELECT data_as_of_date, observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        cfg.data_as_of_date,
        cfg.observation_window_days,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
)
SELECT
    COUNT(DISTINCT order_id) AS total_orders,
    COUNT(*) AS total_order_items,
    SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(CASE WHEN delivery_status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_items,
    SUM(CASE WHEN delivery_status = 'RTO' THEN 1 ELSE 0 END) AS rto_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND return_initiated_date IS NOT NULL THEN 1 ELSE 0 END) AS return_initiations_all,
    SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_all,
    SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_return_requests_all,
    SUM(CASE WHEN return_status = 'Not Returned' THEN 1 ELSE 0 END) AS not_returned_delivered_items,
    SUM(is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS overall_cohort_return_rate_pct,
    MAX(data_as_of_date) AS data_as_of_date,
    MAX(observation_window_days) AS observation_window_days
FROM base;

-- -----------------------------------------------------------------------------
-- 2. vw_brand_performance
-- Brand-level mature cohort return rate, descriptive comparator difference vs
-- overall platform return rate (percentage points), and rate/volume rankings.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_brand_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
),
brand_agg AS (
    SELECT
        brand,
        business_type,
        COUNT(*) AS total_order_items,
        SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
        SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
        SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
        SUM(is_mature_return_in_window) AS returned_in_window,
        SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
        SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
        SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_all,
        SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_all
    FROM base
    GROUP BY brand, business_type
)
SELECT
    ba.brand,
    ba.business_type,
    ba.total_order_items,
    ba.eligible_delivered_items,
    ba.mature_delivered_items,
    ba.immature_delivered_items,
    ba.returned_in_window,
    ba.completed_returns_in_window,
    ba.open_returns_in_window,
    ba.completed_returns_all,
    ba.open_returns_all,
    ROUND(100.0 * ba.returned_in_window / NULLIF(ba.mature_delivered_items, 0), 2) AS cohort_return_rate_pct,
    ROUND(p.platform_rate_raw, 2) AS platform_return_rate_pct,
    ROUND(
        (100.0 * ba.returned_in_window / NULLIF(ba.mature_delivered_items, 0)) - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp,
    RANK() OVER (
        ORDER BY (100.0 * ba.returned_in_window / NULLIF(ba.mature_delivered_items, 0)) DESC, ba.brand ASC
    ) AS rate_rank,
    RANK() OVER (
        ORDER BY ba.returned_in_window DESC, ba.brand ASC
    ) AS volume_rank
FROM brand_agg ba
CROSS JOIN platform p;

-- -----------------------------------------------------------------------------
-- 3. vw_business_type_performance
-- Performance across sourcing models (Private Label, Marketplace, Licensed, Wholesale).
-- -----------------------------------------------------------------------------
CREATE VIEW vw_business_type_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
)
SELECT
    b.business_type,
    COUNT(DISTINCT b.brand) AS brand_count,
    SUM(CASE WHEN b.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(b.is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    SUM(CASE WHEN b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_all,
    SUM(CASE WHEN b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_all,
    ROUND(
        100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct,
    ROUND(
        (100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0))
        - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp
FROM base b
CROSS JOIN platform p
GROUP BY b.business_type;

-- -----------------------------------------------------------------------------
-- 4. vw_return_reason_distribution
-- Share of each standardised return reason across mature items returned within
-- the observation window (plus all-cohort initiation count for transparency).
-- -----------------------------------------------------------------------------
CREATE VIEW vw_return_reason_distribution AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
reasons AS (
    SELECT 'Size/Fit' AS return_reason
    UNION ALL SELECT 'Product Quality'
    UNION ALL SELECT 'Image Mismatch'
    UNION ALL SELECT 'Wrong Product Delivered'
    UNION ALL SELECT 'Damaged Product'
    UNION ALL SELECT 'Other'
),
in_window AS (
    SELECT
        oi.return_reason,
        COUNT(*) AS returned_in_window,
        SUM(CASE WHEN oi.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
        SUM(CASE WHEN oi.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window
    FROM order_items oi
    CROSS JOIN cfg
    WHERE oi.is_eligible_delivered = 1
      AND oi.cohort_maturity_status = 'Mature'
      AND oi.return_initiated_date IS NOT NULL
      AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
    GROUP BY oi.return_reason
),
all_cohorts AS (
    SELECT
        return_reason,
        COUNT(*) AS returned_items_all_cohorts
    FROM order_items
    WHERE is_eligible_delivered = 1
      AND return_initiated_date IS NOT NULL
    GROUP BY return_reason
),
totals AS (
    SELECT SUM(returned_in_window) AS total_returned_in_window
    FROM in_window
)
SELECT
    r.return_reason,
    COALESCE(iw.returned_in_window, 0) AS returned_in_window,
    COALESCE(iw.completed_returns_in_window, 0) AS completed_returns_in_window,
    COALESCE(iw.open_returns_in_window, 0) AS open_returns_in_window,
    COALESCE(ac.returned_items_all_cohorts, 0) AS returned_items_all_cohorts,
    COALESCE(t.total_returned_in_window, 0) AS total_returned_in_window,
    ROUND(100.0 * COALESCE(iw.returned_in_window, 0) / NULLIF(t.total_returned_in_window, 0), 2) AS return_reason_pct,
    RANK() OVER (ORDER BY COALESCE(iw.returned_in_window, 0) DESC, r.return_reason ASC) AS reason_rank
FROM reasons r
LEFT JOIN in_window iw ON r.return_reason = iw.return_reason
LEFT JOIN all_cohorts ac ON r.return_reason = ac.return_reason
CROSS JOIN totals t;

-- -----------------------------------------------------------------------------
-- 5. vw_daily_return_activity
-- Operational daily return-initiation volume (NOT a cohort return rate).
-- -----------------------------------------------------------------------------
CREATE VIEW vw_daily_return_activity AS
SELECT
    return_initiated_date AS activity_date,
    COUNT(*) AS return_initiations_count,
    SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_count,
    SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_return_requests_count,
    COUNT(DISTINCT order_id) AS distinct_orders_affected,
    COUNT(DISTINCT brand) AS distinct_brands_affected
FROM order_items
WHERE is_eligible_delivered = 1
  AND return_initiated_date IS NOT NULL
GROUP BY return_initiated_date;

-- -----------------------------------------------------------------------------
-- 6. vw_monthly_return_performance
-- Keeps monthly delivered-cohort return rates separate from monthly
-- return-initiation activity counts. Months with zero mature deliveries
-- safely yield NULL cohort_return_rate_pct via NULLIF.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_monthly_return_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
months AS (
    SELECT strftime('%Y-%m', delivered_date) AS year_month
    FROM order_items
    WHERE is_eligible_delivered = 1 AND delivered_date IS NOT NULL
    UNION
    SELECT strftime('%Y-%m', return_initiated_date) AS year_month
    FROM order_items
    WHERE is_eligible_delivered = 1 AND return_initiated_date IS NOT NULL
),
cohort_monthly AS (
    SELECT
        strftime('%Y-%m', oi.delivered_date) AS year_month,
        COUNT(*) AS delivered_items,
        SUM(CASE WHEN oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
        SUM(CASE WHEN oi.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
        SUM(
            CASE
                WHEN oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) AS returned_in_window,
        SUM(
            CASE
                WHEN oi.cohort_maturity_status = 'Mature'
                 AND oi.return_status = 'Returned'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) AS completed_returns_in_window,
        SUM(
            CASE
                WHEN oi.cohort_maturity_status = 'Mature'
                 AND oi.return_status = 'Return Initiated'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) AS open_returns_in_window
    FROM order_items oi
    CROSS JOIN cfg
    WHERE oi.is_eligible_delivered = 1
      AND oi.delivered_date IS NOT NULL
    GROUP BY strftime('%Y-%m', oi.delivered_date)
),
activity_monthly AS (
    SELECT
        strftime('%Y-%m', return_initiated_date) AS year_month,
        COUNT(*) AS return_initiations_activity,
        SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_activity,
        SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_activity
    FROM order_items
    WHERE is_eligible_delivered = 1
      AND return_initiated_date IS NOT NULL
    GROUP BY strftime('%Y-%m', return_initiated_date)
)
SELECT
    m.year_month,
    COALESCE(cm.delivered_items, 0) AS delivered_items,
    COALESCE(cm.mature_delivered_items, 0) AS mature_delivered_items,
    COALESCE(cm.immature_delivered_items, 0) AS immature_delivered_items,
    COALESCE(cm.returned_in_window, 0) AS returned_in_window,
    COALESCE(cm.completed_returns_in_window, 0) AS completed_returns_in_window,
    COALESCE(cm.open_returns_in_window, 0) AS open_returns_in_window,
    ROUND(
        100.0 * COALESCE(cm.returned_in_window, 0) / NULLIF(COALESCE(cm.mature_delivered_items, 0), 0),
        2
    ) AS cohort_return_rate_pct,
    COALESCE(am.return_initiations_activity, 0) AS return_initiations_activity,
    COALESCE(am.completed_returns_activity, 0) AS completed_returns_activity,
    COALESCE(am.open_returns_activity, 0) AS open_returns_activity
FROM months m
LEFT JOIN cohort_monthly cm ON m.year_month = cm.year_month
LEFT JOIN activity_monthly am ON m.year_month = am.year_month;

-- -----------------------------------------------------------------------------
-- 7. vw_category_performance
-- Category-level delivered volume, mature volume, and cohort return rate.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_category_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
)
SELECT
    category,
    COUNT(DISTINCT brand) AS brand_count,
    COUNT(DISTINCT sku) AS sku_count,
    SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM base
GROUP BY category;

-- -----------------------------------------------------------------------------
-- 8. vw_sku_performance
-- SKU-level sample sizes, return counts, cohort return rate, and diff vs platform.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_sku_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
)
SELECT
    b.brand,
    b.business_type,
    b.category,
    b.subcategory,
    b.style_id,
    b.sku,
    SUM(CASE WHEN b.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(b.is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct,
    ROUND(
        (100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0))
        - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp
FROM base b
CROSS JOIN platform p
GROUP BY b.brand, b.business_type, b.category, b.subcategory, b.style_id, b.sku;

-- -----------------------------------------------------------------------------
-- 9. vw_geographic_performance
-- City-level geographic volume and mature cohort return rate.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_geographic_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
)
SELECT
    b.city,
    COUNT(DISTINCT b.pincode) AS pincode_count,
    SUM(CASE WHEN b.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(b.is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct,
    ROUND(
        (100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0))
        - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp
FROM base b
CROSS JOIN platform p
GROUP BY b.city;

-- -----------------------------------------------------------------------------
-- 10. vw_customer_performance
-- Objective comparison of customer_cohort (New/Repeat) and customer_return_band
-- (Low/Medium/High) without fraud labeling.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_customer_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
)
SELECT
    'customer_cohort' AS segment_dimension,
    customer_cohort AS segment_value,
    COUNT(DISTINCT customer_id) AS distinct_customers,
    SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM base
GROUP BY customer_cohort

UNION ALL

SELECT
    'customer_return_band' AS segment_dimension,
    customer_return_band AS segment_value,
    COUNT(DISTINCT customer_id) AS distinct_customers,
    SUM(CASE WHEN is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN is_mature_return_in_window = 1 AND return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM base
GROUP BY customer_return_band;

-- -----------------------------------------------------------------------------
-- 11. vw_payment_mode_performance
-- Comparison of COD vs Prepaid including Cancelled/RTO counts and cohort rates.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_payment_mode_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
)
SELECT
    b.payment_mode,
    COUNT(DISTINCT b.order_id) AS total_orders,
    COUNT(*) AS total_order_items,
    SUM(CASE WHEN b.delivery_status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_items,
    SUM(CASE WHEN b.delivery_status = 'RTO' THEN 1 ELSE 0 END) AS rto_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(b.is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    ROUND(
        100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct,
    ROUND(
        (100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0))
        - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp
FROM base b
CROSS JOIN platform p
GROUP BY b.payment_mode;

-- -----------------------------------------------------------------------------
-- 12. vw_warehouse_performance
-- Fulfillment warehouse volumes, separate completed/open returns, cohort rates.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_warehouse_performance AS
WITH cfg AS (
    SELECT observation_window_days
    FROM dataset_metadata
    WHERE dataset_name = 'orders_cleaned'
),
base AS (
    SELECT
        oi.*,
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END AS is_mature_return_in_window
    FROM order_items oi
    CROSS JOIN cfg
),
platform AS (
    SELECT
        100.0 * SUM(is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN is_eligible_delivered = 1 AND cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0) AS platform_rate_raw
    FROM base
)
SELECT
    b.warehouse_id,
    SUM(CASE WHEN b.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Immature' THEN 1 ELSE 0 END) AS immature_delivered_items,
    SUM(b.is_mature_return_in_window) AS returned_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_in_window,
    SUM(CASE WHEN b.is_mature_return_in_window = 1 AND b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_in_window,
    SUM(CASE WHEN b.return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_all,
    SUM(CASE WHEN b.return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_returns_all,
    ROUND(
        100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct,
    ROUND(
        (100.0 * SUM(b.is_mature_return_in_window)
        / NULLIF(SUM(CASE WHEN b.is_eligible_delivered = 1 AND b.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0))
        - p.platform_rate_raw,
        2
    ) AS return_rate_diff_pp
FROM base b
CROSS JOIN platform p
GROUP BY b.warehouse_id;
