from lib.llm.draft import generate_note


class _Block:
    type = "text"
    text = '{"subject": "New-grad AI engineer interested in Founding Engineer @ Autosana", "body": "Hi Jason,\\n..."}'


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


def test_generate_note_returns_subject_and_body():
    client = _FakeClient()
    out = generate_note("FRAMEWORK TEXT", "BRIEF TEXT", client=client)
    assert out["subject"].startswith("New-grad AI engineer")
    assert out["body"].startswith("Hi Jason")


def test_generate_note_uses_opus_caches_framework_and_sends_brief():
    client = _FakeClient()
    generate_note("FRAMEWORK TEXT", "BRIEF TEXT", client=client)
    call = client.calls[0]
    assert call["model"] == "claude-opus-4-8"
    assert call["system"][0]["text"] == "FRAMEWORK TEXT"
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["messages"][0]["content"] == "BRIEF TEXT"
    assert call["output_config"]["format"]["type"] == "json_schema"
