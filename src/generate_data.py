"""Synthetic e-commerce order-item dataset generator for Returns Radar.

Phase 02 scope only:
- Reproducibly generates 10,000 synthetic order-item records (seed=42).
- Injects four documented, controlled anomaly scenarios using fictional brands
  (synthetic data only; does NOT represent actual Myntra data).
- Validates structural, chronological, financial, status, and PII constraints.
- Writes:
    * data/raw/orders.csv
    * data/reference/data_dictionary.csv
    * reports/data_generation_report.md
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Reproducibility & Output Configuration
# ---------------------------------------------------------------------------
SEED = 42
N_RECORDS = 10_000
START_DATE = pd.Timestamp("2026-09-01")
N_DAYS = 90  # Inclusive: 2026-09-01 through 2026-11-29
END_DATE = START_DATE + pd.Timedelta(days=N_DAYS - 1)
N_CUSTOMERS = 4_200

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ORDERS_OUTPUT = PROJECT_ROOT / "data" / "raw" / "orders.csv"
DICTIONARY_OUTPUT = PROJECT_ROOT / "data" / "reference" / "data_dictionary.csv"
REPORT_OUTPUT = PROJECT_ROOT / "reports" / "data_generation_report.md"

REQUIRED_COLUMNS = [
    "order_id",
    "order_item_id",
    "order_date",
    "shipped_date",
    "delivered_date",
    "return_initiated_date",
    "return_completed_date",
    "brand",
    "business_type",
    "category",
    "subcategory",
    "style_id",
    "sku",
    "size",
    "customer_id",
    "customer_cohort",
    "customer_return_band",
    "city",
    "pincode",
    "payment_mode",
    "warehouse_id",
    "item_value",
    "discount",
    "delivery_status",
    "return_status",
    "return_reason",
    "return_subreason",
    "quantity",
]

# ---------------------------------------------------------------------------
# Synthetic Reference Catalog (fictional brands — no real company data)
# ---------------------------------------------------------------------------
BRAND_SPECS = [
    {
        "brand": "Aarambh Apparel",
        "code": "AAR",
        "business_type": "Private Label",
        "category": "Apparel",
        "subcategories": ["Slim Fit Shirts", "Chino Trousers"],
        "price_range": (999, 2299),
        "sizes": ["S", "M", "L", "XL", "XXL"],
        "base_return_prob": 0.145,
        "weight": 0.115,
    },
    {
        "brand": "VerveThread",
        "code": "VRT",
        "business_type": "Marketplace",
        "category": "Activewear",
        "subcategories": ["Performance Tees", "Training Shorts"],
        "price_range": (599, 1499),
        "sizes": ["XS", "S", "M", "L", "XL"],
        "base_return_prob": 0.135,
        "weight": 0.115,
    },
    {
        "brand": "KalaWeave",
        "code": "KLW",
        "business_type": "Licensed Brand",
        "category": "Ethnic Wear",
        "subcategories": ["Embroidered Kurtas", "Festive Sets"],
        "price_range": (1399, 3699),
        "sizes": ["XS", "S", "M", "L", "XL", "XXL"],
        "base_return_prob": 0.155,
        "weight": 0.115,
    },
    {
        "brand": "SolStride",
        "code": "SLS",
        "business_type": "Wholesale / Retail",
        "category": "Footwear",
        "subcategories": ["Casual Sneakers", "Comfort Sandals"],
        "price_range": (1299, 3299),
        "sizes": ["UK6", "UK7", "UK8", "UK9", "UK10", "UK11"],
        "base_return_prob": 0.130,
        "weight": 0.115,
    },
    {
        "brand": "NorthLoom",
        "code": "NLM",
        "business_type": "Private Label",
        "category": "Apparel",
        "subcategories": ["Denim Jeans", "Casual Shirts"],
        "price_range": (1099, 2599),
        "sizes": ["S", "M", "L", "XL", "XXL"],
        "base_return_prob": 0.140,
        "weight": 0.095,
    },
    {
        "brand": "SaffronDrape",
        "code": "SFD",
        "business_type": "Licensed Brand",
        "category": "Ethnic Wear",
        "subcategories": ["Printed Sarees", "Straight Kurtis"],
        "price_range": (1199, 3499),
        "sizes": ["Free Size", "S", "M", "L", "XL"],
        "base_return_prob": 0.150,
        "weight": 0.095,
    },
    {
        "brand": "UrbanPebble",
        "code": "UPB",
        "business_type": "Marketplace",
        "category": "Kids Wear",
        "subcategories": ["Graphic Tees", "Cotton Joggers"],
        "price_range": (499, 1199),
        "sizes": ["4-5Y", "6-7Y", "8-9Y", "10-11Y"],
        "base_return_prob": 0.125,
        "weight": 0.090,
    },
    {
        "brand": "MonsoonCraft",
        "code": "MNC",
        "business_type": "Wholesale / Retail",
        "category": "Outerwear",
        "subcategories": ["Hoodies", "Light Jackets"],
        "price_range": (1699, 3899),
        "sizes": ["S", "M", "L", "XL", "XXL"],
        "base_return_prob": 0.140,
        "weight": 0.090,
    },
    {
        "brand": "TerraLuxe",
        "code": "TRL",
        "business_type": "Private Label",
        "category": "Accessories",
        "subcategories": ["Tote Bags", "Crossbody Bags"],
        "price_range": (899, 2499),
        "sizes": ["One Size"],
        "base_return_prob": 0.110,
        "weight": 0.080,
    },
    {
        "brand": "PulseFit",
        "code": "PLF",
        "business_type": "Marketplace",
        "category": "Activewear",
        "subcategories": ["Track Pants", "Gym Tanks"],
        "price_range": (799, 1999),
        "sizes": ["S", "M", "L", "XL"],
        "base_return_prob": 0.130,
        "weight": 0.090,
    },
]

# 12 Indian cities, 3 valid-format pincodes per city, primary regional warehouse(s)
CITY_SPECS = [
    {"city": "Mumbai", "pincodes": ["400001", "400050", "400076"], "primary_wh": "WH-MUM-01", "weight": 0.13},
    {"city": "Delhi", "pincodes": ["110001", "110019", "110085"], "primary_wh": "WH-DEL-01", "weight": 0.12},
    {"city": "Bengaluru", "pincodes": ["560001", "560038", "560102"], "primary_wh": "WH-BLR-01", "weight": 0.12},
    {"city": "Hyderabad", "pincodes": ["500001", "500034", "500081"], "primary_wh": "WH-BLR-01", "weight": 0.09},
    {"city": "Chennai", "pincodes": ["600001", "600028", "600097"], "primary_wh": "WH-BLR-02", "weight": 0.08},
    {"city": "Pune", "pincodes": ["411001", "411014", "411038"], "primary_wh": "WH-MUM-01", "weight": 0.08},
    {"city": "Kolkata", "pincodes": ["700001", "700019", "700091"], "primary_wh": "WH-KOL-01", "weight": 0.07},
    {"city": "Ahmedabad", "pincodes": ["380001", "380009", "380015"], "primary_wh": "WH-MUM-01", "weight": 0.06},
    {"city": "Jaipur", "pincodes": ["302001", "302015", "302021"], "primary_wh": "WH-DEL-01", "weight": 0.08},
    {"city": "Lucknow", "pincodes": ["226001", "226010", "226016"], "primary_wh": "WH-DEL-01", "weight": 0.08},
    {"city": "Kochi", "pincodes": ["682001", "682016", "682030"], "primary_wh": "WH-BLR-02", "weight": 0.05},
    {"city": "Guwahati", "pincodes": ["781001", "781005", "781014"], "primary_wh": "WH-KOL-01", "weight": 0.04},
]

WAREHOUSES = ["WH-DEL-01", "WH-MUM-01", "WH-BLR-01", "WH-BLR-02", "WH-KOL-01"]

RETURN_REASON_WEIGHTS = {
    "Size / Fit Issue": 0.30,
    "Changed Mind": 0.21,
    "Image / Description Mismatch": 0.15,
    "Product Quality Issue": 0.12,
    "Damaged Product": 0.09,
    "Late Delivery / Logistics": 0.07,
    "Wrong Product Delivered": 0.06,
}

RETURN_SUBREASONS = {
    "Size / Fit Issue": [
        ("Too Small", 0.35),
        ("Too Large", 0.28),
        ("Poor Length / Proportion", 0.22),
        ("Inconsistent Size Chart", 0.15),
    ],
    "Product Quality Issue": [
        ("Fabric / Material Defect", 0.44),
        ("Stitching / Seam Failure", 0.38),
        ("Print / Color Fading", 0.18),
    ],
    "Image / Description Mismatch": [
        ("Color Different from Photo", 0.38),
        ("Fabric Appearance Mismatch", 0.26),
        ("Style / Look Mismatch", 0.22),
        ("Missing / Different Detail", 0.14),
    ],
    "Damaged Product": [
        ("Damaged on Arrival", 0.48),
        ("Damaged Packaging", 0.34),
        ("Broken Seal / Scuffed", 0.18),
    ],
    "Wrong Product Delivered": [
        ("Wrong Size Received", 0.42),
        ("Wrong Color / Variant Received", 0.34),
        ("Completely Wrong Item", 0.24),
    ],
    "Changed Mind": [
        ("No Longer Needed", 0.45),
        ("Ordered Multiple Options", 0.35),
        ("Found Better Price", 0.20),
    ],
    "Late Delivery / Logistics": [
        ("Delayed Delivery", 0.58),
        ("Courier Handling Issue", 0.26),
        ("Delivery Attempt Issue", 0.16),
    ],
}

# Controlled synthetic anomaly configurations (documented, not real data)
ANOMALY_SCENARIOS = {
    "A": {
        "name": "Size / Fit Anomaly",
        "brand": "Aarambh Apparel",
        "skus": ["SKU-AAR-001", "SKU-AAR-002", "SKU-AAR-003"],
        "start_date": pd.Timestamp("2026-10-16"),
        "end_date": END_DATE,
        "return_prob": 0.40,
        "reason_mix": {
            "Size / Fit Issue": 0.82,
            "Changed Mind": 0.08,
            "Image / Description Mismatch": 0.04,
            "Product Quality Issue": 0.04,
            "Late Delivery / Logistics": 0.02,
        },
        "size_subreasons": [
            ("Inconsistent Size Chart", 0.55),
            ("Too Small", 0.30),
            ("Poor Length / Proportion", 0.10),
            ("Too Large", 0.05),
        ],
        "description": "Simulated incorrect size chart on 3 selected SKUs starting 2026-10-16.",
    },
    "B": {
        "name": "Product Quality Anomaly",
        "brand": "VerveThread",
        "warehouse_id": "WH-BLR-02",
        "start_date": pd.Timestamp("2026-10-20"),
        "end_date": END_DATE,
        "return_prob": 0.38,
        "reason_mix": {
            "Product Quality Issue": 0.80,
            "Size / Fit Issue": 0.08,
            "Changed Mind": 0.06,
            "Image / Description Mismatch": 0.03,
            "Late Delivery / Logistics": 0.03,
        },
        "quality_subreasons": [
            ("Stitching / Seam Failure", 0.50),
            ("Fabric / Material Defect", 0.38),
            ("Print / Color Fading", 0.12),
        ],
        "description": "Simulated defective supplier batch concentrated in warehouse WH-BLR-02 starting 2026-10-20.",
    },
    "C": {
        "name": "Image Mismatch Anomaly",
        "brand": "KalaWeave",
        "skus": ["SKU-KLW-001", "SKU-KLW-002"],
        "start_date": pd.Timestamp("2026-10-10"),
        "end_date": END_DATE,
        "return_prob": 0.39,
        "reason_mix": {
            "Image / Description Mismatch": 0.82,
            "Size / Fit Issue": 0.07,
            "Changed Mind": 0.06,
            "Product Quality Issue": 0.03,
            "Late Delivery / Logistics": 0.02,
        },
        "image_subreasons": [
            ("Color Different from Photo", 0.56),
            ("Fabric Appearance Mismatch", 0.30),
            ("Style / Look Mismatch", 0.10),
            ("Missing / Different Detail", 0.04),
        ],
        "description": "Simulated misleading catalog imagery on 2 festive kurta SKUs starting 2026-10-10.",
    },
    "D": {
        "name": "Geographic Anomaly",
        "brand": "SolStride",
        "cities": ["Jaipur", "Lucknow"],
        "start_date": pd.Timestamp("2026-10-25"),
        "end_date": END_DATE,
        "return_prob": 0.40,
        "reason_mix": {
            "Damaged Product": 0.42,
            "Late Delivery / Logistics": 0.36,
            "Product Quality Issue": 0.08,
            "Size / Fit Issue": 0.08,
            "Changed Mind": 0.04,
            "Wrong Product Delivered": 0.02,
        },
        "geo_damaged_subreasons": [
            ("Damaged on Arrival", 0.52),
            ("Damaged Packaging", 0.36),
            ("Broken Seal / Scuffed", 0.12),
        ],
        "geo_logistics_subreasons": [
            ("Delayed Delivery", 0.55),
            ("Courier Handling Issue", 0.30),
            ("Delivery Attempt Issue", 0.15),
        ],
        "description": "Simulated regional transit/handling damage impacting Jaipur and Lucknow orders starting 2026-10-25.",
    },
}


@dataclass(frozen=True)
class SkuRecord:
    brand: str
    business_type: str
    category: str
    subcategory: str
    style_id: str
    sku: str
    base_price: float
    sizes: tuple[str, ...]
    base_return_prob: float


def build_catalog(rng: np.random.Generator) -> list[SkuRecord]:
    """Build 80 distinct SKUs (10 brands x 4 styles x 2 color/SKU variants)."""
    catalog: list[SkuRecord] = []
    style_counter = 1
    for spec in BRAND_SPECS:
        sku_idx = 1
        low, high = spec["price_range"]
        for s_num in range(4):
            subcategory = spec["subcategories"][s_num % len(spec["subcategories"])]
            style_id = f"STY-{style_counter:03d}"
            # Round synthetic MRP to a realistic .00 price ending in 99
            raw_price = int(rng.integers(low, high + 1))
            base_price = float(max(low, (raw_price // 100) * 100 + 99))
            for _ in range(2):
                sku = f"SKU-{spec['code']}-{sku_idx:03d}"
                variant_price = float(max(399, base_price + int(rng.choice([-100, 0, 0, 100]))))
                catalog.append(
                    SkuRecord(
                        brand=spec["brand"],
                        business_type=spec["business_type"],
                        category=spec["category"],
                        subcategory=subcategory,
                        style_id=style_id,
                        sku=sku,
                        base_price=variant_price,
                        sizes=tuple(spec["sizes"]),
                        base_return_prob=spec["base_return_prob"],
                    )
                )
                sku_idx += 1
            style_counter += 1
    return catalog


def weighted_choice(rng: np.random.Generator, options_and_weights: list[tuple[str, float]]) -> str:
    options = [o for o, _ in options_and_weights]
    weights = np.array([w for _, w in options_and_weights], dtype=float)
    weights /= weights.sum()
    return str(rng.choice(options, p=weights))


def build_customers(rng: np.random.Generator) -> pd.DataFrame:
    """Create anonymized customer profiles with cohort and return band."""
    ids = [f"CUST-{i:05d}" for i in range(1, N_CUSTOMERS + 1)]
    cohorts = rng.choice(["New", "Repeat"], size=N_CUSTOMERS, p=[0.42, 0.58])
    return_bands = rng.choice(["Low", "Medium", "High"], size=N_CUSTOMERS, p=[0.60, 0.30, 0.10])
    return pd.DataFrame(
        {
            "customer_id": ids,
            "customer_cohort": cohorts,
            "customer_return_band": return_bands,
        }
    )


def assign_warehouse(rng: np.random.Generator, brand: str, city_spec: dict, order_date: pd.Timestamp) -> str:
    """Assign warehouse with realistic primary routing plus elevated WH-BLR-02 volume for VerveThread."""
    # Ensure Scenario B warehouse has sufficient sample volume for statistical clarity
    if brand == ANOMALY_SCENARIOS["B"]["brand"]:
        if rng.random() < 0.45:
            return ANOMALY_SCENARIOS["B"]["warehouse_id"]
    if rng.random() < 0.80:
        return city_spec["primary_wh"]
    other_whs = [w for w in WAREHOUSES if w != city_spec["primary_wh"]]
    return str(rng.choice(other_whs))


def select_reason_and_subreason(
    rng: np.random.Generator,
    active_scenarios: list[str],
) -> tuple[str, str]:
    """Sample return reason and subreason respecting any active anomaly scenario."""
    if active_scenarios:
        scenario_key = active_scenarios[0]
        scenario = ANOMALY_SCENARIOS[scenario_key]
        reason = weighted_choice(rng, list(scenario["reason_mix"].items()))
        if scenario_key == "A" and reason == "Size / Fit Issue":
            return reason, weighted_choice(rng, scenario["size_subreasons"])
        if scenario_key == "B" and reason == "Product Quality Issue":
            return reason, weighted_choice(rng, scenario["quality_subreasons"])
        if scenario_key == "C" and reason == "Image / Description Mismatch":
            return reason, weighted_choice(rng, scenario["image_subreasons"])
        if scenario_key == "D" and reason == "Damaged Product":
            return reason, weighted_choice(rng, scenario["geo_damaged_subreasons"])
        if scenario_key == "D" and reason == "Late Delivery / Logistics":
            return reason, weighted_choice(rng, scenario["geo_logistics_subreasons"])
        return reason, weighted_choice(rng, RETURN_SUBREASONS[reason])

    reason = weighted_choice(rng, list(RETURN_REASON_WEIGHTS.items()))
    return reason, weighted_choice(rng, RETURN_SUBREASONS[reason])


def generate_dataset(seed: int = SEED) -> pd.DataFrame:
    """Generate the complete 10,000-row synthetic order-item DataFrame."""
    rng = np.random.default_rng(seed)
    catalog = build_catalog(rng)
    customers = build_customers(rng)

    # Index catalog by brand for weighted brand sampling
    skus_by_brand: dict[str, list[SkuRecord]] = {}
    for item in catalog:
        skus_by_brand.setdefault(item.brand, []).append(item)
    brand_names = [b["brand"] for b in BRAND_SPECS]
    brand_weights = np.array([b["weight"] for b in BRAND_SPECS], dtype=float)
    brand_weights /= brand_weights.sum()

    city_names = [c["city"] for c in CITY_SPECS]
    city_map = {c["city"]: c for c in CITY_SPECS}
    city_weights = np.array([c["weight"] for c in CITY_SPECS], dtype=float)
    city_weights /= city_weights.sum()

    # Slight weekend order uplift over the 90-day window
    all_dates = [START_DATE + pd.Timedelta(days=d) for d in range(N_DAYS)]
    date_weights = np.array([1.22 if d.day_of_week >= 5 else 1.0 for d in all_dates], dtype=float)
    date_weights /= date_weights.sum()

    # Build order item counts summing to exactly N_RECORDS
    order_sizes: list[int] = []
    remaining = N_RECORDS
    while remaining > 0:
        n_items = int(rng.choice([1, 2, 3, 4], p=[0.68, 0.22, 0.08, 0.02]))
        n_items = min(n_items, remaining)
        order_sizes.append(n_items)
        remaining -= n_items

    # Customer selection weights: Repeat customers order more frequently
    cust_weights = np.where(customers["customer_cohort"].to_numpy() == "Repeat", 2.1, 1.0)
    cust_weights /= cust_weights.sum()

    band_multipliers = {"Low": 0.80, "Medium": 1.10, "High": 1.55}

    rows: list[dict] = []
    item_seq = 1
    for order_idx, n_items in enumerate(order_sizes, start=1):
        order_id = f"ORD-{order_idx:06d}"
        date_pos = int(rng.choice(N_DAYS, p=date_weights))
        order_date = all_dates[date_pos]

        cust_idx = int(rng.choice(N_CUSTOMERS, p=cust_weights))
        cust_row = customers.iloc[cust_idx]
        customer_id = str(cust_row["customer_id"])
        customer_cohort = str(cust_row["customer_cohort"])
        customer_return_band = str(cust_row["customer_return_band"])

        city_name = str(rng.choice(city_names, p=city_weights))
        city_spec = city_map[city_name]
        pincode = str(rng.choice(city_spec["pincodes"]))
        payment_mode = str(rng.choice(["Prepaid", "COD"], p=[0.62, 0.38]))

        for _ in range(n_items):
            order_item_id = f"OI-{item_seq:06d}"
            item_seq += 1

            # Choose brand; slightly boost SolStride orders in Jaipur/Lucknow for Scenario D sample power
            brand = str(rng.choice(brand_names, p=brand_weights))
            if city_name in ANOMALY_SCENARIOS["D"]["cities"] and rng.random() < 0.22:
                brand = ANOMALY_SCENARIOS["D"]["brand"]

            sku_rec = skus_by_brand[brand][int(rng.integers(0, len(skus_by_brand[brand])))]
            size = str(rng.choice(sku_rec.sizes))
            warehouse_id = assign_warehouse(rng, brand, city_spec, order_date)

            # MVP grain: each order-item record represents exactly 1 unit
            quantity = 1
            item_value = round(sku_rec.base_price * quantity, 2)
            discount_pct = float(rng.choice([0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40],
                                            p=[0.18, 0.08, 0.18, 0.16, 0.16, 0.10, 0.09, 0.05]))
            discount = round(item_value * discount_pct, 2)

            # Delivery status probabilities (COD has modestly higher RTO)
            p_cancel = 0.052
            p_rto = 0.095 if payment_mode == "COD" else 0.032
            p_delivered = 1.0 - p_cancel - p_rto
            delivery_status = str(rng.choice(["Delivered", "Cancelled", "RTO"], p=[p_delivered, p_cancel, p_rto]))

            shipped_date = pd.NaT
            delivered_date = pd.NaT
            return_initiated_date = pd.NaT
            return_completed_date = pd.NaT
            return_status = "Not Applicable"
            return_reason = pd.NA
            return_subreason = pd.NA

            if delivery_status == "Cancelled":
                # Pre-shipment cancellation: no shipment, delivery, or return dates
                pass
            elif delivery_status == "RTO":
                # Shipped but returned to origin prior to delivery
                ship_lag = int(rng.choice([1, 2, 3], p=[0.50, 0.35, 0.15]))
                shipped_date = order_date + pd.Timedelta(days=ship_lag)
            else:
                # Delivered order item
                ship_lag = int(rng.choice([1, 2, 3], p=[0.52, 0.34, 0.14]))
                transit_days = int(rng.choice([2, 3, 4, 5, 6], p=[0.18, 0.32, 0.28, 0.15, 0.07]))
                shipped_date = order_date + pd.Timedelta(days=ship_lag)
                delivered_date = shipped_date + pd.Timedelta(days=transit_days)

                # Identify active controlled anomaly scenarios for this record
                active_scenarios: list[str] = []
                sc_a = ANOMALY_SCENARIOS["A"]
                if (
                    brand == sc_a["brand"]
                    and sku_rec.sku in sc_a["skus"]
                    and sc_a["start_date"] <= order_date <= sc_a["end_date"]
                ):
                    active_scenarios.append("A")

                sc_b = ANOMALY_SCENARIOS["B"]
                if (
                    brand == sc_b["brand"]
                    and warehouse_id == sc_b["warehouse_id"]
                    and sc_b["start_date"] <= order_date <= sc_b["end_date"]
                ):
                    active_scenarios.append("B")

                sc_c = ANOMALY_SCENARIOS["C"]
                if (
                    brand == sc_c["brand"]
                    and sku_rec.sku in sc_c["skus"]
                    and sc_c["start_date"] <= order_date <= sc_c["end_date"]
                ):
                    active_scenarios.append("C")

                sc_d = ANOMALY_SCENARIOS["D"]
                if (
                    brand == sc_d["brand"]
                    and city_name in sc_d["cities"]
                    and sc_d["start_date"] <= order_date <= sc_d["end_date"]
                ):
                    active_scenarios.append("D")

                if active_scenarios:
                    return_prob = max(ANOMALY_SCENARIOS[k]["return_prob"] for k in active_scenarios)
                else:
                    return_prob = sku_rec.base_return_prob * band_multipliers[customer_return_band]
                    # Subtle COD return bump in normal operations
                    if payment_mode == "COD":
                        return_prob *= 1.08
                    return_prob = min(return_prob, 0.30)

                if rng.random() < return_prob:
                    ret_init_lag = int(rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                                                  p=[0.14, 0.16, 0.15, 0.13, 0.11, 0.09, 0.08, 0.06, 0.04, 0.04]))
                    return_initiated_date = delivered_date + pd.Timedelta(days=ret_init_lag)

                    # ~86% completed returns, ~14% still Return Initiated (open)
                    if rng.random() < 0.86:
                        return_status = "Returned"
                        ret_comp_lag = int(rng.choice([3, 4, 5, 6, 7, 8], p=[0.18, 0.24, 0.24, 0.16, 0.11, 0.07]))
                        return_completed_date = return_initiated_date + pd.Timedelta(days=ret_comp_lag)
                    else:
                        return_status = "Return Initiated"

                    return_reason, return_subreason = select_reason_and_subreason(rng, active_scenarios)
                else:
                    return_status = "Not Returned"

            rows.append(
                {
                    "order_id": order_id,
                    "order_item_id": order_item_id,
                    "order_date": order_date.strftime("%Y-%m-%d"),
                    "shipped_date": shipped_date.strftime("%Y-%m-%d") if pd.notna(shipped_date) else pd.NA,
                    "delivered_date": delivered_date.strftime("%Y-%m-%d") if pd.notna(delivered_date) else pd.NA,
                    "return_initiated_date": (
                        return_initiated_date.strftime("%Y-%m-%d") if pd.notna(return_initiated_date) else pd.NA
                    ),
                    "return_completed_date": (
                        return_completed_date.strftime("%Y-%m-%d") if pd.notna(return_completed_date) else pd.NA
                    ),
                    "brand": sku_rec.brand,
                    "business_type": sku_rec.business_type,
                    "category": sku_rec.category,
                    "subcategory": sku_rec.subcategory,
                    "style_id": sku_rec.style_id,
                    "sku": sku_rec.sku,
                    "size": size,
                    "customer_id": customer_id,
                    "customer_cohort": customer_cohort,
                    "customer_return_band": customer_return_band,
                    "city": city_name,
                    "pincode": pincode,
                    "payment_mode": payment_mode,
                    "warehouse_id": warehouse_id,
                    "item_value": item_value,
                    "discount": discount,
                    "delivery_status": delivery_status,
                    "return_status": return_status,
                    "return_reason": return_reason,
                    "return_subreason": return_subreason,
                    "quantity": quantity,
                }
            )

    df = pd.DataFrame(rows, columns=REQUIRED_COLUMNS)
    return df


def validate_dataset(df: pd.DataFrame) -> list[tuple[str, bool, str]]:
    """Run all 15 Phase 02 validation checks and raise ValueError on failure."""
    checks: list[tuple[str, bool, str]] = []

    def add(label: str, ok: bool, detail: str) -> None:
        checks.append((label, ok, detail))

    # 1. Exact record count
    add("Exactly 10,000 order-item records", len(df) == N_RECORDS, f"count={len(df)}")

    # 2. Unique order_item_id
    dup_items = int(df["order_item_id"].duplicated().sum())
    add("No duplicate order_item_id values", dup_items == 0, f"duplicates={dup_items}")

    # 3. 10 distinct brands
    n_brands = int(df["brand"].nunique())
    add("Exactly 10 brands", n_brands == 10, f"brands={n_brands}")

    # 4. 4 distinct business types
    n_btypes = int(df["business_type"].nunique())
    add("Exactly 4 business types", n_btypes == 4, f"business_types={n_btypes}")

    # 5. 50-100 SKUs
    n_skus = int(df["sku"].nunique())
    add("Between 50 and 100 SKUs", 50 <= n_skus <= 100, f"skus={n_skus}")

    # 6. 10-15 cities
    n_cities = int(df["city"].nunique())
    add("Between 10 and 15 cities", 10 <= n_cities <= 15, f"cities={n_cities}")

    # 7. Multiple warehouses
    n_wh = int(df["warehouse_id"].nunique())
    add("Multiple warehouses", n_wh >= 3, f"warehouses={n_wh}")

    # 8. Valid chronological date sequences
    od = pd.to_datetime(df["order_date"])
    sd = pd.to_datetime(df["shipped_date"])
    dd = pd.to_datetime(df["delivered_date"])
    rid = pd.to_datetime(df["return_initiated_date"])
    rcd = pd.to_datetime(df["return_completed_date"])
    bad_dates = (
        int((sd.notna() & (sd < od)).sum())
        + int((dd.notna() & (sd.isna() | (dd < sd))).sum())
        + int((rid.notna() & (dd.isna() | (rid < dd))).sum())
        + int((rcd.notna() & (rid.isna() | (rcd < rid))).sum())
    )
    add("Valid chronological date sequences", bad_dates == 0, f"violations={bad_dates}")

    # 9. Valid transaction values (quantity strictly 1 for MVP)
    bad_vals = (
        int((df["item_value"] <= 0).sum())
        + int((df["discount"] < 0).sum())
        + int((df["discount"] >= df["item_value"]).sum())
        + int((df["quantity"] != 1).sum())
    )
    add("Valid transaction values and MVP quantity=1", bad_vals == 0, f"violations={bad_vals}")

    # 10. Correct return-status relationships
    deliv = df["delivery_status"] == "Delivered"
    ret_done = df["return_status"] == "Returned"
    ret_open = df["return_status"] == "Return Initiated"
    not_ret = df["return_status"] == "Not Returned"
    not_app = df["return_status"] == "Not Applicable"
    bad_rel = (
        int((~deliv & ~not_app).sum())
        + int((deliv & not_app).sum())
        + int((ret_done & (rid.isna() | rcd.isna() | df["return_reason"].isna() | df["return_subreason"].isna())).sum())
        + int((ret_open & (rid.isna() | rcd.notna() | df["return_reason"].isna() | df["return_subreason"].isna())).sum())
        + int((not_ret & (rid.notna() | rcd.notna())).sum())
    )
    add("Correct return-status relationships", bad_rel == 0, f"violations={bad_rel}")

    # 11. No return reasons for non-returned items
    non_returned = df["return_status"].isin(["Not Returned", "Not Applicable"])
    bad_reasons = int((non_returned & (df["return_reason"].notna() | df["return_subreason"].notna())).sum())
    add("No return reasons for non-returned items", bad_reasons == 0, f"violations={bad_reasons}")

    # 12. Cancelled and RTO distinguishable & never delivered
    cancelled = df["delivery_status"] == "Cancelled"
    rto = df["delivery_status"] == "RTO"
    bad_crto = (
        int((cancelled & (sd.notna() | dd.notna())).sum())
        + int((rto & (sd.isna() | dd.notna())).sum())
        + int((cancelled.sum() == 0) or (rto.sum() == 0))
    )
    add(
        "Cancelled and RTO distinguishable",
        bad_crto == 0,
        f"cancelled={int(cancelled.sum())}, rto={int(rto.sum())}, violations={bad_crto}",
    )

    # 13. Reproducibility with fixed seed
    df_repeat = generate_dataset(seed=SEED)
    reproducible = df.equals(df_repeat)
    add("Fixed random seed reproducibility", reproducible, f"seed={SEED}, exact_match={reproducible}")

    # 14. All required columns exist in exact order
    cols_ok = list(df.columns) == REQUIRED_COLUMNS
    add("All required columns exist", cols_ok, f"column_count={len(df.columns)}")

    # 15. No PII columns or patterns (emails, 10-digit Indian phone numbers)
    pii_col_names = {"name", "full_name", "first_name", "last_name", "email", "phone", "mobile", "address", "aadhaar", "pan"}
    bad_pii_cols = [c for c in df.columns if c.lower() in pii_col_names]
    cust_format_ok = bool(df["customer_id"].str.fullmatch(r"CUST-\d{5}").all())
    email_pattern = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    phone_pattern = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
    has_email = False
    has_phone = False
    for col in df.select_dtypes(include=["object", "string"]).columns:
        non_null = df[col].dropna().astype(str)
        if not has_email and non_null.str.contains(email_pattern, regex=True).any():
            has_email = True
        if not has_phone and non_null.str.contains(phone_pattern, regex=True).any():
            has_phone = True
    pii_ok = (len(bad_pii_cols) == 0) and cust_format_ok and (not has_email) and (not has_phone)
    add(
        "No personally identifiable information",
        pii_ok,
        f"pii_cols={len(bad_pii_cols)}, cust_anonymised={cust_format_ok}, emails={has_email}, phones={has_phone}",
    )

    # 16. All 7 raw primary return reasons present (covering all 6 standard categories)
    present_reasons = set(df["return_reason"].dropna().unique())
    expected_reasons = set(RETURN_REASON_WEIGHTS.keys())
    missing_reasons = sorted(expected_reasons - present_reasons)
    add(
        "All primary return-reason categories represented",
        len(missing_reasons) == 0,
        f"present={len(present_reasons)}/{len(expected_reasons)}, missing={missing_reasons}",
    )

    failed = [c for c in checks if not c[1]]
    if failed:
        msg = "; ".join(f"{name} ({detail})" for name, _, detail in failed)
        raise ValueError(f"Validation failed: {msg}")
    return checks


def build_data_dictionary(df: pd.DataFrame) -> pd.DataFrame:
    """Create the reference data dictionary CSV with name, type, description, and example."""
    first_ret = df.loc[df["return_status"] == "Returned"].iloc[0]
    first_row = df.iloc[0]

    def example(col: str, prefer_returned: bool = False) -> str:
        val = first_ret[col] if prefer_returned else first_row[col]
        if pd.isna(val):
            return str(first_ret[col]) if pd.notna(first_ret[col]) else ""
        return str(val)

    entries = [
        ("order_id", "string", "Unique identifier for a customer order (may contain multiple order items).", example("order_id")),
        ("order_item_id", "string", "Unique primary identifier for each individual order line item.", example("order_item_id")),
        ("order_date", "date (YYYY-MM-DD)", "Date when the order was placed.", example("order_date")),
        ("shipped_date", "date (YYYY-MM-DD, nullable)", "Date when the item shipped from the warehouse; blank for pre-shipment cancellations.", example("shipped_date", True)),
        ("delivered_date", "date (YYYY-MM-DD, nullable)", "Date when the item was delivered to the customer; blank for Cancelled and RTO items.", example("delivered_date", True)),
        ("return_initiated_date", "date (YYYY-MM-DD, nullable)", "Date when the customer initiated a return request; blank if not returned.", example("return_initiated_date", True)),
        ("return_completed_date", "date (YYYY-MM-DD, nullable)", "Date when a return completed and closed; blank for Return Initiated or non-returned items.", example("return_completed_date", True)),
        ("brand", "string", "Synthetic, fictional brand name associated with the product (not real Myntra brands).", example("brand")),
        ("business_type", "string", "Commercial sourcing model (Private Label, Marketplace, Licensed Brand, Wholesale / Retail).", example("business_type")),
        ("category", "string", "Top-level product category.", example("category")),
        ("subcategory", "string", "Product subcategory within the top-level category.", example("subcategory")),
        ("style_id", "string", "Product style identifier shared across color/SKU variants.", example("style_id")),
        ("sku", "string", "Stock keeping unit identifier representing a style and variant.", example("sku")),
        ("size", "string", "Product size code (apparel, footwear UK sizing, kids age band, or One Size/Free Size).", example("size")),
        ("customer_id", "string", "Anonymised synthetic customer identifier (CUST-XXXXX); contains no PII.", example("customer_id")),
        ("customer_cohort", "string", "Customer lifecycle segment (New or Repeat).", example("customer_cohort")),
        ("customer_return_band", "string", "Synthetic historical return-propensity tier (Low, Medium, High).", example("customer_return_band")),
        ("city", "string", "Indian delivery city (12 synthetic-distribution cities).", example("city")),
        ("pincode", "string", "6-digit delivery postal code corresponding to the city.", example("pincode")),
        ("payment_mode", "string", "Payment method used for the order (Prepaid or COD).", example("payment_mode")),
        ("warehouse_id", "string", "Fulfillment warehouse identifier handling the order item.", example("warehouse_id")),
        ("item_value", "float (INR)", "Gross line-item transaction value before discount (unit price x quantity).", example("item_value")),
        ("discount", "float (INR)", "Discount amount applied to the line item (0 <= discount < item_value).", example("discount")),
        ("delivery_status", "string", "Fulfillment outcome (Delivered, Cancelled, or RTO).", example("delivery_status", True)),
        ("return_status", "string", "Return lifecycle status (Returned, Return Initiated, Not Returned, or Not Applicable).", example("return_status", True)),
        ("return_reason", "string (nullable)", "Primary customer-reported return reason; blank for non-returned items.", example("return_reason", True)),
        ("return_subreason", "string (nullable)", "Detailed sub-reason under return_reason; blank for non-returned items.", example("return_subreason", True)),
        ("quantity", "integer", "Number of units ordered for this line item (always 1 for MVP single-unit grain).", example("quantity")),
    ]
    return pd.DataFrame(entries, columns=["column_name", "data_type", "description", "example_value"])


def format_counts_table(series: pd.Series, col_label: str) -> str:
    vc = series.value_counts(dropna=False)
    lines = [f"| {col_label} | Count | Share (%) |", "| --- | ---: | ---: |"]
    total = len(series)
    for key, cnt in vc.items():
        label = "(null / blank)" if pd.isna(key) else str(key)
        lines.append(f"| {label} | {int(cnt):,} | {cnt / total * 100:.2f}% |")
    return "\n".join(lines)


def write_generation_report(df: pd.DataFrame, checks: list[tuple[str, bool, str]]) -> None:
    """Generate reports/data_generation_report.md summarizing the generated dataset."""
    n_records = len(df)
    n_orders = int(df["order_id"].nunique())
    n_items = int(df["order_item_id"].nunique())
    n_brands = int(df["brand"].nunique())
    n_btypes = int(df["business_type"].nunique())
    n_skus = int(df["sku"].nunique())
    n_styles = int(df["style_id"].nunique())
    n_cities = int(df["city"].nunique())
    n_pincodes = int(df["pincode"].nunique())
    n_warehouses = int(df["warehouse_id"].nunique())
    n_customers = int(df["customer_id"].nunique())
    min_date = df["order_date"].min()
    max_date = df["order_date"].max()

    # Slice counts (counts only — no formal return-rate or anomaly-detection analytics)
    deliv_df = df[df["delivery_status"] == "Delivered"].copy()
    od_deliv = pd.to_datetime(deliv_df["order_date"])

    def slice_count_line(label: str, mask: pd.Series) -> str:
        sub = deliv_df[mask]
        n_del = len(sub)
        n_ret = int(sub["return_status"].isin(["Returned", "Return Initiated"]).sum())
        return f"| {label} | {n_del:,} | {n_ret:,} |"

    sc_a, sc_b, sc_c, sc_d = (ANOMALY_SCENARIOS[k] for k in ("A", "B", "C", "D"))
    anomaly_counts_md = "\n".join([
        "| Scenario & Affected Slice (Delivered) | Eligible Delivered Items | Returned / Initiated Count |",
        "| --- | ---: | ---: |",
        slice_count_line(
            f"A — {sc_a['brand']} ({', '.join(sc_a['skus'])}, {sc_a['start_date'].date()} to {sc_a['end_date'].date()})",
            (deliv_df["brand"] == sc_a["brand"]) & (deliv_df["sku"].isin(sc_a["skus"])) & (od_deliv >= sc_a["start_date"]),
        ),
        slice_count_line(
            f"B — {sc_b['brand']} (WH `{sc_b['warehouse_id']}`, {sc_b['start_date'].date()} to {sc_b['end_date'].date()})",
            (deliv_df["brand"] == sc_b["brand"]) & (deliv_df["warehouse_id"] == sc_b["warehouse_id"]) & (od_deliv >= sc_b["start_date"]),
        ),
        slice_count_line(
            f"C — {sc_c['brand']} ({', '.join(sc_c['skus'])}, {sc_c['start_date'].date()} to {sc_c['end_date'].date()})",
            (deliv_df["brand"] == sc_c["brand"]) & (deliv_df["sku"].isin(sc_c["skus"])) & (od_deliv >= sc_c["start_date"]),
        ),
        slice_count_line(
            f"D — {sc_d['brand']} ({', '.join(sc_d['cities'])}, {sc_d['start_date'].date()} to {sc_d['end_date'].date()})",
            (deliv_df["brand"] == sc_d["brand"]) & (deliv_df["city"].isin(sc_d["cities"])) & (od_deliv >= sc_d["start_date"]),
        ),
    ])

    val_lines = ["| # | Validation Check | Result | Details |", "| --- | --- | --- | --- |"]
    for idx, (label, ok, detail) in enumerate(checks, start=1):
        val_lines.append(f"| {idx} | {label} | {'PASS' if ok else 'FAIL'} | `{detail}` |")
    val_md = "\n".join(val_lines)

    report = f"""# Returns Radar — Synthetic Data Generation Report

**Phase:** 02 — Environment Setup and Synthetic Data Generation  
**Script:** `src/generate_data.py`  
**Random Seed:** `{SEED}` (fixed, deterministic via `numpy.random.default_rng({SEED})`)  
**Dataset File:** `data/raw/orders.csv`  
**Data Dictionary:** `data/reference/data_dictionary.csv`

> **Synthetic Data Disclaimer:** All records, brands, SKUs, customers, orders, and injected anomaly scenarios in this dataset are **100% synthetic and simulated** for analytical demonstration. They do **not** represent actual Myntra data or any real company's operational results.

---

## 1. Dataset Summary

| Metric | Value |
| --- | ---: |
| Total generated records (order items) | {n_records:,} |
| Unique orders (`order_id`) | {n_orders:,} |
| Unique order items (`order_item_id`) | {n_items:,} |
| Distinct brands (`brand`) | {n_brands} |
| Distinct business types (`business_type`) | {n_btypes} |
| Distinct styles (`style_id`) | {n_styles} |
| Distinct SKUs (`sku`) | {n_skus} |
| Distinct cities (`city`) | {n_cities} |
| Distinct pincodes (`pincode`) | {n_pincodes} |
| Distinct warehouses (`warehouse_id`) | {n_warehouses} |
| Distinct anonymised customers (`customer_id`) | {n_customers:,} |
| Order date range (`order_date`) | `{min_date}` to `{max_date}` ({N_DAYS} days) |
| Total columns | {len(df.columns)} |

---

## 2. Delivery-Status Distribution

{format_counts_table(df["delivery_status"], "delivery_status")}

---

## 3. Return-Status Distribution

{format_counts_table(df["return_status"], "return_status")}

---

## 4. Return-Reason Distribution (All Records)

{format_counts_table(df["return_reason"], "return_reason")}

---

## 5. Controlled Anomaly Injection Summary

Four simulated business scenarios were deliberately injected into distinct fictional brands so downstream analytical phases can detect and diagnose them against normal operating slices. (Formal return-rate calculations, baseline modeling, and anomaly-detection algorithms are intentionally deferred to later phases.)

| Scenario | Type | Target Brand | Concentrated Scope | Active Window | Configured Return Prob. | Dominant Simulated Driver |
| --- | --- | --- | --- | --- | ---: | --- |
| **A** | {sc_a['name']} | `{sc_a['brand']}` | SKUs `{', '.join(sc_a['skus'])}` | `{sc_a['start_date'].date()}` to `{sc_a['end_date'].date()}` | {sc_a['return_prob']:.0%} | `Size / Fit Issue` (`Inconsistent Size Chart`, `Too Small`) |
| **B** | {sc_b['name']} | `{sc_b['brand']}` | Warehouse `{sc_b['warehouse_id']}` | `{sc_b['start_date'].date()}` to `{sc_b['end_date'].date()}` | {sc_b['return_prob']:.0%} | `Product Quality Issue` (`Stitching / Seam Failure`, `Fabric / Material Defect`) |
| **C** | {sc_c['name']} | `{sc_c['brand']}` | SKUs `{', '.join(sc_c['skus'])}` | `{sc_c['start_date'].date()}` to `{sc_c['end_date'].date()}` | {sc_c['return_prob']:.0%} | `Image / Description Mismatch` (`Color Different from Photo`, `Fabric Appearance Mismatch`) |
| **D** | {sc_d['name']} | `{sc_d['brand']}` | Cities `{', '.join(sc_d['cities'])}` | `{sc_d['start_date'].date()}` to `{sc_d['end_date'].date()}` | {sc_d['return_prob']:.0%} | `Damaged Product` & `Late Delivery / Logistics` (`Damaged on Arrival`, `Delayed Delivery`) |

### Affected Slice Volumes (for downstream statistical power)

{anomaly_counts_md}

---

## 6. Dataset Generation Assumptions

1. **Synthetic fictional catalog:** All 10 brands (`Aarambh Apparel`, `VerveThread`, `KalaWeave`, `SolStride`, `NorthLoom`, `SaffronDrape`, `UrbanPebble`, `MonsoonCraft`, `TerraLuxe`, `PulseFit`) and 80 SKUs are fictional and independent of any real retailer.
2. **Line-item grain:** Each row represents one `order_item_id`. Multi-item orders share order-level attributes (`order_date`, `customer_id`, `customer_cohort`, `customer_return_band`, `city`, `pincode`, `payment_mode`).
3. **Calendar window:** Fixed 90-day window (`2026-09-01` to `2026-11-29`) with a modest weekend volume uplift (`1.22x`). Post-order shipping, delivery, and return timestamps remain on or before `2026-12-26`.
4. **Pricing & quantity:** `item_value` represents gross line-item value in INR (`unit_price × quantity`). `discount` is always non-negative and strictly less than `item_value`. `quantity` is fixed at `1` for every record under the Phase 03 MVP single-unit grain revision.
5. **Fulfillment & status rules:**
   - `Cancelled` orders are treated as pre-shipment cancellations (no `shipped_date`, `delivered_date`, or return dates; `return_status = Not Applicable`).
   - `RTO` orders have `shipped_date` populated but no `delivered_date` or return dates (`return_status = Not Applicable`); COD orders carry a higher RTO probability (`9.5%` vs `3.2%` prepaid).
   - `Delivered` items transition to `Not Returned`, `Return Initiated` (open; no `return_completed_date`), or `Returned` (closed; both return dates present).
6. **Anonymised customers:** `customer_id` uses the synthetic format `CUST-00001` through `CUST-04200`. No names, emails, phone numbers, or street addresses exist.
7. **Controlled noise & baselines:** Non-anomalous items follow brand-level base return probabilities (`11.0%`–`15.5%`) modulated by `customer_return_band` (`Low: 0.80x`, `Medium: 1.10x`, `High: 1.55x`) and payment mode (`COD: 1.08x`).
8. **Phase 03 generator revision:** Updated from the initial Phase 02 run to (a) enforce `quantity = 1` consistently for the MVP grain and (b) elevate `Damaged Product` and `Wrong Product Delivered` to top-level primary `return_reason` categories so all six standardised categories are represented while keeping Scenarios A–D intact.
9. **Scope boundary:** Generator produces raw synthetic data only; cleaning, SQL loading, metric calculation, baseline modeling, anomaly detection, root cause analysis, and dashboarding are handled in separate phases.

---

## 7. Validation Results

{val_md}
"""
    REPORT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUTPUT.write_text(report, encoding="utf-8")


def main() -> None:
    df = generate_dataset(seed=SEED)
    checks = validate_dataset(df)

    ORDERS_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    DICTIONARY_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(ORDERS_OUTPUT, index=False, encoding="utf-8")

    dict_df = build_data_dictionary(df)
    dict_df.to_csv(DICTIONARY_OUTPUT, index=False, encoding="utf-8")

    write_generation_report(df, checks)

    print(f"Generated {len(df):,} rows -> {ORDERS_OUTPUT}")
    print(f"Data dictionary ({len(dict_df)} columns) -> {DICTIONARY_OUTPUT}")
    print(f"Generation report -> {REPORT_OUTPUT}")
    print(f"All {len(checks)} validation checks PASSED.")


if __name__ == "__main__":
    main()
