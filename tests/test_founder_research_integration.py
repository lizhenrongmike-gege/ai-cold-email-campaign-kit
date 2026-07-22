"""End-to-end: with web=True (+ Vertex creds set and the Vertex leaves monkeypatched), founder
research flows through the REAL build_signalcard wiring into the SignalCard the Strategist sees;
with web=False, no live search is attempted. No network/API calls — distill_jd_mandate, the two
Vertex leaves, and the injected strategize/generate are all faked. NOTE: tests/fixtures/
worklist_sample.csv row 0 HAS jd_text (~108 chars), so build_signalcard WILL call distill_jd_mandate
unless it is monkeypatched — both tests below do so."""
from lib.draft import run_draft


def _plan(names):
    return {"angle": "person", "problem_frame": "signal -> pain -> usually costs",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps to X"}


def _fake_generate(framework, brief):
    return {"subject": "S", "body": "B"}


def _fake_distill(jd):      # neutralize the real Haiku call (fixture row has jd_text)
    return "owns the eval platform"


def test_founder_research_reaches_strategist(tmp_path, monkeypatch):
    from lib import search as search_mod
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")   # so vertex_search passes its own config-gate
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    monkeypatch.setattr(search_mod, "_raw_vertex_search",
                        lambda q: [{"title": "Dana on evals", "snippet": "evals are broken",
                                    "url": "https://x.com/dana/1"}])
    monkeypatch.setattr(search_mod, "_extract_enrichment",
                        lambda c, p, hits, client=None: {
                            "person_recent_signal": "argues agent evals are broken",
                            "sources": {"person_recent_signal": hits[0]["url"]}})

    seen = {}

    def capture_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, person_available):
        seen["card"] = card_prompt
        seen["person_available"] = person_available
        return _plan(artifact_names)

    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        cap=1,
        web=True,
        strategize_fn=capture_strategize,
        generate=_fake_generate,
    )

    assert paths
    assert seen["person_available"] is True
    assert "argues agent evals are broken" in seen["card"]
    assert "SOURCES: person_recent_signal" in seen["card"]


def test_no_web_makes_no_live_search(tmp_path, monkeypatch):
    from lib import search as search_mod
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    called = []
    monkeypatch.setattr(search_mod, "_raw_vertex_search", lambda q: called.append(q) or [])

    seen = {}

    def capture_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, person_available):
        seen["person_available"] = person_available
        return {"angle": "product_pain", "problem_frame": "s -> p -> usually",
                "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "b"}

    run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        cap=1,
        web=False,
        strategize_fn=capture_strategize,
        generate=_fake_generate,
    )

    assert called == []                       # noop path: no live search
    assert seen["person_available"] is False  # no person signal without web
