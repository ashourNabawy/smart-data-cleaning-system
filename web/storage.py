"""Bounded in-memory storage for session-owned processing results."""

from dataclasses import dataclass
import re
import threading
import time


_PROCESSING_ID_PATTERN = re.compile(r"[a-f0-9]{32}")


@dataclass
class _StoredResult:
    owner_id: str
    result: object
    created_at: float


class ResultStore:
    """Keep only short-lived output data and enforce session ownership."""

    def __init__(self, max_results=20, ttl_seconds=3600):
        if max_results < 1 or ttl_seconds <= 0:
            raise ValueError("Result storage limits must be positive.")
        self.max_results = max_results
        self.ttl_seconds = ttl_seconds
        self._results = {}
        self._lock = threading.Lock()

    def _remove_expired(self, now):
        expired_ids = [
            processing_id
            for processing_id, entry in self._results.items()
            if now - entry.created_at >= self.ttl_seconds
        ]
        for processing_id in expired_ids:
            del self._results[processing_id]

    def purge_expired(self):
        """Remove expired results immediately and return the removed count."""
        now = time.monotonic()
        with self._lock:
            expired_ids = [
                processing_id
                for processing_id, entry in self._results.items()
                if now - entry.created_at >= self.ttl_seconds
            ]
            for processing_id in expired_ids:
                del self._results[processing_id]
            return len(expired_ids)

    def add(self, owner_id, result):
        """Store a result and evict expired or oldest entries when bounded."""
        now = time.monotonic()
        with self._lock:
            self._remove_expired(now)
            while len(self._results) >= self.max_results:
                oldest_id = min(
                    self._results,
                    key=lambda key: self._results[key].created_at,
                )
                del self._results[oldest_id]
            self._results[result.processing_id] = _StoredResult(
                owner_id=owner_id,
                result=result,
                created_at=now,
            )

    def get(self, owner_id, processing_id):
        """Return a result only when its ID and owning session are valid."""
        if not isinstance(processing_id, str) or not _PROCESSING_ID_PATTERN.fullmatch(
            processing_id
        ):
            return None

        now = time.monotonic()
        with self._lock:
            self._remove_expired(now)
            entry = self._results.get(processing_id)
            if entry is None or entry.owner_id != owner_id:
                return None
            return entry.result
