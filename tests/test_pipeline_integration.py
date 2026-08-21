"""Offline integration: run_draft's REAL default wiring (build_signalcard -> fallback_signals ->
render_bank -> strategize -> brief -> generate), only the LLM leaves faked. Zero network calls."""
import json
from lib.draft import run_draft


def _fake_distill(jd):
    return "own the eval platform"

def _fake_themes(record, jd_mandate, client=None, _offline=False):
    return ["evals", "agent reliability"]

def _fake_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, n_signals):
    assert "AgentTriage" in bank                    # real proof bank reached the Strategist
    assert "CANDIDATE SIGNALS" in card_prompt       # real flat card reached the Strategist
    assert n_signals >= 1
    return {"chosen_signal": 0, "problem_frame": "raised seed -> scaling -> usually strains ops",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}

def _fake_generate(framework, brief):
    assert "SIGN OFF AS" in brief
    return {"subject": "Question about Acme AI's evals", "body": "Hi Dana,\n...\nBest,\nTest User"}


def test_run_draft_real_default_wiring_offline(tmp_path, monkeypatch):
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    monkeypatch.setattr("lib.llm.themes.derive_themes", _fake_themes)
    monkeypatch.setattr("lib.llm.strategist.strategize", _fake_strategize)
    monkeypatch.setattr("lib.llm.draft.generate_note", _fake_generate)

    paths = run_draft("tests/fixtures/worklist_sample.csv",
                      "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", out_dir=tmp_path)
    assert len(paths) == 1
    text = paths[0]["path"].read_text()
    assert "Subject: Question about Acme AI's evals" in text
    plan = json.loads((tmp_path / "ai_eng" / "plans" / "acme-ai.json").read_text())
    assert plan["chosen_signal"] == 0
