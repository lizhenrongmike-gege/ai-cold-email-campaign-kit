from lib.contract import HiringSignal
from lib.filters.layer1 import classify_layer1


def _posting(title, description="", raw_notes=""):
    return HiringSignal(
        source="apify_yc_jobs",
        signal_type="job_posting",
        company="Acme",
        signal_url="https://example.com/job",
        captured_date="2026-06-20",
        title=title,
        description=description,
        raw_notes=raw_notes,
    )


def test_rejects_clean_senior_title_tokens():
    decision = classify_layer1(_posting("Senior Backend Engineer"))

    assert decision.action == "reject"
    assert decision.label == "senior_title"
    assert "Senior" in decision.reason


def test_rejects_required_three_year_floor():
    decision = classify_layer1(_posting(
        "Software Engineer",
        "Requirements: 3+ years of professional software engineering experience.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"
    assert "3+ years" in decision.reason


def test_demotes_preferred_three_year_floor():
    decision = classify_layer1(_posting(
        "Software Engineer",
        "Qualifications: 3+ years of Python experience preferred.",
    ))

    assert decision.action == "demote"
    assert decision.label == "preferred_years_floor"


def test_boosts_early_career_terms_even_when_range_mentions_three_years():
    decision = classify_layer1(_posting(
        "AI Engineer",
        "New grad to 3 years of experience. Recent grads encouraged.",
    ))

    assert decision.action == "boost"
    assert decision.label == "early_career"


def test_demotes_lead_seniority_but_protects_lead_generation():
    seniority = classify_layer1(_posting("Engineering Lead"))
    gtm = classify_layer1(_posting(
        "GTM Engineer",
        "Build lead generation automations and outbound workflows.",
    ))

    assert seniority.action == "demote"
    assert seniority.label == "lead_seniority"
    assert gtm.action == "neutral"


def test_bypasses_company_level_signals():
    signal = HiringSignal(
        source="yc",
        signal_type="yc_batch_listing",
        company="ScoutCo",
        signal_url="https://www.ycombinator.com/companies/scoutco",
        captured_date="2026-06-20",
        description="AI GTM platform",
    )

    decision = classify_layer1(signal)

    assert decision.action == "bypass"
    assert decision.label == "company_only"


def test_rejects_required_year_floor_from_source_metadata():
    decision = classify_layer1(_posting(
        "Backend Engineer",
        "Build reliable APIs for customers.",
        raw_notes="Engineering / Backend | 6+ years | US citizen/visa only",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_boosts_early_career_terms_from_source_metadata():
    decision = classify_layer1(_posting(
        "Software Engineering Intern",
        "Build product features with the team.",
        raw_notes="Engineering / Full stack | Any (new grads ok) | Will sponsor",
    ))

    assert decision.action == "boost"
    assert decision.label == "early_career"


def test_source_metadata_year_floor_takes_precedence_over_body_noise():
    decision = classify_layer1(_posting(
        "Backend Engineer",
        "#1 Product of the Year and 1 Year of customer momentum. Build backend systems.",
        raw_notes="Engineering / Backend | 6+ years | US citizen/visa only",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_boosts_internship_title():
    decision = classify_layer1(_posting(
        "Software Engineering Internship",
        "Join us for the summer and build product features.",
    ))

    assert decision.action == "boost"
    assert decision.label == "early_career"


def test_does_not_reject_non_experience_year_mentions():
    decision = classify_layer1(_posting(
        "AI Engineer",
        "We were founded 3 years ago and now serve millions of users.",
    ))

    assert decision.action != "reject"


def test_still_rejects_years_of_experience_in_prose():
    decision = classify_layer1(_posting(
        "AI Engineer",
        "You have 4 years of experience shipping production systems.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_stray_plus_before_years_does_not_downgrade_required_floor():
    decision = classify_layer1(_posting(
        "Backend Engineer",
        "Comprehensive health plus equity. We require 5 years of experience.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_rejects_plus_years_floor_without_experience_keyword():
    # "N+ years in <domain>" is a requirement even without 'experience' nearby (render bug).
    decision = classify_layer1(_posting(
        "GTM Engineer",
        "What we're looking for: 7+ years in Revenue Operations, Sales Strategy, and GTM Ops.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_rejects_range_years_floor_without_experience_keyword():
    decision = classify_layer1(_posting(
        "Engineer",
        "Ideal candidate has 3-5 years building B2B products.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"


def test_rejects_clear_off_function_titles():
    for t in ["Account Manager", "Regional Sales Manager", "Provider Enrollment Specialist",
              "Product Manager", "Business Development Manager", "Account Executive",
              "Revenue Cycle Coordinator", "Talent Acquisition Partner",
              "Regional AWS Alliances Partner Manager"]:
        assert classify_layer1(_posting(t)).action == "reject", t
        assert classify_layer1(_posting(t)).label == "off_function_title", t


def test_keep_list_protects_builder_and_growth_titles():
    # off-function words appear, but an engineer/AI/growth-eng token must rescue it
    for t in ["Applied AI Engineer", "Growth Engineer", "Sales Engineer",
              "Forward Deployed Engineer", "AI Engineer", "Software Engineer",
              "Application Engineer", "GTM Engineer"]:
        assert classify_layer1(_posting(t)).action != "reject", t
