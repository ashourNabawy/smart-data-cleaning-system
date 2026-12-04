from src.customer_cleaner.validator import (
    missing_emails,
    validate_email,
    validate_emails,
    validate_phone,
)
import pandas as pd


def test_validate_email():
    assert validate_email("") == "Missing"
    assert validate_email(None) == "Missing"
    assert validate_email(float("nan")) == "Missing"
    assert validate_email("bad-email") == "Invalid"
    assert validate_email("test@example.com") == "Valid"
    assert validate_email("test@example..com") == "Invalid"


def test_validate_email_rejects_malformed_addresses_and_non_strings():
    invalid_emails = [
        "a@.com",
        "@gmail.com",
        "user@gmail",
        "user@@gmail.com",
        "user name@gmail.com",
        "user@gmail.c",
        "user@-example.com",
        "user@example-.com",
        " user@example.com ",
        123,
        ["user@example.com"],
    ]

    assert all(validate_email(email) == "Invalid" for email in invalid_emails)


def test_validate_emails_does_not_modify_input():
    customers = pd.DataFrame([{"email": "test@example.com"}])

    result = validate_emails(customers)

    assert result.iloc[0]["email_validation"] == "Valid"
    assert "email_validation" not in customers.columns


def test_missing_emails():
    customers = pd.DataFrame([
        {"email": ""},
        {"email": "   "},
        {"email": "test@example.com"},
    ])

    result = missing_emails(customers)

    assert len(result) == 2
    assert result["email"].tolist() == ["", "   "]


def test_validate_phone_supported_saudi_mobile_formats():
    phone_numbers = [
        "0501234567",
        "501234567",
        "966501234567",
        "+966501234567",
        "00966501234567",
        "+966 (50) 123-4567",
    ]

    assert all(validate_phone(phone) == "Valid" for phone in phone_numbers)


def test_validate_phone_rejects_invalid_and_non_saudis():
    phone_numbers = [
        "050123456",
        "05012345678",
        "+971501234567",
        "123456789",
        501234567,
    ]

    assert all(validate_phone(phone) == "Invalid" for phone in phone_numbers)


def test_validate_phone_handles_missing_values():
    assert validate_phone("") == "Missing"
    assert validate_phone("   ") == "Missing"
    assert validate_phone(None) == "Missing"
    assert validate_phone(float("nan")) == "Missing"