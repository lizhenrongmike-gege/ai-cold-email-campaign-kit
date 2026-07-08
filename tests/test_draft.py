from lib.profile import load_profile
from lib.draft import ContactRecord, load_worklist, build_brief

PROFILE = "tests/fixtures/career_profile_sample.yaml"
WORKLIST = "tests/fixtures/worklist_sample.csv"


def test_load_worklist_reads_contact_record():
    rows = load_worklist(WORKLIST)
    assert len(rows) == 1
    r = rows[0]
    assert isinstance(r, ContactRecord)
    assert r.company == "Acme AI"
    assert r.role_title == "Founding Engineer"
    assert r.track == "ai_eng"
    assert r.fit_label == "strong"
    assert r.first_name == "Dana"
    assert r.email == "dana@acme.example"
    assert r.email_status == "Verified"
    assert r.email_catchall == "Not Catch-all"


def test_build_brief_lists_artifacts_and_grounds_role_person():
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    brief = build_brief(r, p)
    assert "Founding Engineer" in brief            # role named
    assert "Acme AI" in brief                      # company named
    assert "Dana Lee" in brief                     # person named
    assert "AgentTriage" in brief                  # the track's artifact is offered
    assert "https://github.com/example/agenttriage" in brief
    assert "link exactly ONE" in brief             # one-link, model-chooses instruction
    assert "LeadRank" not in brief                 # other track's artifact excluded
    assert "CEILINGS" in brief                     # ceiling passed to the model
    assert "AI agents for end-to-end test automation" in brief  # company hook
    assert "Seed" in brief                         # funding "why now" surfaced
