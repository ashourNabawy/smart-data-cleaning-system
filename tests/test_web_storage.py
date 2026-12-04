from types import SimpleNamespace

from web.storage import ResultStore


def _result(processing_id):
    return SimpleNamespace(processing_id=processing_id)


def test_result_store_evicts_oldest_entry_when_full():
    store = ResultStore(max_results=1, ttl_seconds=60)
    first = _result("a" * 32)
    second = _result("b" * 32)

    store.add("owner", first)
    store.add("owner", second)

    assert store.get("owner", first.processing_id) is None
    assert store.get("owner", second.processing_id) is second


def test_result_store_expires_entries(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("web.storage.time.monotonic", lambda: now[0])
    store = ResultStore(max_results=2, ttl_seconds=5)
    result = _result("c" * 32)
    store.add("owner", result)

    now[0] = 105.0

    assert store.get("owner", result.processing_id) is None


def test_result_store_rejects_malformed_identifiers_and_other_owners():
    store = ResultStore()
    result = _result("d" * 32)
    store.add("owner", result)

    assert store.get("owner", "../../requirements.txt") is None
    assert store.get("another-owner", result.processing_id) is None


def test_purge_expired_removes_results_immediately(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("web.storage.time.monotonic", lambda: now[0])
    store = ResultStore(max_results=2, ttl_seconds=5)
    result = _result("e" * 32)
    store.add("owner", result)

    now[0] = 106.0

    assert store.purge_expired() == 1
    assert store.get("owner", result.processing_id) is None
