"""Command-line entry point for the customer data cleaner."""

from pathlib import Path
import sys

from src.customer_cleaner.cleaner import (
    clean_cities,
    clean_emails,
    clean_phone_numbers,
)
from src.customer_cleaner.duplicates import find_duplicates
from src.customer_cleaner.loader import load_customers, save_customers
from src.customer_cleaner.reporter import (
    count_customers,
    generate_cleaning_report,
    inspect_customers,
)
from src.customer_cleaner.validator import validate_emails, validate_phones


def run_pipeline(input_path=None, output_path=None, report_path=None):
    """Run the full cleaning pipeline and return its final DataFrame."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    project_dir = Path(__file__).resolve().parent
    input_path = Path(input_path) if input_path else (
        project_dir / "data" / "raw" / "customers.csv"
    )
    output_path = Path(output_path) if output_path else (
        project_dir / "data" / "processed" / "cleaned_customers.csv"
    )
    report_path = Path(report_path) if report_path else (
        project_dir / "reports" / "cleaning_report.txt"
    )

    original = load_customers(input_path)
    inspect_customers(original)
    duplicates = find_duplicates(original)

    cleaned = validate_emails(original)
    cleaned = validate_phones(cleaned)
    cleaned = clean_emails(cleaned)
    cleaned = clean_cities(cleaned)
    cleaned = clean_phone_numbers(cleaned)

    save_customers(cleaned, output_path)
    generate_cleaning_report(original, cleaned, len(duplicates), report_path)
    return cleaned


def main():
    project_dir = Path(__file__).resolve().parent
    cleaned = run_pipeline()
    print(f"Duplicate records detected: {len(find_duplicates(cleaned))}")
    print("Records deleted: 0")
    print(f"Final records: {count_customers(cleaned)}")
    cleaned_path = project_dir / "data" / "processed" / "cleaned_customers.csv"
    print(f"Cleaned dataset: {cleaned_path}")
    print(f"Cleaning report: {project_dir / 'reports' / 'cleaning_report.txt'}")


if __name__ == "__main__":
    main()