from lib.profile import load_profile
from lib.draft import ContactRecord, load_worklist, select_artifact, build_brief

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


def test_select_artifact_picks_best_keyword_overlap():
    p = load_profile(PROFILE)
    art = select_artifact(p, "ai_eng", "Founding Engineer, AI agents", ["agent", "eval"])
    assert art.name == "AgentTriage"


def test_build_brief_is_grounded_and_names_role_person_one_artifact():
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    art = select_artifact(p, r.track, r.role_title, r.what_they_build.split())
    brief = build_brief(r, p, art)
    assert "Founding Engineer" in brief            # role named
    assert "Acme AI" in brief                      # company named
    assert "Dana Lee" in brief                     # person named
    assert "AgentTriage" in brief                  # exactly one artifact
    assert "https://github.com/example/agenttriage" in brief
    assert "LeadRank" not in brief                 # not the other track's artifact
    assert "CEILINGS" in brief                     # ceiling passed to the model
    assert "AI agents for end-to-end test automation" in brief  # company hook
    assert "Seed" in brief                         # funding "why now" surfaced
