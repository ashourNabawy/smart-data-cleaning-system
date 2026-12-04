"""Run uploaded records through the existing customer cleaning engine."""

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import uuid

import pandas as pd

from src.customer_cleaner.cleaner import (
    clean_cities,
    clean_emails,
    clean_phone_numbers,
)
from src.customer_cleaner.duplicates import find_duplicates
from src.customer_cleaner.loader import load_customers, serialize_customers_csv
from src.customer_cleaner.reporter import build_cleaning_report, cleaning_statistics
from src.customer_cleaner.validator import validate_emails, validate_phones

from .upload import UploadValidationError


@dataclass(frozen=True)
class ProcessingResult:
    processing_id: str
    filename: str
    created_at: str
    statistics: dict
    preview_columns: list
    preview_rows: list
    cleaned_csv: bytes
    report_text: str


def process_upload(upload):
    """Validate and clean an upload without storing the original file."""
    try:
        original = load_customers(BytesIO(upload.content))
    except pd.errors.ParserError as error:
        raise UploadValidationError(
            "The CSV content is malformed or has inconsistent rows."
        ) from error
    except ValueError as error:
        message = str(error)
        if message.startswith("CSV is missing required columns:"):
            raise UploadValidationError(message) from error
        if message.startswith("CSV file is empty:"):
            raise UploadValidationError("The uploaded CSV file is empty.") from error
        raise UploadValidationError("The CSV structure could not be read.") from error

    duplicates = find_duplicates(original)
    cleaned = validate_emails(original)
    cleaned = validate_phones(cleaned)
    cleaned = clean_emails(cleaned)
    cleaned = clean_cities(cleaned)
    cleaned = clean_phone_numbers(cleaned)

    statistics = cleaning_statistics(original, cleaned, len(duplicates))
    report_text = build_cleaning_report(original, cleaned, len(duplicates))
    preview = cleaned.head(25).fillna("")
    return ProcessingResult(
        processing_id=uuid.uuid4().hex,
        filename=upload.filename,
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        statistics=statistics,
        preview_columns=list(preview.columns),
        preview_rows=preview.to_dict(orient="records"),
        cleaned_csv=serialize_customers_csv(cleaned),
        report_text=report_text,
    )
