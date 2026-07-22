"""Offline integration test for run_draft's REAL default wiring.

Every other run_draft test (tests/test_draft_run.py) injects fakes for build_card/strategize_fn/
generate, so the production wiring inside run_draft itself — the `if build_card is None: ...`,
`if strategize_fn is None: ...`, `if generate is None: ...` blocks in lib/draft.py — is never
exercised by any test. This test closes that gap: it calls run_draft with none of those three
injected, so the real chain runs (build_signalcard -> render_bank -> strategize -> _persist_plan ->
build_writer_brief -> generate_note -> write_note), and only the three LLM leaf calls are
neutralized, by monkeypatching the attributes on the SOURCE modules that lib.draft's deferred
`from X import Y` statements read from at call time. lib.search.noop_search is left real (it makes
no live calls; it just returns {}), so this test makes no network/API calls.
web=False pins the offline noop_search so this stays true even when Vertex creds are in .env.
"""
import json

from lib.draft import run_draft


def _fake_distill(jd):
    return "owns the eval platform"


def _fake_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, person_available):
    assert "AgentTriage" in bank  # the real proof bank (render_bank) reached the Strategist
    return {
        "angle": "product_pain",
        "problem_frame": "signal -> pain -> usually costs",
        "chosen_proof": 0,
        "chosen_artifact": "AgentTriage",
        "bridge_line": "maps to X",
    }


def _fake_generate(framework, brief):
    return {"subject": "S", "body": "B"}


def test_run_draft_real_default_wiring(tmp_path, monkeypatch):
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    monkeypatch.setattr("lib.llm.strategist.strategize", _fake_strategize)
    monkeypatch.setattr("lib.llm.draft.generate_note", _fake_generate)

    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        web=False,
    )

    assert len(paths) == 1
    text = paths[0].read_text()
    assert "Subject: S" in text
    assert text.rstrip().endswith("B")

    # Proves the real build_signalcard -> render_bank -> strategize -> _persist_plan chain ran
    # coherently: the plan was validated against the real bank (chosen_proof=0, chosen_artifact=
    # "AgentTriage" both resolve against tests/fixtures/career_profile_sample.yaml) and persisted
    # by the real _persist_plan under the real track/slug path.
    plan_file = tmp_path / "ai_eng" / "plans" / "acme-ai.json"
    assert plan_file.exists()
    assert json.loads(plan_file.read_text())["angle"] == "product_pain"
