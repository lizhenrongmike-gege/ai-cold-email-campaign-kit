from lib.draft import load_worklist
from lib.enrich.signalcard import Signal, SignalCard, build_signalcard, fallback_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def _card(signals):
    return SignalCard(company="Acme AI", role_title="Applied AI Engineer", track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own the agent eval platform",
                      themes=["evals", "agent reliability"], signals=signals)


def test_to_prompt_renders_header_themes_and_numbered_signals():
    s = Signal(source_type="person_post", theme="evals", signal="posted flaky agent evals hurt",
               implication="eval tooling is the gap this hire fills", author="Dana Lee",
               date="2026-02", cite_quote="our agent evals are flaky", cite_url="https://x.com/d/1")
    p = _card([s]).to_prompt()
    assert "Acme AI" in p and "Applied AI Engineer" in p
    assert "CONTACT: Dana Lee" in p
    assert "ROLE MANDATE: own the agent eval platform" in p
    assert "ROLE THEMES: evals" in p
    assert "[0] person_post" in p and "theme: evals" in p
    assert "SIGNAL" in p and "IMPLICATION" in p
    assert 'CITE' in p and "our agent evals are flaky" in p and "https://x.com/d/1" in p


def test_to_prompt_empty_signals_is_honest():
    p = _card([]).to_prompt()
    assert "(no signals gathered)" in p          # honest, not a crash
    assert "ROLE MANDATE" in p


def test_fallback_signals_from_funding_and_build():
    sigs = fallback_signals(REC, jd_mandate="own the agent eval platform")
    assert sigs, "fixture has funding/what_they_build -> at least one signal"
    assert all(s.source_type == "web" for s in sigs)
    # a funding signal exists when the record has latest_funding
    if REC.latest_funding.strip():
        assert any("fund" in s.theme.lower() or "scale" in s.theme.lower() for s in sigs)


def test_fallback_signals_never_fabricates_when_bare():
    bare = type(REC)(company="X", role_title="Eng", track="ai_eng")   # all curated facts empty
    assert fallback_signals(bare) == []


def test_build_signalcard_v2_assembles_from_boundaries():
    card = build_signalcard(
        REC,
        distill=lambda jd: "own the agent eval platform",
        derive_themes=lambda rec, mandate: ["evals", "agent reliability"],
        gather_signals=lambda rec, mandate, themes: fallback_signals(rec, mandate, themes),
    )
    assert card.company == REC.company
    assert card.role_title == REC.role_title
    assert card.contact_name.startswith(REC.first_name)
    assert card.jd_mandate == "own the agent eval platform"
    assert card.themes == ["evals", "agent reliability"]
    assert isinstance(card.signals, list)
    p = card.to_prompt()
    assert "ROLE THEMES: evals" in p
