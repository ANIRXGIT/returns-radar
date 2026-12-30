-- Returns Radar — SQL Data Integrity Validation Suite (Phase 04)
-- Verifies database contents strictly (no business KPIs or anomaly detection).
-- Each row reports: check_id, check_name, actual_value, expected_value, status.

SELECT
    1 AS check_id,
    'Total record count' AS check_name,
    COUNT(*) AS actual_value,
    10000 AS expected_value,
    CASE WHEN COUNT(*) = 10000 THEN 'PASS' ELSE 'FAIL' END AS status
FROM order_items

UNION ALL

SELECT
    2,
    'Unique order_item_id count',
    COUNT(DISTINCT order_item_id),
    10000,
    CASE WHEN COUNT(DISTINCT order_item_id) = 10000 THEN 'PASS' ELSE 'FAIL' END
FROM order_items

UNION ALL

SELECT
    3,
    'Duplicate order_item_id identifiers',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM (
    SELECT order_item_id
    FROM order_items
    GROUP BY order_item_id
    HAVING COUNT(*) > 1
)

UNION ALL

SELECT
    4,
    'Missing mandatory identifiers',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE order_id IS NULL OR TRIM(order_id) = ''
   OR order_item_id IS NULL OR TRIM(order_item_id) = ''
   OR order_date IS NULL OR TRIM(order_date) = ''
   OR brand IS NULL OR TRIM(brand) = ''
   OR sku IS NULL OR TRIM(sku) = ''
   OR style_id IS NULL OR TRIM(style_id) = ''
   OR customer_id IS NULL OR TRIM(customer_id) = ''
   OR city IS NULL OR TRIM(city) = ''
   OR pincode IS NULL OR TRIM(pincode) = ''
   OR warehouse_id IS NULL OR TRIM(warehouse_id) = ''

UNION ALL

SELECT
    5,
    'Invalid financial values (item_value / discount)',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE item_value IS NULL
   OR item_value <= 0
   OR discount IS NULL
   OR discount < 0
   OR discount >= item_value

UNION ALL

SELECT
    6,
    'Incorrect quantity values (MVP quantity != 1)',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE quantity IS NULL OR quantity != 1

UNION ALL

SELECT
    7,
    'Invalid delivery statuses',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE delivery_status IS NULL
   OR delivery_status NOT IN ('Delivered', 'Cancelled', 'RTO')

UNION ALL

SELECT
    8,
    'Invalid return statuses',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE return_status IS NULL
   OR return_status NOT IN ('Returned', 'Return Initiated', 'Not Returned', 'Not Applicable')

UNION ALL

SELECT
    9,
    'Returned / Return Initiated items missing valid return info',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE (
        return_status = 'Returned'
        AND (
            return_initiated_date IS NULL
            OR return_completed_date IS NULL
            OR return_reason IS NULL
            OR return_reason_original IS NULL
            OR return_subreason IS NULL
        )
    )
   OR (
        return_status = 'Return Initiated'
        AND (
            return_initiated_date IS NULL
            OR return_completed_date IS NOT NULL
            OR return_reason IS NULL
            OR return_reason_original IS NULL
            OR return_subreason IS NULL
        )
    )

UNION ALL

SELECT
    10,
    'Non-returned items with populated return fields',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE return_status IN ('Not Returned', 'Not Applicable')
  AND (
      return_initiated_date IS NOT NULL
      OR return_completed_date IS NOT NULL
      OR return_reason IS NOT NULL
      OR return_reason_original IS NOT NULL
      OR return_subreason IS NOT NULL
  )

UNION ALL

SELECT
    11,
    'Invalid standardised return-reason categories',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE return_reason IS NOT NULL
  AND return_reason NOT IN (
      'Size/Fit',
      'Product Quality',
      'Image Mismatch',
      'Wrong Product Delivered',
      'Damaged Product',
      'Other'
  )

UNION ALL

SELECT
    12,
    'Incorrect cohort maturity classifications (vs metadata window)',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items oi
CROSS JOIN dataset_metadata dm
WHERE dm.dataset_name = 'orders_cleaned'
  AND (
      (oi.is_eligible_delivered = 0 AND oi.cohort_maturity_status != 'Not Applicable')
      OR (
          oi.is_eligible_delivered = 1
          AND date(oi.delivered_date, '+' || dm.observation_window_days || ' days') <= date(dm.data_as_of_date)
          AND oi.cohort_maturity_status != 'Mature'
      )
      OR (
          oi.is_eligible_delivered = 1
          AND date(oi.delivered_date, '+' || dm.observation_window_days || ' days') > date(dm.data_as_of_date)
          AND oi.cohort_maturity_status != 'Immature'
      )
  )

UNION ALL

SELECT
    13,
    'Cancelled or RTO records incorrectly marked eligible delivered',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE (delivery_status IN ('Cancelled', 'RTO') AND is_eligible_delivered != 0)
   OR (delivery_status = 'Delivered' AND is_eligible_delivered != 1)

UNION ALL

SELECT
    14,
    'Invalid chronological date sequences',
    COUNT(*),
    0,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM order_items
WHERE (shipped_date IS NOT NULL AND shipped_date < order_date)
   OR (delivered_date IS NOT NULL AND (shipped_date IS NULL OR delivered_date < shipped_date))
   OR (return_initiated_date IS NOT NULL AND (delivered_date IS NULL OR return_initiated_date < delivered_date))
   OR (return_completed_date IS NOT NULL AND (return_initiated_date IS NULL OR return_completed_date < return_initiated_date))
   OR (delivery_status = 'Cancelled' AND (shipped_date IS NOT NULL OR delivered_date IS NOT NULL))
   OR (delivery_status = 'RTO' AND (shipped_date IS NULL OR delivered_date IS NOT NULL))
ORDER BY check_id;
