import json
from lib.enrich.posts import Post
from lib.enrich.filter import filter_signals
from lib.enrich.signalcard import Signal


class _Block:
    type = "text"
    text = json.dumps([
        {"source_type": "person_post", "theme": "evals", "signal": "founder posted evals are flaky",
         "implication": "eval tooling is the gap this hire fills", "author": "Dana Lee",
         "date": "2026-02", "cite_quote": "our agent evals are flaky",
         "cite_url": "https://x/1", "corroboration": 2},
        {"source_type": "web", "theme": "funding", "signal": "raised seed",
         "implication": "scaling", "cite_url": "https://tc/acme", "corroboration": 1},
    ])


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self): self.calls = []
    class _M:
        def __init__(self, o): self.o = o
        def create(self, **k): self.o.calls.append(k); return _Resp()
    @property
    def messages(self): return _FakeClient._M(self)


def _posts():
    return [Post(text="agent evals are flaky", author="Dana Lee",
                 url="https://x/1", date="2026-02", source="person_linkedin"),
            Post(text="Acme raised a seed round", url="https://tc/acme", source="web")]


def test_filter_returns_typed_signals_capped():
    c = _FakeClient()
    sigs = filter_signals("Applied AI Engineer", "own evals", ["evals", "funding"], _posts(), client=c)
    assert all(isinstance(s, Signal) for s in sigs)
    assert len(sigs) == 2 and len(sigs) <= 4
    assert sigs[0].source_type == "person_post" and sigs[0].corroboration == 2
    assert sigs[0].cite_quote == "our agent evals are flaky"
    # role + themes + posts all reached Haiku
    payload = c.calls[0]["messages"][0]["content"]
    assert "Applied AI Engineer" in payload and "evals" in payload and "agent evals are flaky" in payload
    assert c.calls[0]["model"] == "claude-haiku-4-5"


def test_filter_empty_posts_returns_empty_without_calling():
    c = _FakeClient()
    assert filter_signals("R", "m", ["t"], [], client=c) == []
    assert c.calls == []


def test_filter_malformed_json_degrades_to_empty():
    class _BadBlock:
        type = "text"; text = "not json"
    class _BadResp:
        content = [_BadBlock()]
    class _BadClient:
        class _M:
            def create(self, **k): return _BadResp()
        @property
        def messages(self): return _BadClient._M()
    assert filter_signals("R", "m", ["t"], _posts(), client=_BadClient()) == []
