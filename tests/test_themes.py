from lib.draft import load_worklist
from lib.llm import themes as T

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]   # track ai_eng


class _Block:
    type = "text"; text = "model evaluation harness, latency optimization"


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self): self.calls = []
    class _M:
        def __init__(self, o): self.o = o
        def create(self, **k): self.o.calls.append(k); return _Resp()
    @property
    def messages(self): return _FakeClient._M(self)


def test_backbone_present_and_haiku_sharpens():
    c = _FakeClient()
    out = T.derive_themes(REC, "build the agent eval platform", client=c)
    assert set(T.BACKBONE["ai_eng"]).issubset(set(out))          # backbone always present
    assert "model evaluation harness" in out                      # haiku-added theme merged
    assert c.calls[0]["model"] == "claude-haiku-4-5"
    assert len(out) == len(set(out))                              # deduped


def test_no_client_returns_backbone_only():
    out = T.derive_themes(REC, "", client=None, _offline=True)
    assert out == T.BACKBONE["ai_eng"]
