import pandas as pd

from main import run_pipeline


def test_pipeline_saves_cleaned_csv_and_report_without_deleting_rows(tmp_path):
    source = tmp_path / "input" / "customers.csv"
    source.parent.mkdir()
    source.write_text(
        "name,email,phone,city\n"
        "Ali,Ali@Example.com,050-1234 567,jeddah\n"
        "Ali, ali@example.com ,12345,Riyadh\n"
        "Sara,,,+\n",
        encoding="utf-8",
    )
    output = tmp_path / "processed" / "cleaned_customers.csv"
    report_path = tmp_path / "reports" / "cleaning_report.txt"

    cleaned = run_pipeline(source, output, report_path)

    saved = pd.read_csv(output, dtype=str, keep_default_na=False)
    assert len(cleaned) == len(saved) == 3
    assert saved.loc[0, "email"] == "ali@example.com"
    assert saved.loc[0, "phone"] == "+966501234567"
    assert saved.loc[0, "city"] == "Jeddah"
    assert saved.loc[1, "phone"] == "12345"
    assert saved.loc[1, "phone_validation"] == "Invalid"
    assert saved.loc[2, "email_validation"] == "Missing"
    assert saved.loc[2, "phone_validation"] == "Missing"

    report = report_path.read_text(encoding="utf-8")
    assert "Original total records: 3" in report
    assert "Final total records: 3" in report
    assert "Duplicate records detected: 1" in report
    assert "Records deleted: 0" in report
    assert "Missing email count: 1" in report
    assert "Invalid email count: 1" in report
    assert "Missing phone count: 1" in report
    assert "Invalid phone count: 1" in report
    assert "Normalized emails: 2" in report
    assert "Normalized phone numbers: 1" in report
    assert "Normalized city names: 1" in report
    assert "  email: 1" in report
    assert "  phone: 1" in report
    assert "  city: 0" in report
