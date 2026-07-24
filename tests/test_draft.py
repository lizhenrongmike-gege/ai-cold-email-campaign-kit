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
    from lib.enrich.signalcard import Signal, SignalCard
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    card = SignalCard(company=r.company, role_title=r.role_title, track=r.track,
                      contact_name="Dana Lee", contact_title=r.person_title, is_founder=r.is_founder,
                      jd_mandate="own evals", themes=["evals"],
                      signals=[Signal(source_type="person_post", theme="evals",
                                      signal="posted evals are flaky", implication="eval gap",
                                      author="Dana Lee", cite_quote="evals are flaky",
                                      cite_url="https://x.com/d/1")])
    plan = {"chosen_signal": 0, "problem_frame": "signal->pain->cost",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps to X"}
    brief = build_writer_brief(plan, r, p, card)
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


def test_build_writer_brief_v2_carries_cite_and_signoff():
    from lib.profile import load_profile
    from lib.draft import build_writer_brief, load_worklist
    from lib.enrich.signalcard import Signal, SignalCard
    prof = load_profile("tests/fixtures/career_profile_sample.yaml")
    rec = load_worklist("tests/fixtures/worklist_sample.csv")[0]
    card = SignalCard(company=rec.company, role_title=rec.role_title, track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own evals", themes=["evals"],
                      signals=[Signal(source_type="person_post", theme="evals",
                                      signal="posted evals are flaky", implication="eval gap",
                                      author="Dana Lee", cite_quote="evals are flaky",
                                      cite_url="https://x.com/d/1")])
    plan = {"chosen_signal": 0, "problem_frame": "evals flaky -> trust gap",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}
    brief = build_writer_brief(plan, rec, prof, card)
    assert "GREET: Dana Lee" in brief or "Dana Lee" in brief
    assert "CITE" in brief and "evals are flaky" in brief and "https://x.com/d/1" in brief
    assert "SIGN OFF AS: Test User" in brief
    assert "IDENTITY" in brief or rec.role_title in brief


def test_build_writer_brief_unlinked_proof_has_no_link_line():
    from lib.profile import load_profile
    from lib.draft import build_writer_brief, load_worklist
    from lib.enrich.signalcard import Signal, SignalCard
    prof = load_profile("tests/fixtures/career_profile_sample.yaml")
    rec = load_worklist("tests/fixtures/worklist_sample.csv")[0]
    card = SignalCard(company=rec.company, role_title=rec.role_title, track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own evals", themes=["evals"], signals=[
                          Signal(source_type="web", theme="funding/scale",
                                 signal="raised seed", implication="scaling")])
    # NoLinkProof is index? use the artifact with no url
    names = [a.name for a in prof.artifacts("ai_eng")]
    idx = names.index("NoLinkProof")
    # choose a bullet index valid for ai_eng
    plan = {"chosen_signal": 0, "problem_frame": "x -> y", "chosen_proof": 0,
            "chosen_artifact": "NoLinkProof", "bridge_line": "b"}
    brief = build_writer_brief(plan, rec, prof, card)
    assert "LINK" not in brief.upper().split("SIGN OFF")[0] or "no link" in brief.lower()
