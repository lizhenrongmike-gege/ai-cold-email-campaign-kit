from lib.draft import load_worklist
from lib.enrich.signalcard import SignalCard, build_signalcard

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def _distill(jd):            # fake Haiku
    return "owns the AI agent eval + test-automation platform"


def test_build_signalcard_from_row_and_jd():
    card = build_signalcard(REC, distill=_distill, search=lambda c, p: {})
    assert card.company == "Acme AI"
    assert card.value_prop == "AI agents for end-to-end test automation"
    assert "team 4" in card.stage and "S25" in card.stage and "Seed" in card.stage
    assert card.jd_mandate.startswith("owns the AI agent eval")
    assert card.product_friction == "" and card.person_recent_signal == ""   # empty is fine
    p = card.to_prompt()
    assert "ROLE MANDATE" in p and "(none observed)" in p                     # empty rendered honestly


def test_build_signalcard_merges_search_enrichment():
    def _search(company, person):
        return {"person_recent_signal": "posted on flaky agent evals",
                "sources": {"person_recent_signal": "https://x.com/danalee/status/1"}}
    card = build_signalcard(REC, distill=_distill, search=_search)
    assert card.person_recent_signal == "posted on flaky agent evals"
    assert card.sources["person_recent_signal"].startswith("https://x.com")


def test_to_prompt_lists_sourced_fields():
    def _search(company, person):
        return {"person_recent_signal": "argues agent evals are broken",
                "sources": {"person_recent_signal": "https://x.com/danalee/status/1"}}
    card = build_signalcard(REC, distill=_distill, search=_search)
    p = card.to_prompt()
    assert "SOURCES: person_recent_signal" in p


def test_to_prompt_omits_sources_when_empty():
    card = build_signalcard(REC, distill=_distill, search=lambda c, p: {})
    assert "SOURCES:" not in card.to_prompt()
