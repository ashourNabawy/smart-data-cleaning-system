from io import BytesIO
import re
from xml.etree import ElementTree

from web import create_app


def _client():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "SITE_URL": "https://cleaner.example",
    })
    return app.test_client()


def test_robots_txt_is_public_and_links_to_a_live_sitemap():
    client = _client()

    response = client.get("/robots.txt")

    assert response.status_code == 200
    content = response.get_data(as_text=True)
    assert "User-agent: *" in content
    assert "Allow: /" in content
    assert "Disallow: /results/" in content
    sitemap_url = next(
        line.split(":", 1)[1].strip()
        for line in content.splitlines()
        if line.startswith("Sitemap:")
    )
    assert sitemap_url == "https://cleaner.example/sitemap.xml"
    assert client.get("/sitemap.xml").status_code == 200


def test_sitemap_contains_only_public_homepage_and_urls_resolve():
    client = _client()

    response = client.get("/sitemap.xml")

    assert response.status_code == 200
    assert response.mimetype == "application/xml"
    root = ElementTree.fromstring(response.data)
    namespace = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locations = [
        item.text
        for item in root.findall("s:url/s:loc", namespace)
    ]

    assert locations == ["https://cleaner.example/"]
    assert client.get("/").status_code == 200


def test_homepage_has_english_seo_and_open_graph_metadata():
    response = _client().get("/")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="robots" content="index, follow"' in page
    assert "name=\"description\"" in page
    assert "Clean and standardize customer CSV and Excel data." in page
    assert 'property="og:type" content="website"' in page
    assert 'property="og:title" content="Smart Data Cleaning System | Customer Data Quality"' in page
    assert 'property="og:url" content="https://cleaner.example/"' in page
    assert 'rel="canonical" href="https://cleaner.example/"' in page


def test_private_result_pages_and_verification_page_are_not_indexed():
    client = _client()
    home = client.get("/")
    csrf_token = re.search(
        rb'name="csrf_token" value="([^"]+)"',
        home.data,
    ).group(1).decode("ascii")
    response = client.post(
        "/",
        data={
            "csrf_token": csrf_token,
            "file": (
                BytesIO(
                    b"name,email,phone,city\n"
                    b"Ali,ali@example.com,0501234567,Riyadh\n"
                ),
                "customers.csv",
            ),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert response.headers["X-Robots-Tag"] == "noindex, nofollow, noarchive"
    page = response.get_data(as_text=True)
    assert 'name="robots" content="noindex, nofollow"' in page
    download_match = re.search(
        r'href="([^"]*/download/cleaned\.csv)"',
        page,
    )
    assert download_match is not None
    download = client.get(download_match.group(1))
    assert download.status_code == 200
    assert download.headers["X-Robots-Tag"] == "noindex, nofollow, noarchive"

    verification = client.get("/google0fec872a664c264d.html")
    assert verification.status_code == 200
    assert verification.get_data(as_text=True) == (
        "google-site-verification: google0fec872a664c264d.html"
    )
    assert verification.headers["X-Robots-Tag"] == "noindex, nofollow, noarchive"
