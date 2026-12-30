"""Reproducible data cleaning and validation pipeline for Returns Radar (Phase 03).

Reads data/raw/orders.csv read-only, never modifies the raw file, applies
explicit duplicate, missing-value, date, financial, relationship, status,
return-reason standardisation, and 30-day cohort-maturity rules, and writes:

- data/processed/cleaned_orders.csv
- data/processed/quarantined_records.csv
- data/reference/data_dictionary.csv
- reports/data_quality_report.md
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_INPUT = PROJECT_ROOT / "data" / "raw" / "orders.csv"
CLEANED_OUTPUT = PROJECT_ROOT / "data" / "processed" / "cleaned_orders.csv"
QUARANTINED_OUTPUT = PROJECT_ROOT / "data" / "processed" / "quarantined_records.csv"
DICTIONARY_OUTPUT = PROJECT_ROOT / "data" / "reference" / "data_dictionary.csv"
REPORT_OUTPUT = PROJECT_ROOT / "reports" / "data_quality_report.md"

# Fixed snapshot date for Phase 03 (explicitly distinct from max return_completed_date)
DATA_AS_OF_DATE = pd.Timestamp("2026-12-30")
OBSERVATION_WINDOW_DAYS = 30

RAW_REQUIRED_COLUMNS = [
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

CLEANED_COLUMNS = [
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
    "return_reason_original",
    "return_subreason",
    "quantity",
    "is_eligible_delivered",
    "cohort_maturity_status",
]

MANDATORY_NON_NULL_COLUMNS = [
    "order_id",
    "order_item_id",
    "order_date",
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
    "quantity",
]

DATE_COLUMNS = [
    "order_date",
    "shipped_date",
    "delivered_date",
    "return_initiated_date",
    "return_completed_date",
]

VALID_DELIVERY_STATUSES = {"Delivered", "Cancelled", "RTO"}
VALID_RETURN_STATUSES = {"Returned", "Return Initiated", "Not Returned", "Not Applicable"}

STANDARD_RETURN_REASONS = [
    "Size/Fit",
    "Product Quality",
    "Image Mismatch",
    "Wrong Product Delivered",
    "Damaged Product",
    "Other",
]

# Transparent, deterministic mapping from source values to the 6 standard categories
RETURN_REASON_MAP = {
    "Size / Fit Issue": "Size/Fit",
    "Product Quality Issue": "Product Quality",
    "Image / Description Mismatch": "Image Mismatch",
    "Wrong Product Delivered": "Wrong Product Delivered",
    "Damaged Product": "Damaged Product",
    "Changed Mind": "Other",
    "Late Delivery / Logistics": "Other",
}

# Prior Phase 02 snapshot reference (recorded before Phase 03 generator revision)
PRIOR_PHASE02_SHA256 = "2248CC646B32EBABEAE5CBBF347576276742003E3ACD693D87F7CE70F70F88A2"


@dataclass
class CleaningAudit:
    raw_row_count: int = 0
    raw_sha256: str = ""
    exact_duplicate_rows: int = 0
    duplicate_order_item_ids: int = 0
    conflicting_order_item_ids: int = 0
    missing_before: dict[str, int] = field(default_factory=dict)
    missing_mandatory_rows: int = 0
    invalid_date_rows: int = 0
    invalid_financial_rows: int = 0
    invalid_quantity_rows: int = 0
    invalid_status_rows: int = 0
    relationship_inconsistency_rows: int = 0
    relationship_summary: dict[str, int] = field(default_factory=dict)
    unmapped_return_reasons: list[str] = field(default_factory=list)
    whitespace_trimmed_cells: int = 0
    records_corrected: int = 0
    records_excluded: int = 0
    records_quarantined: int = 0
    final_usable_records: int = 0
    validation_checks: list[tuple[str, bool, str]] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _parse_dates(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse YYYY-MM-DD strictly; return (parsed_timestamps, unparseable_mask)."""
    non_null = series.notna() & (series.astype(str).str.strip() != "")
    parsed = pd.to_datetime(series.where(non_null, pd.NA), format="%Y-%m-%d", errors="coerce")
    bad_mask = non_null & parsed.isna()
    return parsed, bad_mask


def clean_dataframe(
    raw_df: pd.DataFrame,
    as_of_date: pd.Timestamp = DATA_AS_OF_DATE,
    window_days: int = OBSERVATION_WINDOW_DAYS,
) -> tuple[pd.DataFrame, pd.DataFrame, CleaningAudit]:
    """Clean, validate, enrich, and split raw order items into usable and quarantined sets."""
    audit = CleaningAudit(raw_row_count=len(raw_df))

    missing_cols = [c for c in RAW_REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"Missing required raw columns: {missing_cols}")

    df = raw_df[RAW_REQUIRED_COLUMNS].copy()
    audit.missing_before = {col: int(cnt) for col, cnt in df.isna().sum().items() if cnt > 0}

    # Preserve an exact copy of raw values per row for quarantine output
    reasons_by_idx: dict[int, list[str]] = {idx: [] for idx in df.index}

    def flag_rows(mask: pd.Series, message: str) -> None:
        for idx in df.index[mask.fillna(False)]:
            reasons_by_idx[idx].append(message)

    # ------------------------------------------------------------------
    # 0. Light whitespace hygiene (counted explicitly as corrections)
    # ------------------------------------------------------------------
    corrected_row_mask = pd.Series(False, index=df.index)
    for col in df.select_dtypes(include=["object", "string"]).columns:
        non_null = df[col].notna()
        stripped = df.loc[non_null, col].astype(str).str.strip()
        changed = stripped != df.loc[non_null, col].astype(str)
        if changed.any():
            n_changed = int(changed.sum())
            audit.whitespace_trimmed_cells += n_changed
            df.loc[non_null, col] = stripped
            # Convert empty strings after trimming back to NA
            empty_after = df[col].notna() & (df[col].astype(str) == "")
            if empty_after.any():
                df.loc[empty_after, col] = pd.NA
            changed_idx = df.loc[non_null].index[changed]
            corrected_row_mask.loc[changed_idx] = True

    # ------------------------------------------------------------------
    # A. Duplicate detection (no silent deletion)
    # ------------------------------------------------------------------
    exact_dup_mask = df.duplicated(keep="first")
    audit.exact_duplicate_rows = int(exact_dup_mask.sum())

    dup_id_all_mask = df["order_item_id"].notna() & df["order_item_id"].duplicated(keep=False)
    dup_id_extra_mask = df["order_item_id"].notna() & df["order_item_id"].duplicated(keep="first")
    audit.duplicate_order_item_ids = int(dup_id_extra_mask.sum())

    # Conflicting records share order_item_id but differ in at least one other field
    conflict_ids: set[str] = set()
    if dup_id_all_mask.any():
        dup_sub = df.loc[dup_id_all_mask]
        compare_cols = [c for c in RAW_REQUIRED_COLUMNS if c != "order_item_id"]
        for oid, grp in dup_sub.groupby("order_item_id", dropna=True):
            # Treat NaN consistently using dropna=False via fill sentinel
            if len(grp[compare_cols].fillna("<NA>").drop_duplicates()) > 1:
                conflict_ids.add(str(oid))
    audit.conflicting_order_item_ids = len(conflict_ids)

    flag_rows(exact_dup_mask, "exact_duplicate_row")
    non_exact_dup_id = dup_id_extra_mask & ~exact_dup_mask & ~df["order_item_id"].astype(str).isin(conflict_ids)
    flag_rows(non_exact_dup_id, "duplicate_order_item_id")
    conflict_mask = df["order_item_id"].astype(str).isin(conflict_ids)
    flag_rows(conflict_mask, "conflicting_order_item_id")

    # ------------------------------------------------------------------
    # B. Missing mandatory values
    # ------------------------------------------------------------------
    mand_missing_mask = df[MANDATORY_NON_NULL_COLUMNS].isna().any(axis=1)
    audit.missing_mandatory_rows = int(mand_missing_mask.sum())
    flag_rows(mand_missing_mask, "missing_mandatory_field")

    # ------------------------------------------------------------------
    # C. Date parsing & conditional chronological validation
    # ------------------------------------------------------------------
    parsed_dates: dict[str, pd.Series] = {}
    bad_parse_any = pd.Series(False, index=df.index)
    for col in DATE_COLUMNS:
        parsed, bad = _parse_dates(df[col])
        parsed_dates[col] = parsed
        bad_parse_any |= bad
        flag_rows(bad, f"unparseable_{col}")

    od = parsed_dates["order_date"]
    sd = parsed_dates["shipped_date"]
    dd = parsed_dates["delivered_date"]
    rid = parsed_dates["return_initiated_date"]
    rcd = parsed_dates["return_completed_date"]

    bad_ship_before_ord = sd.notna() & od.notna() & (sd < od)
    bad_deliv_before_ship = dd.notna() & (sd.isna() | (dd < sd))
    bad_retinit_before_deliv = rid.notna() & (dd.isna() | (rid < dd))
    bad_retcomp_before_retinit = rcd.notna() & (rid.isna() | (rcd < rid))
    bad_future_date = (
        (od.notna() & (od > as_of_date))
        | (sd.notna() & (sd > as_of_date))
        | (dd.notna() & (dd > as_of_date))
        | (rid.notna() & (rid > as_of_date))
        | (rcd.notna() & (rcd > as_of_date))
    )

    flag_rows(bad_ship_before_ord, "shipped_date_before_order_date")
    flag_rows(bad_deliv_before_ship, "delivered_date_invalid_vs_shipped_date")
    flag_rows(bad_retinit_before_deliv, "return_initiated_date_before_delivered_date")
    flag_rows(bad_retcomp_before_retinit, "return_completed_date_before_return_initiated_date")
    flag_rows(bad_future_date, "date_after_data_as_of_date")

    invalid_date_mask = (
        bad_parse_any
        | bad_ship_before_ord
        | bad_deliv_before_ship
        | bad_retinit_before_deliv
        | bad_retcomp_before_retinit
        | bad_future_date
    )
    audit.invalid_date_rows = int(invalid_date_mask.sum())

    # ------------------------------------------------------------------
    # D. Financial & quantity validation (MVP strictly requires quantity == 1)
    # ------------------------------------------------------------------
    item_val = pd.to_numeric(df["item_value"], errors="coerce")
    disc = pd.to_numeric(df["discount"], errors="coerce")
    qty = pd.to_numeric(df["quantity"], errors="coerce")

    bad_item_val = item_val.isna() | ~np.isfinite(item_val) | (item_val <= 0)
    bad_disc = disc.isna() | ~np.isfinite(disc) | (disc < 0) | (item_val.notna() & (disc >= item_val))
    bad_qty_non_int = qty.isna() | ~np.isfinite(qty) | ((qty % 1) != 0)
    bad_qty_mvp = ~bad_qty_non_int & (qty != 1)

    flag_rows(bad_item_val, "invalid_item_value")
    flag_rows(bad_disc, "invalid_discount")
    flag_rows(bad_qty_non_int, "invalid_quantity_format")
    flag_rows(bad_qty_mvp, "quantity_not_equal_to_1_mvp")

    audit.invalid_quantity_rows = int((bad_qty_non_int | bad_qty_mvp).sum())
    audit.invalid_financial_rows = int((bad_item_val | bad_disc | bad_qty_non_int | bad_qty_mvp).sum())

    # ------------------------------------------------------------------
    # E. Relationship consistency validation
    # ------------------------------------------------------------------
    rel_pairs = [
        ("sku", "brand", "sku_brand_inconsistency"),
        ("sku", "style_id", "sku_style_inconsistency"),
        ("brand", "business_type", "brand_business_type_inconsistency"),
        ("pincode", "city", "pincode_city_inconsistency"),
        ("customer_id", "customer_cohort", "customer_cohort_inconsistency"),
        ("customer_id", "customer_return_band", "customer_return_band_inconsistency"),
        ("order_id", "order_date", "order_date_inconsistency"),
        ("order_id", "customer_id", "order_customer_inconsistency"),
        ("order_id", "city", "order_city_inconsistency"),
        ("order_id", "pincode", "order_pincode_inconsistency"),
        ("order_id", "payment_mode", "order_payment_mode_inconsistency"),
    ]
    rel_bad_any = pd.Series(False, index=df.index)
    for key_col, val_col, reason_tag in rel_pairs:
        valid_sub = df[df[key_col].notna() & df[val_col].notna()]
        nuniq = valid_sub.groupby(key_col)[val_col].nunique()
        bad_keys = nuniq[nuniq > 1].index
        audit.relationship_summary[f"{key_col}->{val_col}"] = int(len(bad_keys))
        if len(bad_keys) > 0:
            m = df[key_col].isin(bad_keys)
            rel_bad_any |= m
            flag_rows(m, reason_tag)
    audit.relationship_inconsistency_rows = int(rel_bad_any.sum())

    # ------------------------------------------------------------------
    # F. Delivery & return status validation
    # ------------------------------------------------------------------
    bad_deliv_enum = df["delivery_status"].notna() & ~df["delivery_status"].isin(VALID_DELIVERY_STATUSES)
    bad_ret_enum = df["return_status"].notna() & ~df["return_status"].isin(VALID_RETURN_STATUSES)

    is_deliv = df["delivery_status"] == "Delivered"
    is_cancel = df["delivery_status"] == "Cancelled"
    is_rto = df["delivery_status"] == "RTO"

    is_ret_done = df["return_status"] == "Returned"
    is_ret_open = df["return_status"] == "Return Initiated"
    is_not_ret = df["return_status"] == "Not Returned"
    is_not_app = df["return_status"] == "Not Applicable"

    bad_cancel_dates = is_cancel & (sd.notna() | dd.notna())
    bad_rto_dates = is_rto & (sd.isna() | dd.notna())
    bad_deliv_dates_missing = is_deliv & (sd.isna() | dd.isna())
    bad_non_deliv_ret_status = (is_cancel | is_rto) & ~is_not_app
    bad_deliv_ret_status = is_deliv & is_not_app
    bad_ret_done_fields = is_ret_done & (rid.isna() | rcd.isna() | df["return_reason"].isna() | df["return_subreason"].isna())
    bad_ret_open_fields = is_ret_open & (rid.isna() | rcd.notna() | df["return_reason"].isna() | df["return_subreason"].isna())
    bad_non_ret_fields = (is_not_ret | is_not_app) & (
        rid.notna() | rcd.notna() | df["return_reason"].notna() | df["return_subreason"].notna()
    )

    status_rules = [
        (bad_deliv_enum, "invalid_delivery_status"),
        (bad_ret_enum, "invalid_return_status"),
        (bad_cancel_dates, "cancelled_has_ship_or_delivery_date"),
        (bad_rto_dates, "rto_invalid_ship_or_delivery_date"),
        (bad_deliv_dates_missing, "delivered_missing_ship_or_delivery_date"),
        (bad_non_deliv_ret_status, "non_delivered_invalid_return_status"),
        (bad_deliv_ret_status, "delivered_has_not_applicable_return_status"),
        (bad_ret_done_fields, "returned_missing_required_return_fields"),
        (bad_ret_open_fields, "return_initiated_invalid_return_fields"),
        (bad_non_ret_fields, "non_returned_has_return_fields"),
    ]
    invalid_status_mask = pd.Series(False, index=df.index)
    for mask, tag in status_rules:
        invalid_status_mask |= mask
        flag_rows(mask, tag)
    audit.invalid_status_rows = int(invalid_status_mask.sum())

    # ------------------------------------------------------------------
    # G. Standardise return reasons (preserve return_reason_original)
    # ------------------------------------------------------------------
    return_reason_orig = df["return_reason"].copy()
    has_reason = return_reason_orig.notna()
    unmapped_mask = has_reason & ~return_reason_orig.isin(RETURN_REASON_MAP)
    if unmapped_mask.any():
        audit.unmapped_return_reasons = sorted(return_reason_orig.loc[unmapped_mask].astype(str).unique().tolist())
        flag_rows(unmapped_mask, "unmapped_return_reason")
    mapped_reason = return_reason_orig.map(RETURN_REASON_MAP)

    # ------------------------------------------------------------------
    # Split into clean vs quarantined (zero silent drops)
    # ------------------------------------------------------------------
    quarantine_mask = pd.Series([len(reasons_by_idx[idx]) > 0 for idx in df.index], index=df.index)

    quarantined_df = raw_df.loc[quarantine_mask].copy()
    quarantined_df["exclusion_reason"] = ["; ".join(reasons_by_idx[idx]) for idx in df.index[quarantine_mask]]
    quarantined_df = quarantined_df.reset_index(drop=True)

    clean_idx = df.index[~quarantine_mask]
    cleaned = df.loc[clean_idx].copy()

    # Format dates consistently as YYYY-MM-DD strings (blanks for legitimate nulls)
    for col in DATE_COLUMNS:
        cleaned[col] = parsed_dates[col].loc[clean_idx].dt.strftime("%Y-%m-%d")

    cleaned["item_value"] = item_val.loc[clean_idx].round(2)
    cleaned["discount"] = disc.loc[clean_idx].round(2)
    cleaned["quantity"] = qty.loc[clean_idx].astype(int)
    cleaned["return_reason_original"] = return_reason_orig.loc[clean_idx]
    cleaned["return_reason"] = mapped_reason.loc[clean_idx]

    # Eligibility & 30-day cohort maturity (separate from daily return activity)
    cleaned["is_eligible_delivered"] = cleaned["delivery_status"] == "Delivered"
    deliv_ts = parsed_dates["delivered_date"].loc[clean_idx]
    mature_cutoff = as_of_date - pd.Timedelta(days=window_days)

    maturity = pd.Series("Not Applicable", index=cleaned.index, dtype="object")
    elig_mask = cleaned["is_eligible_delivered"]
    maturity.loc[elig_mask & (deliv_ts <= mature_cutoff)] = "Mature"
    maturity.loc[elig_mask & (deliv_ts > mature_cutoff)] = "Immature"
    cleaned["cohort_maturity_status"] = maturity

    cleaned = cleaned[CLEANED_COLUMNS].reset_index(drop=True)

    audit.records_corrected = int(corrected_row_mask.loc[clean_idx].sum())
    audit.records_quarantined = len(quarantined_df)
    audit.records_excluded = len(quarantined_df)
    audit.final_usable_records = len(cleaned)
    audit.validation_checks = validate_cleaned_dataset(cleaned, as_of_date=as_of_date, window_days=window_days)

    return cleaned, quarantined_df, audit


def validate_cleaned_dataset(
    cleaned: pd.DataFrame,
    as_of_date: pd.Timestamp = DATA_AS_OF_DATE,
    window_days: int = OBSERVATION_WINDOW_DAYS,
) -> list[tuple[str, bool, str]]:
    """Run final Phase 03 quality checks on the cleaned dataset."""
    checks: list[tuple[str, bool, str]] = []

    def add(label: str, ok: bool, detail: str) -> None:
        checks.append((label, ok, detail))

    add("Required cleaned columns present", list(cleaned.columns) == CLEANED_COLUMNS, f"columns={len(cleaned.columns)}")
    dup_ids = int(cleaned["order_item_id"].duplicated().sum())
    add("Unique order_item_id", dup_ids == 0, f"duplicates={dup_ids}")

    od = pd.to_datetime(cleaned["order_date"])
    sd = pd.to_datetime(cleaned["shipped_date"])
    dd = pd.to_datetime(cleaned["delivered_date"])
    rid = pd.to_datetime(cleaned["return_initiated_date"])
    rcd = pd.to_datetime(cleaned["return_completed_date"])
    bad_dates = (
        int((sd.notna() & (sd < od)).sum())
        + int((dd.notna() & (sd.isna() | (dd < sd))).sum())
        + int((rid.notna() & (dd.isna() | (rid < dd))).sum())
        + int((rcd.notna() & (rid.isna() | (rcd < rid))).sum())
        + int((cleaned["delivery_status"].eq("Cancelled") & (sd.notna() | dd.notna())).sum())
        + int((cleaned["delivery_status"].eq("RTO") & (sd.isna() | dd.notna())).sum())
    )
    add("Valid conditional date sequences", bad_dates == 0, f"violations={bad_dates}")

    bad_fin = (
        int((cleaned["item_value"] <= 0).sum())
        + int((cleaned["discount"] < 0).sum())
        + int((cleaned["discount"] >= cleaned["item_value"]).sum())
    )
    add("Valid transaction values", bad_fin == 0, f"violations={bad_fin}")

    bad_qty = int((cleaned["quantity"] != 1).sum())
    add("MVP quantity strictly 1", bad_qty == 0, f"non_unit_rows={bad_qty}")

    bad_elig = int((cleaned["is_eligible_delivered"] != cleaned["delivery_status"].eq("Delivered")).sum())
    add("Eligible delivered flag excludes Cancelled and RTO", bad_elig == 0, f"violations={bad_elig}")

    ret_done = cleaned["return_status"] == "Returned"
    ret_open = cleaned["return_status"] == "Return Initiated"
    non_ret = cleaned["return_status"].isin(["Not Returned", "Not Applicable"])
    bad_ret = (
        int((ret_done & (rid.isna() | rcd.isna())).sum())
        + int((ret_open & (rid.isna() | rcd.notna())).sum())
        + int((non_ret & (rid.notna() | rcd.notna() | cleaned["return_reason"].notna() | cleaned["return_reason_original"].notna() | cleaned["return_subreason"].notna())).sum())
    )
    add("Valid return-status and null-reason separation", bad_ret == 0, f"violations={bad_ret}")

    std_present = set(cleaned["return_reason"].dropna().unique())
    expected_std = set(STANDARD_RETURN_REASONS)
    add(
        "All 6 standardised return reasons valid and represented",
        std_present == expected_std,
        f"present={sorted(std_present)}",
    )

    cutoff = as_of_date - pd.Timedelta(days=window_days)
    elig = cleaned["is_eligible_delivered"]
    bad_mat = (
        int((elig & (dd <= cutoff) & (cleaned["cohort_maturity_status"] != "Mature")).sum())
        + int((elig & (dd > cutoff) & (cleaned["cohort_maturity_status"] != "Immature")).sum())
        + int((~elig & (cleaned["cohort_maturity_status"] != "Not Applicable")).sum())
    )
    add(
        "Accurate 30-day cohort maturity classification",
        bad_mat == 0,
        f"cutoff={cutoff.date()}, mature={int((cleaned['cohort_maturity_status']=='Mature').sum())}, immature={int((cleaned['cohort_maturity_status']=='Immature').sum())}",
    )

    return checks


def build_cleaned_data_dictionary(cleaned: pd.DataFrame) -> pd.DataFrame:
    """Update data/reference/data_dictionary.csv to match every column in cleaned_orders.csv."""
    sample_ret = cleaned.loc[cleaned["return_status"] == "Returned"].iloc[0]
    sample_first = cleaned.iloc[0]

    def ex(col: str, prefer_ret: bool = False) -> str:
        val = sample_ret[col] if prefer_ret else sample_first[col]
        if pd.isna(val):
            return str(sample_ret[col]) if pd.notna(sample_ret[col]) else ""
        return str(val)

    entries = [
        ("order_id", "string", "Unique identifier for a customer order (may contain multiple order items).", ex("order_id")),
        ("order_item_id", "string", "Unique primary identifier for each individual order line item.", ex("order_item_id")),
        ("order_date", "date (YYYY-MM-DD)", "Date when the order was placed.", ex("order_date")),
        ("shipped_date", "date (YYYY-MM-DD, nullable)", "Date when the item shipped; blank for pre-shipment cancellations.", ex("shipped_date", True)),
        ("delivered_date", "date (YYYY-MM-DD, nullable)", "Date when the item was delivered; blank for Cancelled and RTO items.", ex("delivered_date", True)),
        ("return_initiated_date", "date (YYYY-MM-DD, nullable)", "Date when the customer initiated a return; blank if not returned.", ex("return_initiated_date", True)),
        ("return_completed_date", "date (YYYY-MM-DD, nullable)", "Date when the return completed and closed; blank for Return Initiated or non-returned items.", ex("return_completed_date", True)),
        ("brand", "string", "Synthetic, fictional brand name (not real Myntra brands).", ex("brand")),
        ("business_type", "string", "Commercial sourcing model (Private Label, Marketplace, Licensed Brand, Wholesale / Retail).", ex("business_type")),
        ("category", "string", "Top-level product category.", ex("category")),
        ("subcategory", "string", "Product subcategory within the top-level category.", ex("subcategory")),
        ("style_id", "string", "Product style identifier shared across SKU variants.", ex("style_id")),
        ("sku", "string", "Stock keeping unit identifier representing a style and variant.", ex("sku")),
        ("size", "string", "Product size code (apparel, footwear UK sizing, kids age band, or One Size/Free Size).", ex("size")),
        ("customer_id", "string", "Anonymised synthetic customer identifier (CUST-XXXXX); contains no PII.", ex("customer_id")),
        ("customer_cohort", "string", "Customer lifecycle segment (New or Repeat).", ex("customer_cohort")),
        ("customer_return_band", "string", "Synthetic historical return-propensity tier (Low, Medium, High).", ex("customer_return_band")),
        ("city", "string", "Indian delivery city (12 synthetic-distribution cities).", ex("city")),
        ("pincode", "string", "6-digit delivery postal code corresponding to the city.", ex("pincode")),
        ("payment_mode", "string", "Payment method used for the order (Prepaid or COD).", ex("payment_mode")),
        ("warehouse_id", "string", "Fulfillment warehouse identifier handling the order item.", ex("warehouse_id")),
        ("item_value", "float (INR)", "Gross line-item transaction value before discount (unit price x quantity; quantity=1 for MVP).", ex("item_value")),
        ("discount", "float (INR)", "Discount amount applied to the line item (0 <= discount < item_value).", ex("discount")),
        ("delivery_status", "string", "Fulfillment outcome (Delivered, Cancelled, or RTO).", ex("delivery_status", True)),
        ("return_status", "string", "Return lifecycle status (Returned, Return Initiated, Not Returned, or Not Applicable). Keeps completed and initiated returns separate.", ex("return_status", True)),
        ("return_reason", "string (nullable)", "Standardised 6-category return reason (Size/Fit, Product Quality, Image Mismatch, Wrong Product Delivered, Damaged Product, Other); blank for non-returned items.", ex("return_reason", True)),
        ("return_reason_original", "string (nullable)", "Original unmapped return reason preserved from data/raw/orders.csv; blank for non-returned items.", ex("return_reason_original", True)),
        ("return_subreason", "string (nullable)", "Specific detailed explanation beneath return_reason_original; blank for non-returned items.", ex("return_subreason", True)),
        ("quantity", "integer", "Number of units ordered for this line item (strictly 1 for MVP single-unit grain).", ex("quantity")),
        ("is_eligible_delivered", "boolean", "True only when delivery_status is Delivered (excludes Cancelled and RTO from delivered eligibility).", ex("is_eligible_delivered", True)),
        ("cohort_maturity_status", "string", "30-day return observation maturity relative to DATA_AS_OF_DATE (2026-12-30): Mature, Immature, or Not Applicable for non-delivered items.", ex("cohort_maturity_status", True)),
    ]
    return pd.DataFrame(entries, columns=["column_name", "data_type", "description", "example_value"])


def _md_counts_table(series: pd.Series, col_name: str) -> str:
    vc = series.value_counts(dropna=False)
    lines = [f"| {col_name} | Count | Share (%) |", "| --- | ---: | ---: |"]
    total = len(series)
    for key, cnt in vc.items():
        lbl = "(null / blank)" if pd.isna(key) else str(key)
        lines.append(f"| {lbl} | {int(cnt):,} | {cnt / total * 100:.2f}% |")
    return "\n".join(lines)


def write_data_quality_report(
    raw_df: pd.DataFrame,
    cleaned: pd.DataFrame,
    quarantined: pd.DataFrame,
    audit: CleaningAudit,
    raw_sha_after: str,
) -> None:
    """Write reports/data_quality_report.md covering Sections A through G."""
    missing_rows = ["| Column | Missing Count | Note |", "| --- | ---: | --- |"]
    conditional_notes = {
        "shipped_date": "Legitimate null for pre-shipment `Cancelled` orders",
        "delivered_date": "Legitimate null for `Cancelled` and `RTO` orders",
        "return_initiated_date": "Legitimate null for non-returned / non-delivered items",
        "return_completed_date": "Legitimate null for `Return Initiated`, non-returned, and non-delivered items",
        "return_reason": "Legitimate null for non-returned / non-delivered items",
        "return_subreason": "Legitimate null for non-returned / non-delivered items",
    }
    if audit.missing_before:
        for col, cnt in audit.missing_before.items():
            note = conditional_notes.get(col, "Mandatory field — check quarantine")
            missing_rows.append(f"| `{col}` | {cnt:,} | {note} |")
    else:
        missing_rows.append("| (none) | 0 | No missing values detected |")
    missing_md = "\n".join(missing_rows)

    rel_rows = ["| Relationship | Conflicting Keys |", "| --- | ---: |"]
    for rel, cnt in audit.relationship_summary.items():
        rel_rows.append(f"| `{rel}` | {cnt} |")
    rel_md = "\n".join(rel_rows)

    map_rows = ["| Source (`return_reason_original`) | Standardised (`return_reason`) | Count |", "| --- | --- | ---: |"]
    ret_only = cleaned[cleaned["return_reason_original"].notna()]
    for orig_val, std_val in RETURN_REASON_MAP.items():
        cnt = int((ret_only["return_reason_original"] == orig_val).sum())
        map_rows.append(f"| `{orig_val}` | `{std_val}` | {cnt:,} |")
    map_md = "\n".join(map_rows)

    cutoff = DATA_AS_OF_DATE - pd.Timedelta(days=OBSERVATION_WINDOW_DAYS)
    deliv_only = cleaned[cleaned["is_eligible_delivered"]]
    n_mature = int((deliv_only["cohort_maturity_status"] == "Mature").sum())
    n_immature = int((deliv_only["cohort_maturity_status"] == "Immature").sum())
    n_na_mat = int((~cleaned["is_eligible_delivered"]).sum())

    val_lines = ["| # | Validation Check | Result | Details |", "| --- | --- | --- | --- |"]
    for idx, (label, ok, detail) in enumerate(audit.validation_checks, start=1):
        val_lines.append(f"| {idx} | {label} | {'PASS' if ok else 'FAIL'} | `{detail}` |")
    # Extra report-level immutability check
    raw_unchanged = audit.raw_sha256 == raw_sha_after
    val_lines.append(
        f"| {len(audit.validation_checks) + 1} | Raw dataset unchanged during cleaning | "
        f"{'PASS' if raw_unchanged else 'FAIL'} | `sha256={raw_sha_after[:16]}...` |"
    )
    val_md = "\n".join(val_lines)

    unmapped_text = (
        "None (`0` unmapped values)."
        if not audit.unmapped_return_reasons
        else ", ".join(f"`{v}`" for v in audit.unmapped_return_reasons)
    )

    report = f"""# Returns Radar — Data Quality Report

**Phase:** 03 — Data Cleaning and Preprocessing  
**Pipeline Script:** `src/clean_data.py`  
**Raw Input (read-only):** `data/raw/orders.csv` (SHA-256: `{audit.raw_sha256}`)  
**Cleaned Output:** `data/processed/cleaned_orders.csv`  
**Quarantined Output:** `data/processed/quarantined_records.csv`  
**Data Dictionary:** `data/reference/data_dictionary.csv`

> **Phase 03 Pre-Cleaning Inspection Note:** Before cleaning, Phase 02 outputs (`SHA-256: {PRIOR_PHASE02_SHA256}`) were independently audited and two spec discrepancies were identified: (1) `quantity` took values `{{1, 2, 3}}` (`1,021` non-unit rows) instead of the MVP rule `quantity = 1`, and (2) `Wrong Product Delivered` and `Damaged Product` were nested as subreasons rather than top-level `return_reason` values. Per Phase 03 instructions, `src/generate_data.py` was minimally updated, Phase 02 outputs were regenerated and re-validated (16/16 checks PASS), and the resulting `data/raw/orders.csv` snapshot above was frozen read-only before running `src/clean_data.py`.

---

## A. Dataset Overview

| Metric | Value |
| --- | ---: |
| Original record count | {audit.raw_row_count:,} |
| Unique orders (`order_id`) | {int(cleaned['order_id'].nunique()):,} |
| Unique order items (`order_item_id`) | {int(cleaned['order_item_id'].nunique()):,} |
| Order date range (`order_date`) | `{cleaned['order_date'].min()}` to `{cleaned['order_date'].max()}` |
| Delivered date range (`delivered_date`) | `{deliv_only['delivered_date'].min()}` to `{deliv_only['delivered_date'].max()}` |
| Latest `return_completed_date` | `{cleaned['return_completed_date'].dropna().max()}` |
| Number of brands | {int(cleaned['brand'].nunique())} |
| Number of SKUs | {int(cleaned['sku'].nunique())} |
| Total columns (cleaned dataset) | {len(cleaned.columns)} |

---

## B. Data Quality Inspection

| Check Category | Finding |
| --- | ---: |
| Exact duplicate rows | {audit.exact_duplicate_rows} |
| Duplicate `order_item_id` (extra occurrences) | {audit.duplicate_order_item_ids} |
| Conflicting records sharing `order_item_id` | {audit.conflicting_order_item_ids} |
| Rows missing mandatory fields | {audit.missing_mandatory_rows} |
| Invalid / out-of-order / future dates | {audit.invalid_date_rows} |
| Invalid financial values (incl. non-unit quantity) | {audit.invalid_financial_rows} |
| Rows with `quantity != 1` (MVP check) | {audit.invalid_quantity_rows} |
| Invalid delivery/return status or field pairing | {audit.invalid_status_rows} |
| Relationship inconsistency rows | {audit.relationship_inconsistency_rows} |
| Whitespace-trimmed cells | {audit.whitespace_trimmed_cells} |

### Missing Values (Raw Snapshot)

{missing_md}

### Relationship Consistency Checks

{rel_md}

---

## C. Cleaning Summary

| Metric | Count |
| --- | ---: |
| Records read from `data/raw/orders.csv` | {audit.raw_row_count:,} |
| Records corrected (e.g., whitespace trimming) | {audit.records_corrected:,} |
| Records excluded | {audit.records_excluded:,} |
| Records quarantined (`data/processed/quarantined_records.csv`) | {audit.records_quarantined:,} |
| Final usable records (`data/processed/cleaned_orders.csv`) | {audit.final_usable_records:,} |

*(No records were silently dropped. Quarantined CSV preserves the full header including `exclusion_reason`.)*

---

## D. Return Data Validation

| Classification | Count | Notes |
| --- | ---: | --- |
| Eligible delivered items (`is_eligible_delivered = True`) | {int(cleaned['is_eligible_delivered'].sum()):,} | Excludes `Cancelled` and `RTO` |
| Completed returns (`return_status = Returned`) | {int((cleaned['return_status'] == 'Returned').sum()):,} | Has both `return_initiated_date` and `return_completed_date` |
| Return-initiated items (`return_status = Return Initiated`) | {int((cleaned['return_status'] == 'Return Initiated').sum()):,} | Open; kept separate from completed returns |
| Non-returned delivered items (`return_status = Not Returned`) | {int((cleaned['return_status'] == 'Not Returned').sum()):,} | No return dates or reasons |
| Cancelled items (`delivery_status = Cancelled`) | {int((cleaned['delivery_status'] == 'Cancelled').sum()):,} | Pre-shipment; `return_status = Not Applicable` |
| RTO items (`delivery_status = RTO`) | {int((cleaned['delivery_status'] == 'RTO').sum()):,} | Shipped, not delivered; `return_status = Not Applicable` |

---

## E. Standardised Return Reasons

### Category Distribution (All Cleaned Records)

{_md_counts_table(cleaned['return_reason'], 'return_reason')}

### Transparent Mapping Table

{map_md}

**Unmapped values:** {unmapped_text}

*(Original values are preserved in `return_reason_original`; detailed explanations remain in `return_subreason`.)*

---

## F. Observation Window & Cohort Maturity

| Parameter | Value |
| --- | --- |
| Fixed `DATA_AS_OF_DATE` | `{DATA_AS_OF_DATE.date()}` |
| Return observation window | `{OBSERVATION_WINDOW_DAYS}` days |
| Mature cohort rule | `delivered_date + 30 days <= {DATA_AS_OF_DATE.date()}` (i.e., `delivered_date <= {cutoff.date()}`) |
| Rationale | Uses the fixed project snapshot date (`2026-12-30`), **not** `max(return_completed_date)` (`{cleaned['return_completed_date'].dropna().max()}`), so recent late-November/early-December deliveries whose 30-day window has not closed are properly flagged `Immature`. |

| `cohort_maturity_status` | Count | Scope |
| --- | ---: | --- |
| `Mature` | {n_mature:,} | Eligible delivered items (`delivered_date <= {cutoff.date()}`) |
| `Immature` | {n_immature:,} | Eligible delivered items (`delivered_date > {cutoff.date()}`) — exclude from mature cohort calculations |
| `Not Applicable` | {n_na_mat:,} | Non-delivered (`Cancelled` and `RTO`) records |

*(Formal return-rate KPI calculations, baselines, and anomaly detection are deferred to subsequent phases.)*

---

## G. Final Validation Results

{val_md}
"""
    REPORT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUTPUT.write_text(report, encoding="utf-8")


def main() -> None:
    if not RAW_INPUT.exists():
        raise FileNotFoundError(f"Raw dataset not found: {RAW_INPUT}")

    raw_sha_before = sha256_file(RAW_INPUT)
    raw_df = pd.read_csv(RAW_INPUT, dtype={"pincode": str}, keep_default_na=True)
    cleaned, quarantined, audit = clean_dataframe(raw_df, as_of_date=DATA_AS_OF_DATE, window_days=OBSERVATION_WINDOW_DAYS)
    audit.raw_sha256 = raw_sha_before

    CLEANED_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(CLEANED_OUTPUT, index=False, encoding="utf-8")
    quarantined.to_csv(QUARANTINED_OUTPUT, index=False, encoding="utf-8")

    dict_df = build_cleaned_data_dictionary(cleaned)
    dict_df.to_csv(DICTIONARY_OUTPUT, index=False, encoding="utf-8")

    raw_sha_after = sha256_file(RAW_INPUT)
    if raw_sha_after != raw_sha_before:
        raise RuntimeError("Raw dataset checksum changed during cleaning!")

    write_data_quality_report(raw_df, cleaned, quarantined, audit, raw_sha_after)

    failed = [c for c in audit.validation_checks if not c[1]]
    print(f"Cleaned {audit.final_usable_records:,}/{audit.raw_row_count:,} records -> {CLEANED_OUTPUT}")
    print(f"Quarantined {audit.records_quarantined:,} records -> {QUARANTINED_OUTPUT}")
    print(f"Updated data dictionary ({len(dict_df)} columns) -> {DICTIONARY_OUTPUT}")
    print(f"Data quality report -> {REPORT_OUTPUT}")
    print(f"Raw orders.csv SHA-256 unchanged: {raw_sha_after}")
    if failed:
        raise ValueError(f"Final validation failures: {failed}")
    print(f"All {len(audit.validation_checks) + 1} validation checks PASSED.")


if __name__ == "__main__":
    main()
