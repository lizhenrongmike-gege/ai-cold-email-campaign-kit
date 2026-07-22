import json
from lib.draft import run_draft
from lib.enrich.signalcard import SignalCard


def _fake_card(record):
    return SignalCard(company=record.company, role_title=record.role_title, track=record.track,
                      value_prop=record.what_they_build, stage="team 4, S25, Seed",
                      why_now="Seed (2025-05-01)", jd_mandate="owns the eval platform")


def _fake_strategize(strategy, card_prompt, bank, names, n, person_available):
    assert "AgentTriage" in bank            # the real bank reached the Strategist
    return {"angle": "product_pain", "problem_frame": "signal -> pain -> usually costs",
            "chosen_proof": 0, "chosen_artifact": names[0], "bridge_line": "maps to X"}


def _fake_generate(framework, brief):
    assert "Founding Engineer @ Acme AI" in brief
    return {"subject": "Agent-eval engineer interested in Founding Engineer @ Acme AI",
            "body": "Hi Dana, quick note about your agent eval platform."}


def test_run_draft_enrich_strategize_write(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card,
        strategize_fn=_fake_strategize,
        generate=_fake_generate,
    )
    assert len(paths) == 1
    assert "Founding Engineer @ Acme AI" in paths[0].read_text()
    plan_file = tmp_path / "ai_eng" / "plans" / "acme-ai.json"
    assert plan_file.exists()
    assert json.loads(plan_file.read_text())["angle"] == "product_pain"


def test_run_draft_pushes_gmail_when_push_given(tmp_path):
    pushed = []
    run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
        push=lambda subject, body, to: pushed.append((subject, to)),
    )
    assert pushed and pushed[0][1] == "dana@acme.example"


def test_run_draft_respects_cap(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md", strategy_path="4-strategy.md",
        out_dir=tmp_path, cap=0,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
    )
    assert paths == []
