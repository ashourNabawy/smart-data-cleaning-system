from src.customer_cleaner.cleaner import (
    clean_cities,
    clean_emails,
    clean_phone_numbers,
)
import pandas as pd


def test_clean_emails_does_not_modify_input():
    customers = pd.DataFrame([{"email": "  AHMED@gmail.com  "}])

    result = clean_emails(customers)

    assert result.iloc[0]["email"] == "ahmed@gmail.com"
    assert customers.iloc[0]["email"] == "  AHMED@gmail.com  "


def test_clean_cities_normalizes_jeddah_and_riyadh():
    customers = pd.DataFrame([{"city": " جدة "}, {"city": "Riyadh"}])

    result = clean_cities(customers)

    assert result["city"].tolist() == ["Jeddah", "Riyadh"]


def test_clean_phone_numbers_normalizes_saudi_numbers():
    customers = pd.DataFrame([
        {"phone": "0501234567"},
        {"phone": "966501234567"},
        {"phone": "+966 50 123 4567"},
        {"phone": "00966501234567"},
    ])

    result = clean_phone_numbers(customers)

    assert result["phone"].tolist() == [
        "+966501234567",
        "+966501234567",
        "+966501234567",
        "+966501234567",
    ]


def test_clean_phone_numbers_preserves_invalid_and_missing_values():
    customers = pd.DataFrame([
        {"phone": "+971501234567"},
        {"phone": "12345"},
        {"phone": ""},
        {"phone": None},
        {"phone": float("nan")},
        {"phone": "   "},
    ])

    result = clean_phone_numbers(customers)

    assert result["phone"].tolist() == [
        "+971501234567",
        "12345",
        "",
        "",
        "",
        "",
    ]