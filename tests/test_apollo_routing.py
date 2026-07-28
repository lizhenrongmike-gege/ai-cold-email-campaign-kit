from lib.apollo_client import emp_int, route_target, function_titles, rank_people, seniorities_for


def test_emp_int_parses_varied_formats():
    assert emp_int("58") == 58
    assert emp_int("1,001 to 5,000") == 1001
    assert emp_int("10,000+") == 10000
    assert emp_int("") is None and emp_int(None) is None
    assert emp_int(42) == 42


def test_route_target_by_size_and_founding_title():
    assert route_target(8, "Applied AI Engineer") == "founder"          # tiny -> founder
    assert route_target(63, "Growth Marketer") == "function"            # mid -> function head
    assert route_target(420, "Sales Engineer") == "skip"                # too big -> skip
    assert route_target(200, "Founding Engineer") == "founder"          # "Founding" overrides size
    assert route_target(None, "AI Engineer") == "function"              # unknown size -> function


def test_function_titles_track_specific():
    ai = " ".join(function_titles("ai_eng")).lower()
    assert "engineer" in ai and "cto" in ai
    gtm = " ".join(function_titles("gtm_eng")).lower()
    assert "growth" in gtm or "marketing" in gtm
    assert "engineer" not in gtm                       # gtm filter must not pull engineers


def test_rank_people_puts_right_function_on_top():
    people = [
        {"title": "Director of Sales"},
        {"title": "Head of Engineering"},
        {"title": "VP of Customer Success"},
    ]
    assert rank_people(people, "ai_eng", "function")[0]["title"] == "Head of Engineering"
    gtm = [{"title": "Head of Growth"}, {"title": "Staff Engineer"}]
    assert rank_people(gtm, "gtm_eng", "function")[0]["title"] == "Head of Growth"


def test_seniorities_for_buckets():
    assert "founder" in seniorities_for("founder")
    assert "director" in seniorities_for("function")


def test_route_target_founding_word_not_foundational():
    assert route_target(500, "Foundational AI Researcher") == "skip"   # >100, not a founder role
    assert route_target(8, "Founding Engineer") == "founder"


def test_rank_people_no_substring_collisions():
    # The matcher must not let a keyword match a PREFIX of a longer word: 'cro' ⊄ 'Cross-functional',
    # 'sales' ⊄ 'Salesforce'. Assert _score directly so this fails if _kw_matches regresses to `kw in t`.
    from lib.apollo_client import _score, _RANK_FUNCTION
    assert _score("Head of Cross-functional Programs", _RANK_FUNCTION["gtm_eng"]) == 0
    assert _score("Salesforce Developer", _RANK_FUNCTION["ai_eng"]) == 0
    # legitimate whole-word / multi-word-prefix matches still score:
    assert _score("Head of Growth", _RANK_FUNCTION["gtm_eng"]) == 100
    assert _score("Head of Engineering", _RANK_FUNCTION["ai_eng"]) == 90


from lib.apollo_client import resolve_org


def _org(name, dom, emp=None, li=""):
    return {"id": name, "name": name, "primary_domain": dom,
            "estimated_num_employees": emp, "linkedin_url": li}


def test_resolve_prefers_domain_match():
    orgs = [_org("Nooks Investment", ""), _org("Nooks", "nooks.ai", 90, "li")]
    assert resolve_org("nooks.ai", "Nooks", orgs)["primary_domain"] == "nooks.ai"


def test_resolve_slug_stem_when_no_row_domain():
    # no row domain (Ashby): stem 'nooks' matches nooks.ai; investment (no domain) loses
    orgs = [_org("Nooks Investment", ""), _org("Nooks", "nooks.ai", 90, "li")]
    assert resolve_org("", "Nooks", orgs)["primary_domain"] == "nooks.ai"


def test_resolve_ambiguous_stem_returns_none():
    # two real same-stem orgs, no row domain to disambiguate -> SKIP, don't guess
    orgs = [_org("Doss", "doss.com", 40, "li"), _org("Doss", "doss.io", 55, "li")]
    assert resolve_org("", "Doss", orgs) is None


def test_resolve_no_match_returns_none():
    assert resolve_org("", "Nooks", []) is None
    assert resolve_org("", "Nooks", [_org("Wholly Different", "other.com")]) is None


def test_resolve_decisive_richness_winner_among_stem_hits():
    # two same-stem orgs, no row domain: the decisively richer one (>=2x employees) is chosen
    orgs = [_org("Nooks", "nooks.ai", 90, "li"), _org("Nooks", "nooks.co", 3)]
    assert resolve_org("", "Nooks", orgs)["primary_domain"] == "nooks.ai"
