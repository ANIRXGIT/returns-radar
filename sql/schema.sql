-- Returns Radar — Analytical SQLite Schema (Phase 04)
-- Schema version: 1.0.0
-- Source grain: one row per order_item_id (synthetic, anonymised e-commerce data)

PRAGMA foreign_keys = ON;

-- =============================================================================
-- TABLE 1: order_items
-- Main transactional table preserving all 31 columns from cleaned_orders.csv.
-- =============================================================================
CREATE TABLE IF NOT EXISTS order_items (
    order_id                TEXT    NOT NULL,
    order_item_id           TEXT    PRIMARY KEY,
    order_date              TEXT    NOT NULL
                                    CHECK (order_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    shipped_date            TEXT
                                    CHECK (shipped_date IS NULL OR shipped_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    delivered_date          TEXT
                                    CHECK (delivered_date IS NULL OR delivered_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    return_initiated_date   TEXT
                                    CHECK (return_initiated_date IS NULL OR return_initiated_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    return_completed_date   TEXT
                                    CHECK (return_completed_date IS NULL OR return_completed_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    brand                   TEXT    NOT NULL,
    business_type           TEXT    NOT NULL
                                    CHECK (business_type IN (
                                        'Private Label',
                                        'Marketplace',
                                        'Licensed Brand',
                                        'Wholesale / Retail'
                                    )),
    category                TEXT    NOT NULL,
    subcategory             TEXT    NOT NULL,
    style_id                TEXT    NOT NULL,
    sku                     TEXT    NOT NULL,
    size                    TEXT    NOT NULL,
    customer_id             TEXT    NOT NULL
                                    CHECK (customer_id GLOB 'CUST-[0-9][0-9][0-9][0-9][0-9]'),
    customer_cohort         TEXT    NOT NULL
                                    CHECK (customer_cohort IN ('New', 'Repeat')),
    customer_return_band    TEXT    NOT NULL
                                    CHECK (customer_return_band IN ('Low', 'Medium', 'High')),
    city                    TEXT    NOT NULL,
    pincode                 TEXT    NOT NULL
                                    CHECK (length(pincode) = 6 AND pincode GLOB '[0-9][0-9][0-9][0-9][0-9][0-9]'),
    payment_mode            TEXT    NOT NULL
                                    CHECK (payment_mode IN ('Prepaid', 'COD')),
    warehouse_id            TEXT    NOT NULL,
    item_value              REAL    NOT NULL
                                    CHECK (item_value > 0),
    discount                REAL    NOT NULL
                                    CHECK (discount >= 0),
    delivery_status         TEXT    NOT NULL
                                    CHECK (delivery_status IN ('Delivered', 'Cancelled', 'RTO')),
    return_status           TEXT    NOT NULL
                                    CHECK (return_status IN (
                                        'Returned',
                                        'Return Initiated',
                                        'Not Returned',
                                        'Not Applicable'
                                    )),
    return_reason           TEXT
                                    CHECK (return_reason IS NULL OR return_reason IN (
                                        'Size/Fit',
                                        'Product Quality',
                                        'Image Mismatch',
                                        'Wrong Product Delivered',
                                        'Damaged Product',
                                        'Other'
                                    )),
    return_reason_original  TEXT,
    return_subreason        TEXT,
    quantity                INTEGER NOT NULL
                                    CHECK (quantity = 1),
    is_eligible_delivered   INTEGER NOT NULL
                                    CHECK (is_eligible_delivered IN (0, 1)),
    cohort_maturity_status  TEXT    NOT NULL
                                    CHECK (cohort_maturity_status IN ('Mature', 'Immature', 'Not Applicable')),

    -- Cross-column financial integrity
    CHECK (discount < item_value),

    -- Cross-column chronological integrity (NULLs preserved legitimately)
    CHECK (shipped_date IS NULL OR shipped_date >= order_date),
    CHECK (delivered_date IS NULL OR (shipped_date IS NOT NULL AND delivered_date >= shipped_date)),
    CHECK (return_initiated_date IS NULL OR (delivered_date IS NOT NULL AND return_initiated_date >= delivered_date)),
    CHECK (return_completed_date IS NULL OR (return_initiated_date IS NOT NULL AND return_completed_date >= return_initiated_date)),

    -- Eligibility must match delivery_status (excludes Cancelled and RTO)
    CHECK (
        (delivery_status = 'Delivered' AND is_eligible_delivered = 1)
        OR (delivery_status IN ('Cancelled', 'RTO') AND is_eligible_delivered = 0)
    ),

    -- Delivery-status to date and return-status rules
    CHECK (
        (delivery_status = 'Cancelled'
            AND shipped_date IS NULL
            AND delivered_date IS NULL
            AND return_status = 'Not Applicable')
        OR (delivery_status = 'RTO'
            AND shipped_date IS NOT NULL
            AND delivered_date IS NULL
            AND return_status = 'Not Applicable')
        OR (delivery_status = 'Delivered'
            AND shipped_date IS NOT NULL
            AND delivered_date IS NOT NULL
            AND return_status IN ('Returned', 'Return Initiated', 'Not Returned'))
    ),

    -- Return-status lifecycle and reason pairing rules
    CHECK (
        (return_status = 'Returned'
            AND return_initiated_date IS NOT NULL
            AND return_completed_date IS NOT NULL
            AND return_reason IS NOT NULL
            AND return_reason_original IS NOT NULL
            AND return_subreason IS NOT NULL)
        OR (return_status = 'Return Initiated'
            AND return_initiated_date IS NOT NULL
            AND return_completed_date IS NULL
            AND return_reason IS NOT NULL
            AND return_reason_original IS NOT NULL
            AND return_subreason IS NOT NULL)
        OR (return_status IN ('Not Returned', 'Not Applicable')
            AND return_initiated_date IS NULL
            AND return_completed_date IS NULL
            AND return_reason IS NULL
            AND return_reason_original IS NULL
            AND return_subreason IS NULL)
    ),

    -- Cohort maturity applies strictly to eligible delivered items
    CHECK (
        (is_eligible_delivered = 1 AND cohort_maturity_status IN ('Mature', 'Immature'))
        OR (is_eligible_delivered = 0 AND cohort_maturity_status = 'Not Applicable')
    )
);

-- =============================================================================
-- TABLE 2: dataset_metadata
-- Stores provenance, checksum, snapshot window, and schema version metadata.
-- =============================================================================
CREATE TABLE IF NOT EXISTS dataset_metadata (
    dataset_name            TEXT    PRIMARY KEY,
    source_file             TEXT    NOT NULL,
    source_sha256           TEXT    NOT NULL CHECK (length(source_sha256) = 64),
    total_records           INTEGER NOT NULL CHECK (total_records >= 0),
    total_columns           INTEGER NOT NULL CHECK (total_columns > 0),
    data_as_of_date         TEXT    NOT NULL
                                    CHECK (data_as_of_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    observation_window_days INTEGER NOT NULL CHECK (observation_window_days > 0),
    database_schema_version TEXT    NOT NULL,
    loaded_at_utc           TEXT    NOT NULL
);

-- =============================================================================
-- ANALYTICAL INDEXES ON order_items
-- Each index supports targeted slicing, filtering, or time-window queries.
-- =============================================================================

-- Brand-level performance slicing and comparison
CREATE INDEX IF NOT EXISTS idx_order_items_brand
    ON order_items (brand);

-- Sourcing-model grouping (Private Label, Marketplace, Licensed, Wholesale)
CREATE INDEX IF NOT EXISTS idx_order_items_business_type
    ON order_items (business_type);

-- Order-date trend filtering and 90-day time-window scans
CREATE INDEX IF NOT EXISTS idx_order_items_order_date
    ON order_items (order_date);

-- Delivered-date cohort filtering and 30-day maturity cutoffs
CREATE INDEX IF NOT EXISTS idx_order_items_delivered_date
    ON order_items (delivered_date);

-- Daily return-initiation activity scans (kept separate from cohort maturity)
CREATE INDEX IF NOT EXISTS idx_order_items_return_initiated_date
    ON order_items (return_initiated_date);

-- SKU-level diagnostics (e.g., sizing or catalog mismatch concentration)
CREATE INDEX IF NOT EXISTS idx_order_items_sku
    ON order_items (sku);

-- Style-level rollups across SKU color/variant codes
CREATE INDEX IF NOT EXISTS idx_order_items_style_id
    ON order_items (style_id);

-- Customer-level history and cohort/repeat-order lookups
CREATE INDEX IF NOT EXISTS idx_order_items_customer_id
    ON order_items (customer_id);

-- City-level geographic filtering and regional comparisons
CREATE INDEX IF NOT EXISTS idx_order_items_city
    ON order_items (city);

-- Pincode-level last-mile and locality drill-downs
CREATE INDEX IF NOT EXISTS idx_order_items_pincode
    ON order_items (pincode);

-- Payment-mode segmentation (Prepaid vs COD fulfillment/return behavior)
CREATE INDEX IF NOT EXISTS idx_order_items_payment_mode
    ON order_items (payment_mode);

-- Warehouse-level operational and supplier-batch concentration analysis
CREATE INDEX IF NOT EXISTS idx_order_items_warehouse_id
    ON order_items (warehouse_id);

-- Fast filtering of Delivered vs Cancelled vs RTO eligibility
CREATE INDEX IF NOT EXISTS idx_order_items_delivery_status
    ON order_items (delivery_status);

-- Separate filtering of Returned, Return Initiated, Not Returned, Not Applicable
CREATE INDEX IF NOT EXISTS idx_order_items_return_status
    ON order_items (return_status);

-- Instant restriction to Mature vs Immature 30-day observation cohorts
CREATE INDEX IF NOT EXISTS idx_order_items_cohort_maturity_status
    ON order_items (cohort_maturity_status);
