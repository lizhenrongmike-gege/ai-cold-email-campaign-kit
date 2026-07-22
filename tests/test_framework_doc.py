def test_framework_encodes_the_hard_rules():
    text = open("4-note-framework.md").read().lower()
    for needle in [
        "subject",            # subject guidance present
        "angle",              # angle-matched subject
        "product_pain", "growth_signal", "person",   # the three hook patterns
        "consequence",        # the signal -> pain -> consequence shape
        "one link", "never attach",                  # link, no attachment
        "no impersonation",   # honesty
        "ceiling",            # grounding
    ]:
        assert needle in text, f"framework missing rule: {needle}"
