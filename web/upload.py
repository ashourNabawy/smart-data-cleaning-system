"""Validation for uploaded customer data files."""

import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
from pathlib import Path
import threading
import time
import zipfile

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

_OLE_COMPOUND_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")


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
    """Validate an uploaded CSV/XLSX/XLS file and sanitize its filename."""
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
    extension = Path(filename).suffix.lower()
    if not filename or extension not in {".csv", ".xlsx", ".xls"}:
        raise UploadValidationError("Only CSV, XLSX, and XLS files are supported.")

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
            f"The file exceeds the {limit} upload limit."
        )
    if not content.strip():
        if extension == ".csv":
            raise UploadValidationError("The uploaded CSV file is empty.")
        raise UploadValidationError("The uploaded file is empty.")

    if extension == ".csv":
        _validate_csv_content(content)
    elif extension == ".xlsx":
        _validate_xlsx_content(content, max_bytes)
    elif not content.startswith(_OLE_COMPOUND_SIGNATURE):
        raise UploadValidationError("The XLS file content is invalid or unsupported.")

    return ValidatedUpload(filename=filename, content=content)


def _validate_csv_content(content):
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


def _validate_xlsx_content(content, max_bytes):
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            names = set(archive.namelist())
            if (
                "[Content_Types].xml" not in names
                or "xl/workbook.xml" not in names
            ):
                raise UploadValidationError(
                    "The XLSX file content is invalid or unsupported."
                )
            expanded_limit = min(max_bytes * 10, 100 * 1024 * 1024)
            if sum(item.file_size for item in archive.infolist()) > expanded_limit:
                raise UploadValidationError(
                    "The XLSX file expands beyond the allowed processing limit."
                )
            if archive.testzip() is not None:
                raise UploadValidationError("The XLSX file is corrupt.")
    except zipfile.BadZipFile as error:
        raise UploadValidationError(
            "The XLSX file content is invalid or unsupported."
        ) from error
