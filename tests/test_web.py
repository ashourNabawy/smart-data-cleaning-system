from io import BytesIO
from pathlib import Path
import re

import pytest
from openpyxl import Workbook, load_workbook

from web import create_app


VALID_CSV = (
    b"name,email,phone,city\n"
    b"Ali,Ali@Example.com,0501234567,jeddah\n"
    b"Ali,ali@example.com,12345,Riyadh\n"
)
XLS_FIXTURE = Path(__file__).parent / "fixtures" / "test_customers.xls"


def _xlsx_content(headers, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


@pytest.fixture
def app():
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def _csrf_token(client):
    response = client.get("/")
    match = re.search(
        rb'name="csrf_token" value="([^"]+)"',
        response.data,
    )
    assert match is not None
    return match.group(1).decode("ascii")


def _upload(client, content=VALID_CSV, filename="customers.csv"):
    return client.post(
        "/",
        data={
            "csrf_token": _csrf_token(client),
            "file": (BytesIO(content), filename),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def test_home_page_displays_upload_dashboard(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Smart Data Cleaning" in response.data
    assert b"Upload a customer CSV" in response.data
    assert b"name, email, phone, city" in response.data


def test_google_search_console_verification_route(client):
    response = client.get("/google0fec872a664c264d.html")

    assert response.status_code == 200
    assert response.get_data(as_text=True) == (
        "google-site-verification: google0fec872a664c264d.html"
    )


def test_valid_upload_processes_data_and_shows_results(client):
    response = _upload(client, filename="../../customers.csv")

    assert response.status_code == 200
    assert b"Your data quality overview" in response.data
    assert b"Original records" in response.data
    assert b"Final records" in response.data
    assert b"Duplicates detected" in response.data
    assert b"Ali@Example.com" not in response.data
    assert b"ali@example.com" in response.data
    assert b"Invalid" in response.data
    assert b"Download cleaned CSV" in response.data
    assert b"customers.csv" in response.data


def test_upload_does_not_modify_original_file(tmp_path, client):
    source = tmp_path / "source.csv"
    source.write_bytes(VALID_CSV)

    response = _upload(client, content=source.read_bytes())

    assert response.status_code == 200
    assert source.read_bytes() == VALID_CSV
    assert list(tmp_path.iterdir()) == [source]


def test_invalid_extension_is_rejected(client):
    response = _upload(client, filename="customers.txt")

    assert response.status_code == 200
    assert b"Only CSV, XLSX, and XLS files are supported." in response.data


def test_xlsx_upload_with_arabic_headers_keeps_rows_and_downloads_excel(client):
    content = _xlsx_content(
        ["الاسم", "البريد الإلكتروني", "رقم الهاتف", "المدينة"],
        [
            ["علي", "ali@example.com", "0501234567", "Riyadh"],
            ["سارة", None, "0551234567", "Jeddah"],
        ],
    )
    page = _upload(client, content=content, filename="customers.xlsx")

    assert page.status_code == 200
    assert b"Original records" in page.data
    assert b"2" in page.data
    assert b"XLSX" in page.data
    match = re.search(rb'href="([^"]*/download/cleaned\.xlsx)"', page.data)
    assert match is not None

    download = client.get(match.group(1).decode("ascii"))
    assert download.status_code == 200
    workbook = load_workbook(BytesIO(download.data), data_only=True)
    sheet = workbook.active
    assert sheet.max_row == 3
    assert sheet["A2"].value == "علي"
    assert sheet["B3"].value is None

    report_match = re.search(
        rb'href="([^"]*/download/report\.txt)"',
        page.data,
    )
    assert report_match is not None
    report = client.get(report_match.group(1).decode("ascii"))
    assert b"Source file format: XLSX" in report.data
    assert b"Original total records: 2" in report.data


def test_xls_upload_uses_existing_cleaning_pipeline(client):
    page = _upload(
        client,
        content=XLS_FIXTURE.read_bytes(),
        filename="customers.xls",
    )

    assert page.status_code == 200
    assert b"XLS" in page.data
    assert b"Original records" in page.data
    assert b"2" in page.data


def test_csv_extension_with_binary_content_is_rejected(client):
    response = _upload(
        client,
        content=b"\x89PNG\r\n\x1a\n\x00\x00\x00",
        filename="customers.csv",
    )

    assert response.status_code == 200
    assert b"UTF-8" in response.data


def test_corrupt_xlsx_file_is_rejected(client):
    response = _upload(
        client,
        content=b"not a workbook",
        filename="customers.xlsx",
    )

    assert response.status_code == 200
    assert b"invalid or unsupported" in response.data


def test_empty_xlsx_workbook_is_rejected(client):
    content = _xlsx_content([], [])

    response = _upload(
        client,
        content=content,
        filename="empty.xlsx",
    )

    assert response.status_code == 200
    assert b"uploaded file is empty" in response.data


def test_corrupt_xls_file_is_rejected(client):
    response = _upload(
        client,
        content=bytes.fromhex("D0CF11E0A1B11AE1") + b"corrupt",
        filename="corrupt.xls",
    )

    assert response.status_code == 200
    assert b"corrupt" in response.data.lower()


def test_xlsx_upload_size_limit_is_enforced():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "MAX_UPLOAD_BYTES": 32,
    })
    client = app.test_client()

    response = _upload(
        client,
        content=b"A" * 100,
        filename="oversized.xlsx",
    )

    assert response.status_code == 200
    assert b"exceeds" in response.data


def test_unsafe_filename_is_sanitized(client):
    response = _upload(client, filename="../../customers.csv")

    assert response.status_code == 200
    assert b"../../customers.csv" not in response.data
    assert b"customers.csv" in response.data


def test_empty_csv_is_rejected(client):
    response = _upload(client, content=b"")

    assert response.status_code == 200
    assert b"The uploaded CSV file is empty." in response.data


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"\xff\xfe\x00\x00", b"UTF-8"),
        (b"name,email,phone,city\nAli,\x00,0501234567,Riyadh\n", b"valid CSV text"),
    ],
)
def test_non_text_csv_content_is_rejected(client, content, message):
    response = _upload(client, content=content)

    assert response.status_code == 200
    assert message in response.data


def test_missing_required_columns_are_rejected(client):
    response = _upload(
        client,
        content=b"name,email\nAli,ali@example.com\n",
    )

    assert response.status_code == 200
    assert b"CSV is missing required columns" in response.data


def test_invalid_csv_content_is_rejected(client):
    response = _upload(
        client,
        content=b'name,email,phone,city\n"Ali,ali@example.com,0501234567,Riyadh\n',
    )

    assert response.status_code == 200
    assert (
        b"malformed" in response.data
        or b"missing required columns" in response.data
    )


def test_malformed_quote_in_csv_is_rejected(client):
    response = _upload(
        client,
        content=b'name,email,phone,city\n"Ali,ali@example.com,0501234567,Riyadh',
    )

    assert response.status_code == 200
    assert b"corrupt or malformed" in response.data


def test_repeated_upload_requests_are_rate_limited():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "UPLOAD_RATE_LIMIT": 2,
        "UPLOAD_RATE_WINDOW_SECONDS": 60,
    })
    client = app.test_client()

    first = _upload(client)
    second = _upload(client)
    third = _upload(client)

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert b"Too many uploads" in third.data


def test_cleaned_csv_download_contains_processed_data(client):
    page = _upload(client)
    match = re.search(rb'href="([^"]*/download/cleaned\.csv)"', page.data)
    assert match is not None

    response = client.get(match.group(1).decode("ascii"))

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"+966501234567" in response.data
    assert b"phone_validation" in response.data
    assert response.headers["Content-Disposition"].startswith("attachment;")


def test_cleaning_report_download_contains_actual_statistics(client):
    page = _upload(client)
    match = re.search(rb'href="([^"]*/download/report\.txt)"', page.data)
    assert match is not None

    response = client.get(match.group(1).decode("ascii"))

    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert b"Original total records: 2" in response.data
    assert b"Duplicate records detected: 1" in response.data
    assert b"Invalid phone count: 1" in response.data
    assert response.headers["Content-Disposition"].startswith("attachment;")


def test_upload_size_limit_is_enforced():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "MAX_UPLOAD_BYTES": 32,
        }
    )
    client = app.test_client()

    response = _upload(client, content=VALID_CSV)

    assert response.status_code == 200
    assert b"exceeds" in response.data


def test_server_request_size_limit_returns_413():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "MAX_CONTENT_LENGTH": 1024,
        }
    )
    client = app.test_client()
    large_content = b"name,email,phone,city\n" + b"A" * 2048

    response = _upload(client, content=large_content)

    assert response.status_code == 413
    assert b"Upload too large" in response.data


def test_csrf_token_is_required_for_upload(client):
    response = client.post(
        "/",
        data={"file": (BytesIO(VALID_CSV), "customers.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Your form session expired" in response.data


def test_results_and_downloads_are_private_to_the_uploading_session(client):
    page = _upload(client)
    match = re.search(
        rb'href="/results/([a-f0-9]{32})/download/cleaned\.csv"',
        page.data,
    )
    assert match is not None
    processing_id = match.group(1).decode("ascii")
    results_path = f"/results/{processing_id}"

    other_client = client.application.test_client()

    assert other_client.get(results_path).status_code == 404
    assert other_client.get(
        f"/results/{processing_id}/download/cleaned.csv"
    ).status_code == 404


def test_recent_results_are_session_scoped_and_processing_ids_are_unique(client):
    first_page = _upload(client)
    first_match = re.search(
        rb'href="/results/([a-f0-9]{32})/download/cleaned\.csv"',
        first_page.data,
    )
    assert first_match is not None
    first_id = first_match.group(1)

    second_page = _upload(client)
    second_match = re.search(
        rb'href="/results/([a-f0-9]{32})/download/cleaned\.csv"',
        second_page.data,
    )
    assert second_match is not None
    assert first_id != second_match.group(1)

    home_page = client.get("/")
    assert b"Recent processing results" in home_page.data
    assert home_page.data.count(b"customers.csv") == 2


def test_path_traversal_result_ids_are_not_resolved(client):
    response = client.get("/results/../../requirements.txt")

    assert response.status_code == 404


def test_production_requires_configured_secret_key(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app({"TESTING": True})


def test_production_rejects_weak_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(RuntimeError, match="weak"):
        create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
        })


def test_production_accepts_strong_secret_and_secure_cookies(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    strong_key = "A" * 32

    app = create_app({
        "TESTING": True,
        "SECRET_KEY": strong_key,
    })
    client = app.test_client()

    response = client.get("/", base_url="https://localhost")
    set_cookie = response.headers.get("Set-Cookie", "")

    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert "Secure" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie


def test_https_is_forced_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")

    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "B" * 32,
    })
    client = app.test_client()

    response = client.get("/", base_url="http://localhost")

    assert response.status_code == 308
    assert response.headers["Location"].startswith("https://")


def test_permanent_session_lifetime_is_configured():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "SESSION_LIFETIME_SECONDS": 300,
    })
    client = app.test_client()

    client.get("/")

    assert app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 300
    set_cookie = client.get("/").headers.get("Set-Cookie", "")
    assert "Expires=" in set_cookie or "Max-Age=" in set_cookie


def test_500_error_does_not_expose_or_log_customer_data(monkeypatch, caplog):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "PROPAGATE_EXCEPTIONS": False,
    })
    client = app.test_client()
    customer_value = "PRIVATE-CUSTOMER-ALI@example.com"

    monkeypatch.setattr(
        "web.routes.process_upload",
        lambda upload: (_ for _ in ()).throw(
            RuntimeError(customer_value)
        ),
    )

    with caplog.at_level("ERROR"):
        response = _upload(client)

    assert response.status_code == 500
    assert customer_value.encode("utf-8") not in response.data
    assert customer_value not in caplog.text
