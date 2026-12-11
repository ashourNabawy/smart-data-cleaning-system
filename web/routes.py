"""HTTP routes for uploads, results, and downloads."""

from functools import wraps
import hmac
import secrets
from io import BytesIO
from xml.etree import ElementTree

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from .processing import process_upload
from .upload import UploadValidationError, validate_csv_upload

web = Blueprint("web", __name__)


def _public_site_url():
    return (
        current_app.config["SITE_URL"] or request.url_root.rstrip("/")
    ).rstrip("/")


@web.route("/robots.txt", methods=["GET"])
def robots_txt():
    content = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Disallow: /results/",
        f"Sitemap: {_public_site_url()}/sitemap.xml",
        "",
    ])
    return Response(content, mimetype="text/plain")


@web.route("/sitemap.xml", methods=["GET"])
def sitemap_xml():
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ElementTree.register_namespace("", namespace)
    urlset = ElementTree.Element(f"{{{namespace}}}urlset")
    url = ElementTree.SubElement(urlset, f"{{{namespace}}}url")
    location = ElementTree.SubElement(url, f"{{{namespace}}}loc")
    location.text = f"{_public_site_url()}/"
    xml_content = ElementTree.tostring(
        urlset,
        encoding="utf-8",
        xml_declaration=True,
    )
    return Response(xml_content, mimetype="application/xml")


@web.route("/google0fec872a664c264d.html", methods=["GET"])
def google_search_console_verification():
    return "google-site-verification: google0fec872a664c264d.html"


def _owner_id():
    if "owner_id" not in session:
        session.permanent = True
        session["owner_id"] = secrets.token_urlsafe(32)
    return session["owner_id"]


def _csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def _require_owned_result(view):
    @wraps(view)
    def wrapped(processing_id, *args, **kwargs):
        result = current_app.extensions["result_store"].get(
            session.get("owner_id"),
            processing_id,
        )
        if result is None:
            abort(404)
        return view(result, *args, **kwargs)

    return wrapped


@web.route("/", methods=["GET", "POST"])
def home():
    owner_id = _owner_id()
    if request.method == "POST":
        limiter = current_app.extensions["upload_limiter"]
        if not limiter.allow(owner_id):
            abort(429)

        submitted_token = request.form.get("csrf_token", "")
        expected_token = session.get("csrf_token", "")
        if not expected_token or not hmac.compare_digest(
            submitted_token, expected_token
        ):
            flash("Your form session expired. Please try again.", "danger")
            return redirect(url_for("web.home"))

        try:
            upload = validate_csv_upload(
                request.files.get("file"),
                current_app.config["MAX_UPLOAD_BYTES"],
            )
            result = process_upload(upload)
        except UploadValidationError as error:
            flash(str(error), "danger")
            return redirect(url_for("web.home"))

        current_app.extensions["result_store"].add(owner_id, result)
        recent_ids = session.get("recent_result_ids", [])
        session["recent_result_ids"] = (
            [result.processing_id] + [
                item for item in recent_ids
                if item != result.processing_id
            ]
        )[:5]
        return redirect(url_for("web.results", processing_id=result.processing_id))

    store = current_app.extensions["result_store"]
    recent_results = []
    for processing_id in session.get("recent_result_ids", []):
        result = store.get(owner_id, processing_id)
        if result is not None:
            recent_results.append(result)

    return render_template(
        "home.html",
        csrf_token=_csrf_token(),
        recent_results=recent_results,
        max_upload_mb=max(
            1,
            current_app.config["MAX_UPLOAD_BYTES"] // (1024 * 1024),
        ),
    )


@web.route("/results/<processing_id>")
@_require_owned_result
def results(result):
    return render_template("results.html", result=result)


@web.route("/results/<processing_id>/download/cleaned.csv")
@_require_owned_result
def download_cleaned_csv(result):
    response = send_file(
        BytesIO(result.cleaned_csv),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"cleaned_customers_{result.processing_id}.csv",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


@web.route("/results/<processing_id>/download/cleaned.xlsx")
@_require_owned_result
def download_cleaned_excel(result):
    response = send_file(
        BytesIO(result.cleaned_xlsx),
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        as_attachment=True,
        download_name=f"cleaned_customers_{result.processing_id}.xlsx",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


@web.route("/results/<processing_id>/download/report.txt")
@_require_owned_result
def download_report(result):
    response = send_file(
        BytesIO(result.report_text.encode("utf-8")),
        mimetype="text/plain; charset=utf-8",
        as_attachment=True,
        download_name=f"cleaning_report_{result.processing_id}.txt",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response
