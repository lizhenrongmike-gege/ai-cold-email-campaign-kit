from lib.profile import load_profile

FIX = "tests/fixtures/career_profile_sample.yaml"


def test_load_profile_parses_summaries_bullets_artifacts_ceilings():
    p = load_profile(FIX)
    assert p.summary("ai_eng").startswith("Early-career AI")
    bullets = p.bullets("ai_eng")
    assert bullets[0].claim.startswith("Built an agent")
    assert bullets[0].metric == "cut handle time 30%"
    assert "agent" in bullets[0].keywords
    arts = p.artifacts("ai_eng")
    assert arts[0].name == "AgentTriage"
    assert arts[0].url == "https://github.com/example/agenttriage"
    assert any("resume" in c for c in p.ceilings)
    assert p.artifacts("gtm_eng")[0].name == "LeadRank"
