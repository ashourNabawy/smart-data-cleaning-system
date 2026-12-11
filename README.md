# Smart Data Cleaning System

A Flask web application and command-line tool for validating and standardizing
customer data in CSV, XLSX, and XLS files. It reuses the existing pandas cleaning
engine, keeps every record, and produces downloadable cleaned data and a quality
report.

## Features

- Upload CSV, XLSX, and XLS files with a 10 MB default size limit and
  required-column checks.
- Detect duplicate email records without deleting them.
- Validate email addresses and Saudi mobile numbers.
- Normalize emails, supported city names, and valid Saudi mobile numbers.
- Review validation statuses, missing-value counts, and a 25-row data preview.
- Download the cleaned CSV or XLSX and generated cleaning report.
- Keep uploaded source data in memory only; processed results are private to the
  uploading browser session and expire after one hour.
- Run the existing command-line workflow with `python main.py`.

## Project structure

```text
customer-data-cleaner/
├── data/
│   ├── raw/customers.csv
│   └── processed/cleaned_customers.csv
├── reports/cleaning_report.txt
├── src/customer_cleaner/       # Existing cleaning engine
├── web/
│   ├── routes.py               # Flask routes and session access
│   ├── upload.py               # File validation
│   ├── processing.py           # Reuses the cleaning engine
│   ├── storage.py              # Bounded, temporary result storage
│   ├── templates/
│   └── static/
├── tests/
├── main.py                     # Command-line entry point
├── wsgi.py                     # Production WSGI entry point
├── Procfile
└── requirements.txt
```

## Requirements and installation

Python 3.9 or later is recommended.

```bash
python -m pip install -r requirements.txt
```

The application uses Flask and pandas. Excel input uses openpyxl for XLSX and
xlrd for XLS. XLSX downloads also use openpyxl. Waitress serves the WSGI app.
Pytest and pytest-cov are used for development and testing.

## Run locally

From the project directory, start Flask's development server:

```bash
python -m flask --app wsgi run --debug
```

Open `http://127.0.0.1:5000`, choose a `.csv`, `.xlsx`, or `.xls` file, and
select **Process file**. The first worksheet of Excel workbooks is read. Files
must include customer name, email, phone, and city columns; common Arabic
headers such as الاسم, البريد الإلكتروني, رقم الهاتف, and المدينة are mapped
to the existing customer fields. Excel phone numbers should be stored as text
to preserve leading zeros. The dashboard reports validation and normalization
counts, previews processed records, and offers CSV, XLSX, and report downloads.

For the original command-line workflow, run:

```bash
python main.py
```

## Upload and data handling

- `.csv` files must be UTF-8; `.xlsx` and `.xls` must have valid workbook
  signatures/content and are parsed with their corresponding pandas engines.
- Only the first worksheet is processed for Excel workbooks.
- XLSX archives are checked for required workbook components, CRC errors, and
  expanded size before parsing.
- The default file limit is 10 MB; set `MAX_UPLOAD_BYTES` to change it.
- Uploaded source bytes are parsed in memory and are not written to disk.
- Results are held in bounded in-process memory, scoped to a signed browser
  session, and expire after one hour.
- All original records are preserved. Duplicate detection is informational.
- The CLI writes to `data/processed/cleaned_customers.csv` and
  `reports/cleaning_report.txt`.

## Tests and coverage

Run all unit and Flask client tests:

```bash
python -m pytest
```

Generate a terminal coverage summary:

```bash
python -m pytest --cov=src.customer_cleaner --cov=web --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
python -m pytest --cov=src.customer_cleaner --cov=web --cov-report=html
```

Open `htmlcov/index.html` to view detailed coverage.

## Production deployment

The included `wsgi.py` exports the Flask application, and `Procfile` starts
Waitress rather than Flask's development server. On a Linux-compatible hosting
platform that supports Procfiles:

1. Install dependencies with `python -m pip install -r requirements.txt`.
2. Set `APP_ENV=production`.
3. Set `SECRET_KEY` to a long, random value in the platform's secret settings.
4. Set `SESSION_COOKIE_SECURE=true` when HTTPS is enabled.
5. Optionally set `MAX_UPLOAD_BYTES`; it defaults to 10 MiB.
6. Deploy the project and let the platform execute the Procfile.

## Session and result privacy

- Production deployments require a strong `SECRET_KEY` of at least 32 characters.
- Production cookies are permanent-session cookies with `Secure`, `HttpOnly`, and
  `SameSite=Lax` attributes.
- Set `SESSION_LIFETIME_SECONDS` to control browser session lifetime.
- Set `RESULT_TTL_SECONDS` to control how long processing results remain in
  memory. The default is one hour.
- Set `MAX_STORED_RESULTS` to control the process-local result-store bound.
- Uploaded source bytes are not written to disk and are retained only while
  processing is running.
- Expired results are removed during storage access and when new results are
  added. They are process-local and are not retained across restarts.
- The application should run behind HTTPS at the hosting/reverse-proxy layer.

## Search engine indexing

- `/robots.txt` allows public pages and excludes private `/results/` pages.
- `/sitemap.xml` lists only the public homepage.
- The homepage includes an English description and Open Graph metadata.
- Result pages, downloads, the verification endpoint, and error responses are
  marked `noindex`; customer-specific session homepages are also excluded.
- Set `SITE_URL` to the canonical public origin (for example,
  `https://www.example.com`) in production so sitemap and canonical URLs use
  the trusted domain. Without it, the current request host is used.

For a manual production start, use:

```bash
waitress-serve --listen=0.0.0.0:${PORT:-8000} wsgi:app
```

Do not expose Flask's development server in production. The in-memory result
store is intentionally short-lived and process-local; use one application
process/instance for this configuration. Multi-instance deployments need a
shared, access-controlled result store with expiry before scaling out. No
deployment is performed by this project setup.
