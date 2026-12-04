"""Load customer records from CSV files."""

from pathlib import Path
import re
import pandas as pd

REQUIRED_COLUMNS = {"name", "email", "phone", "city"}
_CSV_FORMULA_PREFIX = re.compile(r"^[\s\x00-\x1f\x7f]*[=+\-@]")
_SAFE_SAUDI_PHONE = re.compile(r"^\+966[0-9]{9}$")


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


def load_customers(file_path):
    """Load customer records from a path or readable CSV stream."""
    is_stream = hasattr(file_path, "read")
    source = file_path if is_stream else Path(file_path)

    if not is_stream and not source.exists():
        raise FileNotFoundError(f"File not found: {source}")

    try:
        df = pd.read_csv(
            source,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",
            on_bad_lines="error",
        )
    except pd.errors.EmptyDataError as error:
        location = "input stream" if is_stream else str(source)
        raise ValueError(f"CSV file is empty: {location}") from error

    missing_columns = REQUIRED_COLUMNS.difference(df.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"CSV is missing required columns: {missing}")
    return df


def save_customers(customers, file_path):
    """Save customer records to a CSV file, creating parent directories."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    protected = protect_csv_dataframe(customers)
    protected.to_csv(path, index=False)