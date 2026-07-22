from lib.llm.normalize import distill_jd_mandate, extract_enrichment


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


class _MalformedJsonBlock:
    type = "text"
    text = "{not valid}"


class _MalformedJsonResp:
    content = [_MalformedJsonBlock()]


class _FakeClientMalformedJson:
    def __init__(self):
        self.calls = []

    class _Messages:
        def __init__(self, outer):
            self.outer = outer

        def create(self, **kwargs):
            self.outer.calls.append(kwargs)
            return _MalformedJsonResp()

    @property
    def messages(self):
        return _FakeClientMalformedJson._Messages(self)


def test_extract_sends_founder_voice_prompt():
    c = _FakeClient()      # its create() records kwargs and returns "owns lead routing..."
    hits = [{"title": "t", "snippet": "s", "url": "https://x.com/d/1"}]
    extract_enrichment("Acme AI", "Dana Lee", hits, client=c)
    sys_text = c.calls[0]["system"][0]["text"]
    assert "person_recent_signal" in sys_text
    assert "own recent public" in sys_text.lower()       # founder's own voice, not company news
    assert "person_built" in sys_text
    assert "never fabricate" in sys_text.lower()


def test_extract_enrichment_returns_empty_dict_on_malformed_json():
    # Braces are present (so the find/rfind slice is non-empty) but the slice isn't valid JSON —
    # extract_enrichment must not let json.JSONDecodeError escape; it should degrade to {}.
    c = _FakeClientMalformedJson()
    hits = [{"title": "t", "snippet": "s", "url": "https://example.com"}]
    out = extract_enrichment("Acme AI", "Dana Lee", hits, client=c)
    assert out == {}
