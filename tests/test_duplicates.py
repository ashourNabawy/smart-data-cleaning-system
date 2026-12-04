from src.customer_cleaner.duplicates import find_duplicates
import pandas as pd


def test_find_duplicates_normalized_emails():
    customers = pd.DataFrame([
        {"email": "Ahmed@gmail.com"},
        {"email": " ahmed@gmail.com "},
        {"email": ""},
    ])

    duplicates = find_duplicates(customers)

    assert duplicates["email"].tolist() == ["ahmed@gmail.com"]


def test_empty_emails_are_not_duplicates():
    customers = pd.DataFrame([{"email": ""}, {"email": " "}])
    assert find_duplicates(customers).empty