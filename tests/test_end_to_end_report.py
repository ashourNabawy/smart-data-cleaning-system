"""End-to-end consistency checks for the uploaded 12-record CSV."""

from io import BytesIO
from pathlib import Path
import re

import pandas as pd

from src.customer_cleaner.loader import load_customers
from web.processing import process_upload
from web.upload import ValidatedUpload


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_customers.csv"

EXPECTED_COUNTS = {
    "Original total records": 12,
    "Final total records": 12,
    "Duplicate records detected": 1,
    "Records deleted": 0,
    "Missing email count": 1,
    "Invalid email count": 2,
    "Missing phone count": 1,
    "Invalid phone count": 1,
    "Normalized emails": 1,
    "Normalized phone numbers": 10,
    "Normalized city names": 4,
}

EXPECTED_MISSING_BY_COLUMN = {
    "name": 0,
    "email": 1,
    "phone": 1,
    "city": 1,
    "email_validation": 0,
    "phone_validation": 0,
}


def _parse_report(report_text):
    counts = {}
    missing_by_column = {}
    reading_missing_values = False

    for line in report_text.splitlines():
        if line == "Final missing values by column:":
            reading_missing_values = True
            continue

        match = re.fullmatch(r"\s*([^:]+):\s*(\d+)\s*", line)
        if not match:
            continue

        label, value = match.groups()
        if reading_missing_values:
            missing_by_column[label] = int(value)
        else:
            counts[label] = int(value)

    return counts, missing_by_column


def test_12_record_csv_matches_cleaned_output_and_report():
    original_bytes = FIXTURE_PATH.read_bytes()
    original = load_customers(BytesIO(original_bytes))
    result = process_upload(
        ValidatedUpload(
            filename=FIXTURE_PATH.name,
            content=original_bytes,
        )
    )
    final = pd.read_csv(
        BytesIO(result.cleaned_csv),
        dtype=str,
        keep_default_na=False,
    )

    normalized_emails = original["email"].astype(str).ne(final["email"])
    changed_phones = original["phone"].astype(str).ne(final["phone"])
    changed_cities = original["city"].astype(str).ne(final["city"])
    email_keys = original["email"].fillna("").astype(str).str.strip().str.lower()
    duplicate_rows = email_keys.ne("") & email_keys.duplicated(keep="first")
    missing_by_column = {
        column: int(
            final[column].isna().sum()
            + final[column].astype(str).str.strip().eq("").sum()
        )
        for column in final.columns
    }

    recalculated_counts = {
        "Original total records": len(original),
        "Final total records": len(final),
        "Duplicate records detected": int(duplicate_rows.sum()),
        "Records deleted": len(original) - len(final),
        "Missing email count": int(final["email_validation"].eq("Missing").sum()),
        "Invalid email count": int(final["email_validation"].eq("Invalid").sum()),
        "Missing phone count": int(final["phone_validation"].eq("Missing").sum()),
        "Invalid phone count": int(final["phone_validation"].eq("Invalid").sum()),
        "Normalized emails": int(normalized_emails.sum()),
        "Normalized phone numbers": int(
            (
                changed_phones
                & final["phone_validation"].eq("Valid")
            ).sum()
        ),
        "Normalized city names": int(changed_cities.sum()),
    }
    report_counts, report_missing_by_column = _parse_report(result.report_text)

    assert len(original) == 12
    assert len(final) == len(original)
    assert recalculated_counts == EXPECTED_COUNTS
    assert report_counts == recalculated_counts
    assert missing_by_column == EXPECTED_MISSING_BY_COLUMN
    assert report_missing_by_column == missing_by_column
    assert int(duplicate_rows.sum()) == 1
    assert int(final["email"].duplicated(keep="first").sum()) == 1
    assert original_bytes == FIXTURE_PATH.read_bytes()
