-- Returns Radar — SQL Business Analytics Query Library (Phase 05)
-- Dialect: SQLite SQL
-- Note: All data in database/returns_radar.db is synthetic and anonymised.
-- Cohort return rates use ONLY Mature eligible delivered items and pull
-- observation_window_days dynamically from dataset_metadata ('orders_cleaned').
-- Exploratory queries do NOT classify anomalies or confirm root causes.

-- =============================================================================
-- SECTION 1: EXECUTIVE BUSINESS METRICS
-- =============================================================================
SELECT
    total_orders,
    total_order_items,
    eligible_delivered_items,
    mature_delivered_items,
    immature_delivered_items,
    completed_returns_all,
    open_return_requests_all,
    returned_in_window AS return_initiations_within_30_days,
    overall_cohort_return_rate_pct,
    cancelled_items,
    rto_items,
    data_as_of_date,
    observation_window_days
FROM vw_overall_metrics;

-- =============================================================================
-- SECTION 2: BRAND PERFORMANCE
-- =============================================================================
-- 2A. Ranked by cohort return rate (descending)
SELECT
    brand,
    business_type,
    mature_delivered_items,
    returned_in_window,
    completed_returns_in_window,
    open_returns_in_window,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_brand_performance
ORDER BY cohort_return_rate_pct DESC, brand ASC;

-- 2B. Separate ranking by returned-item volume (descending)
SELECT
    volume_rank,
    brand,
    business_type,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct
FROM vw_brand_performance
ORDER BY volume_rank ASC;

-- =============================================================================
-- SECTION 3: BUSINESS TYPE PERFORMANCE
-- =============================================================================
SELECT
    business_type,
    brand_count,
    eligible_delivered_items,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct,
    completed_returns_in_window,
    open_returns_in_window,
    completed_returns_all,
    open_returns_all,
    return_rate_diff_pp
FROM vw_business_type_performance
ORDER BY cohort_return_rate_pct DESC, business_type ASC;

-- =============================================================================
-- SECTION 4: RETURN REASON ANALYSIS
-- =============================================================================
-- 4A. Distribution across the six standardised categories
SELECT
    return_reason,
    returned_in_window,
    completed_returns_in_window,
    open_returns_in_window,
    return_reason_pct,
    returned_items_all_cohorts
FROM vw_return_reason_distribution
ORDER BY returned_in_window DESC, return_reason ASC;

-- 4B. Most common return reason
SELECT
    return_reason,
    returned_in_window,
    return_reason_pct
FROM vw_return_reason_distribution
WHERE reason_rank = 1;

-- =============================================================================
-- SECTION 5: TIME-SERIES ANALYSIS
-- =============================================================================
-- 5A. Daily return initiation activity (operational count — NOT a cohort rate)
SELECT
    activity_date,
    return_initiations_count,
    completed_returns_count,
    open_return_requests_count,
    distinct_orders_affected,
    distinct_brands_affected
FROM vw_daily_return_activity
ORDER BY activity_date ASC;

-- 5B. Weekly return initiation activity (ISO year-week, operational count)
SELECT
    strftime('%Y-W%W', return_initiated_date) AS year_week,
    COUNT(*) AS return_initiations_count,
    SUM(CASE WHEN return_status = 'Returned' THEN 1 ELSE 0 END) AS completed_returns_count,
    SUM(CASE WHEN return_status = 'Return Initiated' THEN 1 ELSE 0 END) AS open_return_requests_count
FROM order_items
WHERE is_eligible_delivered = 1
  AND return_initiated_date IS NOT NULL
GROUP BY strftime('%Y-W%W', return_initiated_date)
ORDER BY year_week ASC;

-- 5C. Monthly return initiation activity vs delivered volume & mature cohort rate
SELECT
    year_month,
    return_initiations_activity,
    completed_returns_activity,
    open_returns_activity,
    delivered_items,
    mature_delivered_items,
    immature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct
FROM vw_monthly_return_performance
ORDER BY year_month ASC;

-- =============================================================================
-- SECTION 6: PRODUCT ANALYTICS
-- =============================================================================
-- 6A. Category
SELECT
    category,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct
FROM vw_category_performance
ORDER BY cohort_return_rate_pct DESC, category ASC;

-- 6B. Subcategory
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.category,
    oi.subcategory,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.category, oi.subcategory
ORDER BY cohort_return_rate_pct DESC, oi.subcategory ASC;

-- 6C. Style
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.brand,
    oi.style_id,
    oi.subcategory,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.brand, oi.style_id, oi.subcategory
ORDER BY cohort_return_rate_pct DESC, oi.style_id ASC;

-- 6D. SKU (top 20 by return rate; includes sample sizes)
SELECT
    brand,
    style_id,
    sku,
    subcategory,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_sku_performance
ORDER BY cohort_return_rate_pct DESC, sku ASC
LIMIT 20;

-- 6E. Size
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.size,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.size
ORDER BY cohort_return_rate_pct DESC, oi.size ASC;

-- =============================================================================
-- SECTION 7: GEOGRAPHIC ANALYSIS
-- =============================================================================
-- 7A. City level
SELECT
    city,
    pincode_count,
    eligible_delivered_items,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_geographic_performance
ORDER BY cohort_return_rate_pct DESC, city ASC;

-- 7B. Pincode level
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.city,
    oi.pincode,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 THEN 1 ELSE 0 END) AS eligible_delivered_items,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.city, oi.pincode
ORDER BY cohort_return_rate_pct DESC, oi.pincode ASC;

-- =============================================================================
-- SECTION 8: CUSTOMER ANALYSIS (NO FRAUD LABELS)
-- =============================================================================
SELECT
    segment_dimension,
    segment_value,
    distinct_customers,
    eligible_delivered_items,
    mature_delivered_items,
    returned_in_window,
    completed_returns_in_window,
    open_returns_in_window,
    cohort_return_rate_pct
FROM vw_customer_performance
ORDER BY segment_dimension ASC, cohort_return_rate_pct DESC;

-- =============================================================================
-- SECTION 9: PAYMENT MODE ANALYSIS
-- =============================================================================
SELECT
    payment_mode,
    total_orders,
    cancelled_items,
    rto_items,
    eligible_delivered_items,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_payment_mode_performance
ORDER BY cohort_return_rate_pct DESC;

-- =============================================================================
-- SECTION 10: WAREHOUSE ANALYSIS
-- =============================================================================
SELECT
    warehouse_id,
    eligible_delivered_items,
    mature_delivered_items,
    returned_in_window,
    completed_returns_in_window,
    open_returns_in_window,
    completed_returns_all,
    open_returns_all,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_warehouse_performance
ORDER BY cohort_return_rate_pct DESC, warehouse_id ASC;

-- =============================================================================
-- SECTION 11: DATA DISTRIBUTION
-- =============================================================================
-- 11A. Brand distribution
SELECT brand, COUNT(*) AS order_items, ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM order_items), 2) AS share_pct
FROM order_items GROUP BY brand ORDER BY order_items DESC;

-- 11B. Category distribution
SELECT category, COUNT(*) AS order_items, ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM order_items), 2) AS share_pct
FROM order_items GROUP BY category ORDER BY order_items DESC;

-- 11C. Customer cohort distribution
SELECT customer_cohort, COUNT(*) AS order_items, ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM order_items), 2) AS share_pct
FROM order_items GROUP BY customer_cohort ORDER BY order_items DESC;

-- 11D. Delivery-status distribution
SELECT delivery_status, COUNT(*) AS order_items, ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM order_items), 2) AS share_pct
FROM order_items GROUP BY delivery_status ORDER BY order_items DESC;

-- 11E. Return-status distribution
SELECT return_status, COUNT(*) AS order_items, ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM order_items), 2) AS share_pct
FROM order_items GROUP BY return_status ORDER BY order_items DESC;

-- =============================================================================
-- SECTION 12: BUSINESS EXPLORATION (DESCRIPTIVE ONLY — NOT ANOMALY VERDICTS)
-- =============================================================================
-- 12.1 Brands with highest return rates
SELECT brand, mature_delivered_items, returned_in_window, cohort_return_rate_pct, return_rate_diff_pp
FROM vw_brand_performance
ORDER BY cohort_return_rate_pct DESC, brand ASC
LIMIT 5;

-- 12.2 Brands contributing highest return volumes
SELECT brand, mature_delivered_items, returned_in_window, cohort_return_rate_pct
FROM vw_brand_performance
ORDER BY returned_in_window DESC, brand ASC
LIMIT 5;

-- 12.3 SKUs with highest return percentages (min 50 mature delivered for stability)
SELECT brand, sku, subcategory, mature_delivered_items, returned_in_window, cohort_return_rate_pct, return_rate_diff_pp
FROM vw_sku_performance
WHERE mature_delivered_items >= 50
ORDER BY cohort_return_rate_pct DESC, sku ASC
LIMIT 15;

-- 12.4 Return reasons concentrated in particular brands (mature, in-window returns)
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
),
brand_reason AS (
    SELECT
        oi.brand,
        oi.return_reason,
        COUNT(*) AS reason_count
    FROM order_items oi
    CROSS JOIN cfg
    WHERE oi.is_eligible_delivered = 1
      AND oi.cohort_maturity_status = 'Mature'
      AND oi.return_initiated_date IS NOT NULL
      AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
    GROUP BY oi.brand, oi.return_reason
)
SELECT
    br.brand,
    br.return_reason,
    br.reason_count,
    ROUND(100.0 * br.reason_count / NULLIF(SUM(br.reason_count) OVER (PARTITION BY br.brand), 0), 2) AS share_within_brand_pct
FROM brand_reason br
ORDER BY br.brand ASC, br.reason_count DESC;

-- 12.5 Geographic concentrations by brand and city (min 30 mature delivered)
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.brand,
    oi.city,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.brand, oi.city
HAVING mature_delivered_items >= 30
ORDER BY cohort_return_rate_pct DESC, oi.brand ASC
LIMIT 15;

-- 12.6 Warehouse x brand return-reason patterns (Product Quality exploration)
WITH cfg AS (
    SELECT observation_window_days FROM dataset_metadata WHERE dataset_name = 'orders_cleaned'
)
SELECT
    oi.warehouse_id,
    oi.brand,
    SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END) AS mature_delivered_items,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS returned_in_window,
    SUM(
        CASE
            WHEN oi.is_eligible_delivered = 1
             AND oi.cohort_maturity_status = 'Mature'
             AND oi.return_reason = 'Product Quality'
             AND oi.return_initiated_date IS NOT NULL
             AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
            THEN 1 ELSE 0
        END
    ) AS quality_returns_in_window,
    ROUND(
        100.0 * SUM(
            CASE
                WHEN oi.is_eligible_delivered = 1
                 AND oi.cohort_maturity_status = 'Mature'
                 AND oi.return_initiated_date IS NOT NULL
                 AND date(oi.return_initiated_date) <= date(oi.delivered_date, '+' || cfg.observation_window_days || ' days')
                THEN 1 ELSE 0
            END
        ) / NULLIF(SUM(CASE WHEN oi.is_eligible_delivered = 1 AND oi.cohort_maturity_status = 'Mature' THEN 1 ELSE 0 END), 0),
        2
    ) AS cohort_return_rate_pct
FROM order_items oi
CROSS JOIN cfg
GROUP BY oi.warehouse_id, oi.brand
HAVING mature_delivered_items >= 30
ORDER BY quality_returns_in_window DESC, cohort_return_rate_pct DESC
LIMIT 15;

-- 12.7 Payment mode comparison (COD vs Prepaid) including RTO share
SELECT
    payment_mode,
    total_order_items,
    cancelled_items,
    rto_items,
    ROUND(100.0 * rto_items / NULLIF(total_order_items, 0), 2) AS rto_share_of_items_pct,
    mature_delivered_items,
    returned_in_window,
    cohort_return_rate_pct,
    return_rate_diff_pp
FROM vw_payment_mode_performance
ORDER BY payment_mode ASC;
