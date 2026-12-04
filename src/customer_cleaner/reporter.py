"""Presentation helpers for cleaning reports."""

from pathlib import Path


def display_customers(customers):
    print(customers.to_string(index=False))


def count_customers(customers):
    return len(customers)


def _missing_value_counts(customers):
    """Count null, empty, and whitespace-only values in each column."""
    return {
        column: int(
            customers[column].isna().sum()
            + customers[column].astype(str).str.strip().eq("").sum()
        )
        for column in customers.columns
    }


def inspect_customers(customers):
    """Print a concise summary of the original dataset."""
    print(f"Original records: {count_customers(customers)}")
    print(f"Columns: {', '.join(str(column) for column in customers.columns)}")
    print("Original missing values by column:")
    for column, count in _missing_value_counts(customers).items():
        print(f"  {column}: {count}")


def _changed_value_count(original, cleaned, column, valid_status_column=None):
    original_values = original[column].astype("string").fillna("")
    cleaned_values = cleaned[column].astype("string").fillna("")
    changed = original_values.ne(cleaned_values)
    if valid_status_column and valid_status_column in cleaned.columns:
        changed &= cleaned[valid_status_column].eq("Valid")
    return int(changed.sum())


def cleaning_statistics(original, cleaned, duplicate_count):
    """Return calculated counts shared by reports and web results."""
    missing_counts = _missing_value_counts(cleaned)
    deleted_records = max(count_customers(original) - count_customers(cleaned), 0)
    normalized_emails = _changed_value_count(original, cleaned, "email")
    normalized_phones = _changed_value_count(
        original, cleaned, "phone", "phone_validation"
    )
    normalized_cities = _changed_value_count(original, cleaned, "city")
    missing_emails = int(cleaned["email_validation"].eq("Missing").sum())
    invalid_emails = int(cleaned["email_validation"].eq("Invalid").sum())
    missing_phones = int(cleaned["phone_validation"].eq("Missing").sum())
    invalid_phones = int(cleaned["phone_validation"].eq("Invalid").sum())

    return {
        "original_total_records": count_customers(original),
        "final_total_records": count_customers(cleaned),
        "duplicate_count": duplicate_count,
        "deleted_records": deleted_records,
        "missing_emails": missing_emails,
        "invalid_emails": invalid_emails,
        "missing_phones": missing_phones,
        "invalid_phones": invalid_phones,
        "normalized_emails": normalized_emails,
        "normalized_phones": normalized_phones,
        "normalized_cities": normalized_cities,
        "missing_by_column": missing_counts,
    }


def build_cleaning_report(original, cleaned, duplicate_count, source_format="CSV"):
    """Format calculated cleaning statistics as report text."""
    statistics = cleaning_statistics(original, cleaned, duplicate_count)
    lines = [
        "Customer Data Cleaning Report",
        "============================",
        f"Source file format: {source_format.upper()}",
        f"Original total records: {statistics['original_total_records']}",
        f"Final total records: {statistics['final_total_records']}",
        f"Duplicate records detected: {statistics['duplicate_count']}",
        f"Records deleted: {statistics['deleted_records']}",
        f"Missing email count: {statistics['missing_emails']}",
        f"Invalid email count: {statistics['invalid_emails']}",
        f"Missing phone count: {statistics['missing_phones']}",
        f"Invalid phone count: {statistics['invalid_phones']}",
        f"Normalized emails: {statistics['normalized_emails']}",
        f"Normalized phone numbers: {statistics['normalized_phones']}",
        f"Normalized city names: {statistics['normalized_cities']}",
        "Final missing values by column:",
    ]
    lines.extend(
        f"  {column}: {count}"
        for column, count in statistics["missing_by_column"].items()
    )
    return "\n".join(lines) + "\n"


def generate_cleaning_report(
    original,
    cleaned,
    duplicate_count,
    file_path,
    source_format="CSV",
):
    """Write a calculated UTF-8 cleaning report to a file."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        build_cleaning_report(
            original,
            cleaned,
            duplicate_count,
            source_format=source_format,
        ),
        encoding="utf-8",
    )