import pytest
import lib.apollo_client as ac


def test_post_injects_and_parses():
    seen = {}
    def fake(path, payload, token):
        seen["path"], seen["payload"], seen["token"] = path, payload, token
        return {"ok": True}
    out = ac._post("/api/v1/x", {"a": 1}, post=fake)
    assert out == {"ok": True}
    assert seen["path"] == "/api/v1/x" and seen["payload"] == {"a": 1}


def test_post_retries_then_raises(monkeypatch):
    monkeypatch.setattr(ac.time, "sleep", lambda *_: None)
    calls = {"n": 0}
    class Boom(Exception):
        pass
    def flaky(path, payload, token):
        calls["n"] += 1
        raise ac.RateLimited()
    with pytest.raises(ac.RateLimited):
        ac._post("/x", {}, post=flaky)
    assert calls["n"] == 3          # 3 attempts then give up


def test_require_key_errors_when_missing(monkeypatch):
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        ac._require_key()
