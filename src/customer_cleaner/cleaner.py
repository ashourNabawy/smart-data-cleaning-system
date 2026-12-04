"""Functions that normalize customer fields."""

import re

from .validator import validate_phone


def clean_cities(customers):
    """Normalize supported city names in a copied DataFrame."""
    result = customers.copy()
    city = result["city"].fillna("").astype(str).str.strip().str.lower()
    result["city"] = city.map(
        {
            "jeddah": "Jeddah",
            "جدة": "Jeddah",
            "riyadh": "Riyadh",
        }
    ).fillna(result["city"])
    return result


def clean_emails(customers):
    """Trim and lowercase email addresses in a copied DataFrame."""
    result = customers.copy()
    result["email"] = result["email"].fillna("").astype(str).str.strip().str.lower()
    return result


def clean_phone_numbers(customers):
    """Normalize valid Saudi mobile numbers; leave invalid values unchanged."""
    result = customers.copy()
    result["phone"] = result["phone"].where(
        result["phone"].notna(),
        "",
    )

    def normalize(phone):
        phone_status = validate_phone(phone)
        if phone_status == "Missing":
            return ""
        if phone_status != "Valid":
            return phone

        compact_phone = re.sub(r"[\s()\-]", "", phone)
        if compact_phone.startswith("00966"):
            national_number = compact_phone[5:]
        elif compact_phone.startswith("+966"):
            national_number = compact_phone[4:]
        elif compact_phone.startswith("966"):
            national_number = compact_phone[3:]
        elif compact_phone.startswith("0"):
            national_number = compact_phone[1:]
        else:
            national_number = compact_phone
        return f"+966{national_number}"

    result["phone"] = result["phone"].apply(normalize)
    return result