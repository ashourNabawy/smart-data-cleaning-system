"""Validation for uploaded CSV files."""

import csv
from io import StringIO
from dataclasses import dataclass
from pathlib import Path
import threading
import time

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


class UploadValidationError(ValueError):
    """Raised when an uploaded file is not an acceptable customer CSV."""


class UploadRateLimiter:
    """Limit upload attempts per browser owner in a bounded time window."""

    def __init__(self, max_requests, window_seconds):
        if max_requests <= 0 or window_seconds <= 0:
            raise ValueError("Upload rate limit values must be positive.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._attempts = {}
        self._lock = threading.Lock()

    def allow(self, owner_id):
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            attempts = [
                timestamp
                for timestamp in self._attempts.get(owner_id, [])
                if timestamp > cutoff
            ]
            if len(attempts) >= self.max_requests:
                self._attempts[owner_id] = attempts
                return False
            attempts.append(now)
            self._attempts[owner_id] = attempts
            return True

@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    content: bytes


def validate_csv_upload(upload, max_bytes):
    """Validate the uploaded name, size, encoding, and basic text content."""
    if max_bytes <= 0:
        raise ValueError("The configured upload limit must be positive.")
    if not isinstance(upload, FileStorage) or not upload.filename:
        raise UploadValidationError("Choose a CSV file to upload.")

    original_filename = upload.filename
    if (
        "\x00" in original_filename
        or "\r" in original_filename
        or "\n" in original_filename
    ):
        raise UploadValidationError("The uploaded filename is not allowed.")

    filename = secure_filename(original_filename)
    if not filename or Path(filename).suffix.lower() != ".csv":
        raise UploadValidationError("Only CSV files are supported.")

    content = upload.stream.read(max_bytes + 1)
    if len(content) > max_bytes:
        if max_bytes >= 1024 * 1024:
            limit = f"{max_bytes / (1024 * 1024):.1f}".rstrip("0").rstrip(".")
            limit = f"{limit} MB"
        elif max_bytes >= 1024:
            limit = f"{max_bytes / 1024:.1f}".rstrip("0").rstrip(".")
            limit = f"{limit} KB"
        else:
            limit = f"{max_bytes} bytes"
        raise UploadValidationError(
            f"The CSV file exceeds the {limit} upload limit."
        )
    if not content.strip():
        raise UploadValidationError("The uploaded CSV file is empty.")

    try:
        decoded_content = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise UploadValidationError(
            "The CSV must use UTF-8 text encoding."
        ) from error
    if "\x00" in decoded_content:
        raise UploadValidationError("The uploaded file is not valid CSV text.")

    allowed_controls = {"\t", "\r", "\n"}
    if any(
        ord(character) < 32 and character not in allowed_controls
        for character in decoded_content
    ):
        raise UploadValidationError("The uploaded file is not valid CSV text.")

    try:
        rows = list(csv.reader(StringIO(decoded_content), strict=True))
    except csv.Error as error:
        raise UploadValidationError(
            "The uploaded CSV file is corrupt or malformed."
        ) from error
    if not rows or not rows[0] or not any(cell.strip() for cell in rows[0]):
        raise UploadValidationError("The uploaded CSV file is empty.")
    if any(len(row) != len(rows[0]) for row in rows):
        raise UploadValidationError("The uploaded CSV file is malformed.")

    return ValidatedUpload(filename=filename, content=content)
