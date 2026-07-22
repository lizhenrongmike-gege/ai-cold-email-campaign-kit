import inspect
import lib.draft_client as dc


def test_push_builds_mime_and_never_sends():
    captured = {}

    def _drafter(mime_bytes):
        captured["raw"] = mime_bytes

    dc.push_gmail_draft("Sub line", "Body line", "jason@autosana.ai", drafter=_drafter)
    raw = captured["raw"].decode()
    assert "Sub line" in raw and "Body line" in raw and "jason@autosana.ai" in raw


def test_draft_client_still_has_no_send_path():
    src = inspect.getsource(dc).lower()
    for banned in ["def send", "smtp", ".send(", "send_message"]:
        assert banned not in src, f"draft_client must not send: found {banned!r}"
