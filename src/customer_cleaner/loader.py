"""Load customer records from CSV files."""

from io import BytesIO
from pathlib import Path
import re
import unicodedata
import zipfile

import pandas as pd
import xlrd

REQUIRED_COLUMNS = {"name", "email", "phone", "city"}
_CSV_FORMULA_PREFIX = re.compile(r"^[\s\x00-\x1f\x7f]*[=+\-@]")
_SAFE_SAUDI_PHONE = re.compile(r"^\+966[0-9]{9}$")
_COLUMN_ALIASES = {
    "name": {"name", "customer name", "full name", "الاسم", "اسم العميل"},
    "email": {
        "email", "e-mail", "email address", "البريد الإلكتروني",
        "البريد الالكتروني", "البريد", "الإيميل", "ايميل",
    },
    "phone": {
        "phone", "mobile", "telephone", "phone number", "رقم الهاتف",
        "الهاتف", "الجوال", "رقم الجوال",
    },
    "city": {"city", "المدينة", "مدينة"},
}
_ALIAS_TO_COLUMN = {
    unicodedata.normalize("NFKC", alias).strip().casefold(): column
    for column, aliases in _COLUMN_ALIASES.items()
    for alias in aliases
}


def protect_csv_formula(value):
    """Return a CSV-safe copy of a scalar by neutralizing formula prefixes."""
    if not isinstance(value, str):
        return value
    if _SAFE_SAUDI_PHONE.fullmatch(value):
        return value
    if _CSV_FORMULA_PREFIX.match(value):
        return "'" + value
    return value


def protect_csv_dataframe(customers):
    """Create an export-only copy with formula prefixes neutralized."""
    result = customers.copy()

    for column in result.columns:
        result[column] = result[column].apply(
            lambda value: "" if pd.isna(value) else protect_csv_formula(value)
        )

    result.columns = [
        protect_csv_formula(str(column))
        for column in result.columns
    ]
    return result


def serialize_customers_csv(customers):
    """Serialize a formula-safe cleaned CSV without changing the source DataFrame."""
    protected = protect_csv_dataframe(customers)
    return protected.to_csv(index=False, lineterminator="\n").encode("utf-8")


def serialize_customers_excel(customers):
    """Serialize a formula-safe export copy as an XLSX workbook."""
    protected = protect_csv_dataframe(customers)
    output = BytesIO()
    protected.to_excel(output, index=False, engine="openpyxl")
    return output.getvalue()


def _normalize_customer_columns(customers):
    normalized_columns = []
    seen_customer_columns = set()
    for column in customers.columns:
        normalized = unicodedata.normalize("NFKC", str(column)).strip()
        canonical = _ALIAS_TO_COLUMN.get(normalized.casefold(), normalized)
        if canonical in REQUIRED_COLUMNS:
            if canonical in seen_customer_columns:
                raise ValueError(
                    f"CSV or Excel file contains duplicate customer columns: {canonical}"
                )
            seen_customer_columns.add(canonical)
        normalized_columns.append(canonical)
    result = customers.copy()
    result.columns = normalized_columns
    return result


def load_customers(file_path, file_format=None):
    """Load customer records from CSV, XLSX, or XLS path/stream."""
    is_stream = hasattr(file_path, "read")
    source = file_path if is_stream else Path(file_path)

    if not is_stream and not source.exists():
        raise FileNotFoundError(f"File not found: {source}")

    stream_name = getattr(source, "name", "")
    normalized_format = (
        file_format or (Path(stream_name).suffix if is_stream else source.suffix)
        or ".csv"
    ).lower().lstrip(".")
    if normalized_format not in {"csv", "xlsx", "xls"}:
        raise ValueError("Unsupported customer file format.")

    try:
        if normalized_format == "csv":
            df = pd.read_csv(
                source,
                dtype=str,
                keep_default_na=False,
                encoding="utf-8-sig",
                on_bad_lines="error",
            )
        else:
            engine = "openpyxl" if normalized_format == "xlsx" else "xlrd"
            df = pd.read_excel(
                source,
                dtype=str,
                keep_default_na=False,
                engine=engine,
            )
    except pd.errors.EmptyDataError as error:
        location = "input stream" if is_stream else str(source)
        prefix = "CSV file" if normalized_format == "csv" else "Customer file"
        raise ValueError(f"{prefix} is empty: {location}") from error
    except (ImportError, OSError, ValueError) as error:
        raise ValueError("Customer file is corrupt or cannot be read.") from error
    except (
        zipfile.BadZipFile,
        xlrd.biffh.XLRDError,
        xlrd.compdoc.CompDocError,
    ) as error:
        raise ValueError("Customer file is corrupt or cannot be read.") from error

    if len(df.columns) == 0:
        raise ValueError("Customer file is empty.")
    df = _normalize_customer_columns(df)
    missing_columns = REQUIRED_COLUMNS.difference(df.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        source_label = "CSV" if normalized_format == "csv" else "Excel file"
        raise ValueError(
            f"{source_label} is missing required columns: {missing}"
        )
    return df


def save_customers(customers, file_path):
    """Save customer records to a CSV file, creating parent directories."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    protected = protect_csv_dataframe(customers)
    protected.to_csv(path, index=False)