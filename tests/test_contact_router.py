from lib.llm.contact_router import route_contact, _DEFAULT


class _Msg:
    def __init__(self, text):
        self.content = [type("B", (), {"type": "text", "text": text})()]


class _Client:
    def __init__(self, text):
        self._text = text
        self.messages = self
    def create(self, **kw):
        return _Msg(self._text)


def test_route_contact_parses_json():
    text = ('{"target_function": "engineering", "target_titles": ["Head of Engineering"], '
            '"seniority_hint": "head_vp", "confidence": "high"}')
    out = route_contact("Applied AI Engineer", "ai_eng", "Report to the Head of Engineering.",
                        client=_Client(text))
    assert out["target_function"] == "engineering"
    assert out["target_titles"] == ["Head of Engineering"]
    assert out["confidence"] == "high"


def test_route_contact_malformed_returns_low_confidence_default():
    out = route_contact("X", "ai_eng", "some jd", client=_Client("not json"))
    assert out == _DEFAULT


def test_route_contact_empty_jd_skips_call():
    # empty JD -> deterministic default, no client needed
    assert route_contact("X", "ai_eng", "   ") == _DEFAULT
