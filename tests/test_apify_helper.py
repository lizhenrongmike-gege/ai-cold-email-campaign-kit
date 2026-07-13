import pytest

from lib.sources._apify import run_actor


def test_run_actor_posts_to_actor_endpoint_with_bearer_token(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"ok": 1}]

    def fake_post(url, params, headers, json, timeout):
        calls.append({"url": url, "params": params, "headers": headers,
                      "json": json, "timeout": timeout})
        return Response()

    monkeypatch.setattr("lib.sources._apify.requests.post", fake_post)

    rows = run_actor("acme~actor", {"maxResults": 1}, "secret-token")

    assert rows == [{"ok": 1}]
    assert calls[0]["url"] == (
        "https://api.apify.com/v2/acts/acme~actor/run-sync-get-dataset-items"
    )
    assert calls[0]["params"] == {"clean": "true"}
    assert calls[0]["headers"] == {"Authorization": "Bearer secret-token"}
    assert "secret-token" not in calls[0]["url"]
    assert "secret-token" not in str(calls[0]["params"])


def test_run_actor_raises_when_token_missing():
    with pytest.raises(RuntimeError):
        run_actor("acme~actor", {}, "")
