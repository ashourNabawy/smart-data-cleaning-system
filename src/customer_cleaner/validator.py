"""Customer field validation."""

import re

import pandas as pd


_EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,}"
)

_SAUDI_MOBILE_PATTERNS = (
    re.compile(r"05[0-9]{8}"),
    re.compile(r"5[0-9]{8}"),
    re.compile(r"9665[0-9]{8}"),
    re.compile(r"\+9665[0-9]{8}"),
    re.compile(r"009665[0-9]{8}"),
)


def _is_missing(value):
    """Return whether a scalar value represents missing data."""
    return pd.api.types.is_scalar(value) and bool(pd.isna(value))


def validate_email(email):
    """Return Valid, Invalid, or Missing for a single email address."""

    if _is_missing(email):
        return "Missing"

    if not isinstance(email, str):
        return "Invalid"

    if not email.strip():
        return "Missing"
    if email != email.strip():
        return "Invalid"
    return "Valid" if _EMAIL_PATTERN.fullmatch(email) else "Invalid"


def validate_emails(df):
    """Add an email_validation column to the DataFrame."""

    result = df.copy()

    result["email_validation"] = result["email"].apply(validate_email)

    return result


def missing_emails(df):
    """Return customers with missing email addresses."""

    return df[df["email"].apply(
        lambda value: _is_missing(value) or (
            isinstance(value, str) and not value.strip()
        )
    )].copy()


def validate_phone(phone):
    """Return Valid, Invalid, or Missing for a Saudi mobile number."""
    if _is_missing(phone):
        return "Missing"
    if not isinstance(phone, str):
        return "Invalid"

    compact_phone = re.sub(r"[\s()\-]", "", phone)
    if not compact_phone:
        return "Missing"
    return (
        "Valid"
        if any(pattern.fullmatch(compact_phone) for pattern in _SAUDI_MOBILE_PATTERNS)
        else "Invalid"
    )


def validate_phones(df):
    """Add a phone_validation column to a copied DataFrame."""
    result = df.copy()
    result["phone_validation"] = result["phone"].apply(validate_phone)
    return result