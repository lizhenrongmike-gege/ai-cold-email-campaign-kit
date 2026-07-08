def test_framework_encodes_the_hard_rules():
    text = open("4-note-framework.md").read().lower()
    for needle in [
        "subject",            # subject formula present
        "interested in",      # honest self-describing subject pattern
        "one link",           # exactly one artifact link
        "never attach",       # no attachments
        "no impersonation",   # honesty guardrail
        "15 min",             # low-friction time ask
        "ceiling",            # grounding ceiling
    ]:
        assert needle in text, f"framework missing rule: {needle}"
