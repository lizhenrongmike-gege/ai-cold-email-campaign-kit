import inspect
from pathlib import Path

import lib.draft_client as dc


def test_draft_client_has_no_send_path():
    src = inspect.getsource(dc).lower()
    for banned in ["def send", "smtp", ".send(", "send_message"]:
        assert banned not in src, f"draft_client must not send: found {banned!r}"


def test_write_note_writes_subject_and_body(tmp_path):
    path = dc.write_note(tmp_path, "ai_eng", "Autosana", "Sub", "Body here", {"to": "jason@autosana.ai"})
    assert path.exists()
    text = path.read_text()
    assert "Sub" in text and "Body here" in text and "jason@autosana.ai" in text
    assert Path(path).parent.name == "notes"
