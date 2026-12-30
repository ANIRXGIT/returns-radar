"""Automated pytest suite for Phase 03 data cleaning pipeline (src/clean_data.py)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import clean_data as cd  # noqa: E402


@pytest.fixture(scope="module")
def raw_df() -> pd.DataFrame:
    return pd.read_csv(cd.RAW_INPUT, dtype={"pincode": str})


@pytest.fixture(scope="module")
def cleaned_df() -> pd.DataFrame:
    return pd.read_csv(cd.CLEANED_OUTPUT, dtype={"pincode": str})


@pytest.fixture(scope="module")
def quarantined_df() -> pd.DataFrame:
    return pd.read_csv(cd.QUARANTINED_OUTPUT, dtype={"pincode": str})


def test_unique_order_item_id(cleaned_df: pd.DataFrame) -> None:
    assert cleaned_df["order_item_id"].notna().all()
    assert cleaned_df["order_item_id"].duplicated().sum() == 0


def test_required_columns_and_dictionary_alignment(cleaned_df: pd.DataFrame) -> None:
    assert list(cleaned_df.columns) == cd.CLEANED_COLUMNS
    data_dict = pd.read_csv(cd.DICTIONARY_OUTPUT)
    assert list(data_dict["column_name"]) == cd.CLEANED_COLUMNS
    assert data_dict.isna().sum().sum() == 0


def test_valid_date_relationships(cleaned_df: pd.DataFrame) -> None:
    od = pd.to_datetime(cleaned_df["order_date"])
    sd = pd.to_datetime(cleaned_df["shipped_date"])
    dd = pd.to_datetime(cleaned_df["delivered_date"])
    rid = pd.to_datetime(cleaned_df["return_initiated_date"])
    rcd = pd.to_datetime(cleaned_df["return_completed_date"])

    assert (sd.dropna() >= od.loc[sd.notna()]).all()
    assert dd.notna().eq(sd.notna() & dd.notna()).all()
    assert (dd.dropna() >= sd.loc[dd.notna()]).all()
    assert (rid.dropna() >= dd.loc[rid.notna()]).all()
    assert (rcd.dropna() >= rid.loc[rcd.notna()]).all()
    assert (od <= cd.DATA_AS_OF_DATE).all()


def test_valid_transaction_values(cleaned_df: pd.DataFrame) -> None:
    assert (cleaned_df["item_value"] > 0).all()
    assert (cleaned_df["discount"] >= 0).all()
    assert (cleaned_df["discount"] < cleaned_df["item_value"]).all()


def test_quantity_consistency_mvp(cleaned_df: pd.DataFrame) -> None:
    assert (cleaned_df["quantity"] == 1).all()


def test_correct_delivery_status_handling(cleaned_df: pd.DataFrame) -> None:
    assert set(cleaned_df["delivery_status"].unique()) == {"Delivered", "Cancelled", "RTO"}
    cancelled = cleaned_df[cleaned_df["delivery_status"] == "Cancelled"]
    rto = cleaned_df[cleaned_df["delivery_status"] == "RTO"]
    delivered = cleaned_df[cleaned_df["delivery_status"] == "Delivered"]

    assert cancelled["shipped_date"].isna().all()
    assert cancelled["delivered_date"].isna().all()
    assert (~cancelled["is_eligible_delivered"]).all()

    assert rto["shipped_date"].notna().all()
    assert rto["delivered_date"].isna().all()
    assert (~rto["is_eligible_delivered"]).all()

    assert delivered["shipped_date"].notna().all()
    assert delivered["delivered_date"].notna().all()
    assert delivered["is_eligible_delivered"].all()


def test_correct_return_status_handling(cleaned_df: pd.DataFrame) -> None:
    assert set(cleaned_df["return_status"].unique()) == {
        "Returned",
        "Return Initiated",
        "Not Returned",
        "Not Applicable",
    }
    ret_done = cleaned_df[cleaned_df["return_status"] == "Returned"]
    ret_open = cleaned_df[cleaned_df["return_status"] == "Return Initiated"]
    non_deliv = cleaned_df[cleaned_df["delivery_status"].isin(["Cancelled", "RTO"])]

    assert ret_done["return_initiated_date"].notna().all()
    assert ret_done["return_completed_date"].notna().all()
    assert ret_open["return_initiated_date"].notna().all()
    assert ret_open["return_completed_date"].isna().all()
    assert (non_deliv["return_status"] == "Not Applicable").all()


def test_standardised_return_reasons(cleaned_df: pd.DataFrame) -> None:
    present = set(cleaned_df["return_reason"].dropna().unique())
    assert present == set(cd.STANDARD_RETURN_REASONS)
    # Original values preserved and transparently mapped
    ret_rows = cleaned_df[cleaned_df["return_reason"].notna()]
    assert ret_rows["return_reason_original"].notna().all()
    assert ret_rows["return_subreason"].notna().all()
    mapped_check = ret_rows["return_reason_original"].map(cd.RETURN_REASON_MAP)
    assert (mapped_check == ret_rows["return_reason"]).all()


def test_no_return_reasons_for_non_returned_items(cleaned_df: pd.DataFrame) -> None:
    non_ret = cleaned_df[cleaned_df["return_status"].isin(["Not Returned", "Not Applicable"])]
    assert non_ret["return_reason"].isna().all()
    assert non_ret["return_reason_original"].isna().all()
    assert non_ret["return_subreason"].isna().all()
    assert non_ret["return_initiated_date"].isna().all()
    assert non_ret["return_completed_date"].isna().all()


def test_correct_maturity_classification(cleaned_df: pd.DataFrame) -> None:
    cutoff = cd.DATA_AS_OF_DATE - pd.Timedelta(days=cd.OBSERVATION_WINDOW_DAYS)
    dd = pd.to_datetime(cleaned_df["delivered_date"])
    elig = cleaned_df["is_eligible_delivered"]

    assert (cleaned_df.loc[elig & (dd <= cutoff), "cohort_maturity_status"] == "Mature").all()
    assert (cleaned_df.loc[elig & (dd > cutoff), "cohort_maturity_status"] == "Immature").all()
    assert (cleaned_df.loc[~elig, "cohort_maturity_status"] == "Not Applicable").all()
    # Both Mature and Immature cohorts exist under fixed DATA_AS_OF_DATE=2026-12-30
    assert (cleaned_df["cohort_maturity_status"] == "Mature").any()
    assert (cleaned_df["cohort_maturity_status"] == "Immature").any()


def test_raw_dataset_unchanged_and_quarantine_schema(
    raw_df: pd.DataFrame,
    cleaned_df: pd.DataFrame,
    quarantined_df: pd.DataFrame,
) -> None:
    assert "exclusion_reason" in quarantined_df.columns
    assert len(cleaned_df) + len(quarantined_df) == len(raw_df)
    # Re-running cleaning on raw_df must not modify raw file checksum
    before = cd.sha256_file(cd.RAW_INPUT)
    cd.clean_dataframe(raw_df)
    after = cd.sha256_file(cd.RAW_INPUT)
    assert before == after


def test_cleaning_reproducibility(raw_df: pd.DataFrame, cleaned_df: pd.DataFrame) -> None:
    re_cleaned, re_quarantined, _ = cd.clean_dataframe(raw_df)
    re_cleaned_roundtrip = re_cleaned.copy()
    # Compare serialized CSV strings to avoid dtype coercion differences from read_csv
    csv_mem_1 = re_cleaned_roundtrip.to_csv(index=False)
    csv_disk = cd.CLEANED_OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert csv_mem_1.replace("\r\n", "\n") == csv_disk
    assert len(re_cleaned) == len(cleaned_df)
    re_cleaned_2, re_quarantined_2, _ = cd.clean_dataframe(raw_df)
    assert re_cleaned.equals(re_cleaned_2)
    assert re_quarantined.equals(re_quarantined_2)


def test_quarantine_catches_invalid_edge_cases(raw_df: pd.DataFrame) -> None:
    """Verify cleaning quarantines bad duplicates, quantity!=1, bad dates, discounts, and unmapped reasons."""
    sample = raw_df.head(5).copy().reset_index(drop=True)
    # Ensure row 0 is valid Delivered Returned for controlled mutation tests
    base_ret = raw_df[raw_df["return_status"] == "Returned"].head(5).copy().reset_index(drop=True)
    base_ret.loc[0, "quantity"] = 2
    base_ret.loc[1, "discount"] = base_ret.loc[1, "item_value"] + 10.0
    base_ret.loc[2, "delivered_date"] = "2026-08-01"
    base_ret.loc[3, "return_reason"] = "Unknown Custom Reason"
    dup = sample.iloc[[0]].copy()
    test_input = pd.concat([base_ret, dup, sample.iloc[[0]]], ignore_index=True)

    _, q_df, _ = cd.clean_dataframe(test_input)
    reasons_text = " | ".join(q_df["exclusion_reason"].tolist())
    assert "quantity_not_equal_to_1_mvp" in reasons_text
    assert "invalid_discount" in reasons_text
    assert "delivered_date_invalid_vs_shipped_date" in reasons_text
    assert "unmapped_return_reason" in reasons_text
    assert "exact_duplicate_row" in reasons_text
