import pandas as pd
import pytest
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook

from src.customer_cleaner.loader import (
    load_customers,
    protect_csv_formula,
    save_customers,
    serialize_customers_csv,
    serialize_customers_excel,
)


def test_load_customers_reads_csv_as_strings(tmp_path):
    source = tmp_path / "customers.csv"
    source.write_text(
        "name,email,phone,city\nAli,ali@example.com,0501234567,Riyadh\n",
        encoding="utf-8",
    )

    customers = load_customers(source)

    assert customers.to_dict("records") == [
        {
            "name": "Ali",
            "email": "ali@example.com",
            "phone": "0501234567",
            "city": "Riyadh",
        }
    ]


def test_load_customers_reads_xlsx_arabic_headers_and_blank_cells():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["الاسم", "البريد الإلكتروني", "رقم الهاتف", "المدينة"])
    sheet.append(["علي", "ali@example.com", "0501234567", "الرياض"])
    sheet.append(["سارة", None, "0551234567", "جدة"])
    source = BytesIO()
    workbook.save(source)
    source.seek(0)

    customers = load_customers(source, file_format="xlsx")

    assert len(customers) == 2
    assert customers.columns[:4].tolist() == ["name", "email", "phone", "city"]
    assert customers.iloc[0].to_dict() == {
        "name": "علي",
        "email": "ali@example.com",
        "phone": "0501234567",
        "city": "الرياض",
    }
    assert customers.iloc[1]["email"] == ""


def test_load_customers_reads_xls_fixture_and_preserves_rows():
    source = Path(__file__).parent / "fixtures" / "test_customers.xls"

    customers = load_customers(source)

    assert len(customers) == 2
    assert customers.loc[0, "name"] == "Ali"
    assert customers.loc[1, "email"] == ""


def test_load_customers_rejects_corrupt_xlsx():
    with pytest.raises(ValueError, match="corrupt"):
        load_customers(BytesIO(b"not an xlsx archive"), file_format="xlsx")


def test_load_customers_raises_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_customers(tmp_path / "missing.csv")


def test_load_customers_raises_for_empty_csv(tmp_path):
    source = tmp_path / "empty.csv"
    source.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="CSV file is empty"):
        load_customers(source)


def test_load_customers_raises_for_missing_required_columns(tmp_path):
    source = tmp_path / "incomplete.csv"
    source.write_text("name,email\nAli,ali@example.com\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required columns"):
        load_customers(source)


def test_save_customers_creates_directories_and_csv(tmp_path):
    output = tmp_path / "nested" / "processed" / "cleaned.csv"
    customers = pd.DataFrame([{"name": "Ali", "email": "ali@example.com"}])

    save_customers(customers, output)

    saved = pd.read_csv(output, dtype=str)
    assert saved.to_dict("records") == [
        {"name": "Ali", "email": "ali@example.com"}
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=SUM(A1:A2)", "'=SUM(A1:A2)"),
        ("+CMD", "'+CMD"),
        ("-123", "'-123"),
        ("@SUM(A1:A2)", "'@SUM(A1:A2)"),
        ("  =SUM(A1:A2)", "'  =SUM(A1:A2)"),
        ("\t-SUM(A1:A2)", "'\t-SUM(A1:A2)"),
        ("\n@SUM(A1:A2)", "'\n@SUM(A1:A2)"),
        ("Ali", "Ali"),
        ("Riyadh", "Riyadh"),
        ("+966501234567", "+966501234567"),
    ],
)
def test_protect_csv_formula_handles_dangerous_and_normal_values(value, expected):
    assert protect_csv_formula(value) == expected


def test_serialize_customers_csv_protects_all_columns_without_mutating_data():
    customers = pd.DataFrame([{
        "name": "=HYPERLINK(\"https://example.com\")",
        "email": "  @example.com",
        "phone": "-12345",
        "city": "Riyadh",
        "=extra": "@SUM(A1:A2)",
    }])

    original = customers.copy(deep=True)
    csv_bytes = serialize_customers_csv(customers)
    serialized = pd.read_csv(
        BytesIO(csv_bytes),
        dtype=str,
        keep_default_na=False,
    )

    assert serialized.iloc[0]["name"].startswith("'")
    assert serialized.iloc[0]["email"].startswith("'")
    assert serialized.iloc[0]["phone"].startswith("'")
    assert serialized.iloc[0]["city"] == "Riyadh"
    assert serialized.iloc[0]["'=extra"].startswith("'")
    assert customers.equals(original)


def test_serialize_customers_excel_preserves_data_without_mutation():
    customers = pd.DataFrame([
        {
            "name": "Ali",
            "email": "ali@example.com",
            "phone": "+966501234567",
            "city": "Riyadh",
        },
        {"name": "Sara", "email": "", "phone": "", "city": "Jeddah"},
    ])
    original = customers.copy(deep=True)

    workbook = load_workbook(
        BytesIO(serialize_customers_excel(customers)),
        data_only=False,
    )
    sheet = workbook.active

    assert sheet.max_row == 3
    assert sheet["A2"].value == "Ali"
    assert sheet["C2"].value == "+966501234567"
    assert sheet["B3"].value is None
    assert customers.equals(original)
