from lib.llm.normalize import distill_jd_mandate


class _Block:
    type = "text"
    text = "owns lead routing and funnel instrumentation from scratch"


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self):
        self.calls = []

    class _Messages:
        def __init__(self, outer):
            self.outer = outer

        def create(self, **kwargs):
            self.outer.calls.append(kwargs)
            return _Resp()

    @property
    def messages(self):
        return _FakeClient._Messages(self)


def test_distill_returns_one_line_and_uses_haiku():
    c = _FakeClient()
    out = distill_jd_mandate("Long JD text about owning the funnel...", client=c)
    assert out == "owns lead routing and funnel instrumentation from scratch"
    assert c.calls[0]["model"] == "claude-haiku-4-5"
    assert "Long JD text" in c.calls[0]["messages"][0]["content"]
