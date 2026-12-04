"""Duplicate detection for customer records."""


def find_duplicates(customers):
    """Return rows with duplicate normalized email addresses."""
    result = customers.copy()
    result["email"] = result["email"].fillna("").astype(str).str.strip().str.lower()
    return result[
        result["email"].ne("") & result["email"].duplicated(keep="first")
    ].copy()