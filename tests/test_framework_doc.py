def test_framework_requires_complete_application_shape():
    doc = open("4-note-framework.md").read().lower()
    assert "greeting" in doc and "hi <greet" in doc
    assert "identity" in doc and "interested in the exact role" in doc
    assert "sign off as" in doc or "sign-off" in doc
    assert "at most one link" in doc
    assert "source-attributed" in doc
    assert "no impersonation" in doc         # guardrail stays pinned
    assert "ceiling" in doc                  # CEILINGS guardrail stays pinned
