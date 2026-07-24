from lib.profile import load_profile
from lib.draft import ContactRecord, load_worklist, render_bank, build_writer_brief

PROFILE = "tests/fixtures/career_profile_sample.yaml"
WORKLIST = "tests/fixtures/worklist_sample.csv"


def test_load_worklist_reads_contact_record():
    rows = load_worklist(WORKLIST)
    r = rows[0]
    assert isinstance(r, ContactRecord)
    assert r.company == "Acme AI"
    assert r.role_title == "Founding Engineer"
    assert r.track == "ai_eng"
    assert r.email == "dana@acme.example"


def test_render_bank_numbers_bullets_and_lists_artifacts():
    p = load_profile(PROFILE)
    text, names, n = render_bank(p, "ai_eng")
    assert "[0]" in text and "AgentTriage" in text and "CEILINGS" in text
    assert names == ["AgentTriage", "NoLinkProof"]
    assert n == 1
    assert "LeadRank" not in text            # other track excluded


def test_build_writer_brief_resolves_proof_and_artifact():
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    plan = {"angle": "product_pain", "problem_frame": "signal->pain->cost",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps to X"}
    brief = build_writer_brief(plan, r, p)
    assert "Founding Engineer @ Acme AI" in brief
    assert "signal->pain->cost" in brief                 # the frame is handed to the writer
    assert "automates support triage" in brief           # the resolved proof
    assert "https://github.com/example/agenttriage" in brief   # the one link
    assert "never attach" in brief.lower()
    assert "CEILINGS" in brief


def test_render_bank_handles_unlinked_artifact():
    p = load_profile(PROFILE)
    bank, names, n = render_bank(p, "ai_eng")
    assert "AgentTriage" in bank
    # an unlinked artifact is an equal citizen: it appears in the RENDERED bank, not just the name list
    assert "NoLinkProof" in names          # fixture adds an unlinked artifact
    assert "NoLinkProof" in bank           # ...and it is actually rendered, not filtered out
    assert "— \n" not in bank and "—  —" not in bank   # no empty-url artifacts left dangling
