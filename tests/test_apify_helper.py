import pytest
import requests

from lib.sources import _apify
from lib.sources._apify import run_actor


class _R:
    """A response carrying a status_code, for exercising the retry helper directly."""
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


def test_request_retries_on_timeout_then_succeeds(monkeypatch):
    calls = []

    def fake_get(url, headers=None, timeout=None, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise requests.Timeout("read timed out")     # the exact failure that lost LinkedIn
        return _R(200, {"ok": 1})

    monkeypatch.setattr("lib.sources._apify.requests.get", fake_get)
    monkeypatch.setattr("lib.sources._apify.time.sleep", lambda _s: None)
    assert _apify._request("GET", "https://x", headers={}, stage="t").json() == {"ok": 1}
    assert len(calls) == 2                                # retried once, then succeeded


def test_request_retries_on_5xx_then_succeeds(monkeypatch):
    seq = iter([503, 200])
    monkeypatch.setattr("lib.sources._apify.requests.get", lambda url, **kw: _R(next(seq)))
    monkeypatch.setattr("lib.sources._apify.time.sleep", lambda _s: None)
    assert _apify._request("GET", "https://x", headers={}, stage="t").status_code == 200


def test_request_does_not_retry_hard_4xx(monkeypatch):
    calls = []
    monkeypatch.setattr("lib.sources._apify.requests.get",
                        lambda url, **kw: (calls.append(1), _R(401))[1])
    resp = _apify._request("GET", "https://x", headers={}, stage="t")
    assert resp.status_code == 401 and len(calls) == 1   # auth/quota fail fast, no retry


def test_request_raises_after_exhausting_transient_retries(monkeypatch):
    monkeypatch.setattr("lib.sources._apify.requests.get",
                        lambda url, **kw: (_ for _ in ()).throw(requests.ConnectionError("down")))
    monkeypatch.setattr("lib.sources._apify.time.sleep", lambda _s: None)
    with pytest.raises(RuntimeError):
        _apify._request("GET", "https://x", headers={}, stage="t")


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_run_actor_starts_polls_and_fetches_keeping_token_in_header(monkeypatch):
    posts, gets = [], []

    def fake_post(url, headers, json, timeout):
        posts.append({"url": url, "headers": headers, "json": json})
        # run already succeeded on start -> no polling needed
        return _Resp({"data": {"id": "run1", "defaultDatasetId": "ds1", "status": "SUCCEEDED"}})

    def fake_get(url, headers, timeout, params=None):
        gets.append({"url": url, "params": params})
        return _Resp([{"ok": 1}])  # dataset items

    monkeypatch.setattr("lib.sources._apify.requests.post", fake_post)
    monkeypatch.setattr("lib.sources._apify.requests.get", fake_get)

    rows = run_actor("acme~actor", {"maxResults": 1}, "secret-token")

    assert rows == [{"ok": 1}]
    # start uses the async /runs endpoint, not run-sync
    assert posts[0]["url"] == "https://api.apify.com/v2/acts/acme~actor/runs"
    assert posts[0]["headers"] == {"Authorization": "Bearer secret-token"}
    # dataset fetch used clean=true
    assert gets[0]["url"] == "https://api.apify.com/v2/datasets/ds1/items"
    assert gets[0]["params"]["clean"] == "true"
    # token never leaks into a URL
    for call in posts + gets:
        assert "secret-token" not in call["url"]


def test_run_actor_raises_when_token_missing():
    with pytest.raises(RuntimeError):
        run_actor("acme~actor", {}, "")
