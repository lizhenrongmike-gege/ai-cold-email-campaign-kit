import lib.sources.ashby_slugs as slugmod
from lib.sources.ashby_slugs import load_slugs, _FALLBACK


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code != 200:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_load_slugs_normalizes_and_dedupes(monkeypatch):
    monkeypatch.setattr(slugmod.requests, "get",
                        lambda url, timeout: _Resp(["Ramp", "ramp", " Linear ", "", "notion"]))
    out = load_slugs()
    assert out == ["ramp", "linear", "notion"]


def test_load_slugs_falls_back_on_error(monkeypatch):
    def boom(url, timeout):
        raise RuntimeError("network down")
    monkeypatch.setattr(slugmod.requests, "get", boom)
    assert load_slugs() == list(_FALLBACK)


def test_load_slugs_reads_dict_shaped_payload(monkeypatch):
    monkeypatch.setattr(slugmod.requests, "get",
                        lambda url, timeout: _Resp({"companies": ["Ramp", "ramp", "linear"]}))
    assert load_slugs() == ["ramp", "linear"]


def test_load_slugs_falls_back_on_non_list_non_dict_json(monkeypatch):
    monkeypatch.setattr(slugmod.requests, "get", lambda url, timeout: _Resp(12345))
    assert load_slugs() == list(_FALLBACK)
