"""Flask application factory."""

import os
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from flask import Flask, redirect, render_template, request, session
from werkzeug.exceptions import RequestEntityTooLarge

from .storage import ResultStore


def create_app(config=None):
    """Create and configure the web application."""
    app = Flask(__name__)
    production = os.environ.get("APP_ENV", "development").lower() == "production"
    overrides = config or {}
    configured_secret = overrides.get("SECRET_KEY") or os.environ.get(
        "SECRET_KEY"
    )
    if production and not configured_secret:
        raise RuntimeError("SECRET_KEY must be configured in production.")
    weak_secrets = {
        "change-me",
        "changeme",
        "secret",
        "test-secret-key",
        "development",
        "password",
    }
    if production:
        normalized_secret = str(configured_secret).strip().lower()
        if (
            len(str(configured_secret)) < 32
            or normalized_secret in weak_secrets
        ):
            raise RuntimeError("SECRET_KEY is weak; configure a strong production secret.")

    max_upload_bytes = int(overrides.get(
        "MAX_UPLOAD_BYTES",
        os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024),
    ))
    upload_rate_limit = int(overrides.get(
        "UPLOAD_RATE_LIMIT",
        os.environ.get("UPLOAD_RATE_LIMIT", 10),
    ))
    upload_rate_window = int(overrides.get(
        "UPLOAD_RATE_WINDOW_SECONDS",
        os.environ.get("UPLOAD_RATE_WINDOW_SECONDS", 60),
    ))
    max_content_length = overrides.get(
        "MAX_CONTENT_LENGTH",
        max_upload_bytes + 128 * 1024,
    )
    result_ttl_seconds = int(overrides.get(
        "RESULT_TTL_SECONDS",
        os.environ.get("RESULT_TTL_SECONDS", 3600),
    ))
    session_lifetime_seconds = int(overrides.get(
        "SESSION_LIFETIME_SECONDS",
        os.environ.get("SESSION_LIFETIME_SECONDS", 1800),
    ))
    if result_ttl_seconds <= 0:
        raise ValueError("RESULT_TTL_SECONDS must be positive.")
    if session_lifetime_seconds <= 0:
        raise ValueError("SESSION_LIFETIME_SECONDS must be positive.")
    secure_cookies = (
        True
        if production
        else os.environ.get(
            "SESSION_COOKIE_SECURE",
            str(overrides.get("SESSION_COOKIE_SECURE", "false")),
        ).lower() in {"1", "true", "yes"}
    )
    app.config.from_mapping(
        SECRET_KEY=configured_secret or secrets.token_hex(32),
        MAX_UPLOAD_BYTES=max_upload_bytes,
        MAX_CONTENT_LENGTH=max_content_length,
        RESULT_TTL_SECONDS=result_ttl_seconds,
        MAX_STORED_RESULTS=20,
        UPLOAD_RATE_LIMIT=upload_rate_limit,
        UPLOAD_RATE_WINDOW_SECONDS=upload_rate_window,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookies,
        PERMANENT_SESSION_LIFETIME=timedelta(
            seconds=session_lifetime_seconds
        ),
        PREFERRED_URL_SCHEME="https" if production else "http",
        FORCE_HTTPS=(
            True if production else bool(overrides.get("FORCE_HTTPS", False))
        ),
    )
    if config:
        app.config.update(config)
    if production:
        app.config["SESSION_COOKIE_SECURE"] = True
    site_url = overrides.get("SITE_URL", os.environ.get("SITE_URL"))
    if site_url:
        parsed_site_url = urlsplit(site_url)
        if (
            parsed_site_url.scheme not in {"http", "https"}
            or not parsed_site_url.netloc
            or parsed_site_url.path not in {"", "/"}
            or parsed_site_url.query
            or parsed_site_url.fragment
            or parsed_site_url.username
            or parsed_site_url.password
        ):
            raise ValueError("SITE_URL must be an absolute HTTP(S) origin.")
        site_url = f"{parsed_site_url.scheme}://{parsed_site_url.netloc}"
    if app.config["MAX_UPLOAD_BYTES"] <= 0:
        raise ValueError("MAX_UPLOAD_BYTES must be positive.")
    if app.config["UPLOAD_RATE_LIMIT"] <= 0:
        raise ValueError("UPLOAD_RATE_LIMIT must be positive.")
    if app.config["UPLOAD_RATE_WINDOW_SECONDS"] <= 0:
        raise ValueError("UPLOAD_RATE_WINDOW_SECONDS must be positive.")
    app.config["SITE_URL"] = site_url

    @app.context_processor
    def inject_seo_base_url():
        return {
            "seo_base_url": (
                app.config["SITE_URL"] or request.url_root.rstrip("/")
            )
        }

    @app.after_request
    def prevent_indexing_private_responses(response):
        private_path = (
            request.path.startswith("/results/")
            or request.path == "/google0fec872a664c264d.html"
            or response.status_code >= 400
            or (
                request.path == "/"
                and bool(session.get("recent_result_ids"))
            )
        )
        if private_path:
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response

    @app.before_request
    def require_https():
        if not app.config["FORCE_HTTPS"]:
            return None
        forwarded_proto = request.headers.get("X-Forwarded-Proto", "")
        if request.is_secure or forwarded_proto.lower().split(",")[0].strip() == "https":
            return None
        return redirect(
            request.url.replace("http://", "https://", 1),
            code=308,
        )

    def log_safely(_exc_info):
        app.logger.error("Unhandled web application error")

    app.log_exception = log_safely

    app.extensions["result_store"] = ResultStore(
        max_results=app.config["MAX_STORED_RESULTS"],
        ttl_seconds=app.config["RESULT_TTL_SECONDS"],
    )
    from .upload import UploadRateLimiter

    app.extensions["upload_limiter"] = UploadRateLimiter(
        max_requests=app.config["UPLOAD_RATE_LIMIT"],
        window_seconds=app.config["UPLOAD_RATE_WINDOW_SECONDS"],
    )

    from .routes import web

    app.register_blueprint(web)

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return (
            render_template(
                "error.html",
                heading="Upload too large",
                message="The request exceeded the server upload limit.",
            ),
            413,
        )

    @app.errorhandler(404)
    def not_found(_error):
        return (
            render_template(
                "error.html",
                heading="Result not found",
                message="This result is unavailable or does not belong to this session.",
            ),
            404,
        )

    @app.errorhandler(429)
    def rate_limited(_error):
        return (
            render_template(
                "error.html",
                heading="Too many uploads",
                message="Please wait before uploading another file.",
            ),
            429,
        )

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error("Unhandled web application error")
        return (
            render_template(
                "error.html",
                heading="Something went wrong",
                message="The request could not be completed. Please try again.",
            ),
            500,
        )

    return app
