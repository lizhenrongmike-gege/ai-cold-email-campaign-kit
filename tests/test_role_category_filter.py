from lib.contract import HiringSignal
from lib.filters.role_category import extract_role_category, matches_role_category


def _sig(raw_notes="", source="apify_yc_jobs"):
    return HiringSignal(
        source=source, signal_type="job_posting", company="acme",
        signal_url="u", captured_date="2026-07-13", raw_notes=raw_notes,
    )


def test_extracts_head_dropping_subcategory():
    assert extract_role_category(_sig("W24 | Tagline | Engineering / Full stack | 2+ years")) == "engineering"
    assert extract_role_category(_sig("S25 | Sales")) == "sales"
    assert extract_role_category(_sig("W24 | Agentic Marketing Platform | Marketing | 1+ years")) == "marketing"
    assert extract_role_category(_sig("W25 | Design / UI / UX")) == "design"


def test_untagged_returns_none():
    assert extract_role_category(_sig("")) is None
    assert extract_role_category(_sig("W24 | some tagline | no category here")) is None
    assert extract_role_category(_sig("", source="ashby_jobs")) is None


def test_gate_accepts_target_functions():
    for cat in ["Engineering / Backend", "Marketing", "Operations", "Sales"]:
        assert matches_role_category(_sig(f"W24 | {cat}")) is True, cat


def test_gate_rejects_off_functions():
    for cat in ["Design / Web design", "Product", "Support", "Science / Research"]:
        assert matches_role_category(_sig(f"W24 | {cat}")) is False, cat


def test_gate_is_noop_for_untrusted_sources():
    # Ashby's raw_notes embeds a *department* ("company | Product | Engineering | ...") that
    # would false-reject an Engineering role — so non-YC sources must pass untouched.
    assert matches_role_category(_sig("finch-legal | Product | Engineering | Hybrid | id",
                                      source="ashby_jobs")) is True
    assert matches_role_category(_sig("acme | Design | Design | Remote | id",
                                      source="ashby_jobs")) is True
    assert matches_role_category(_sig("", source="jobspy")) is True


def test_untagged_yc_row_passes():
    # A trusted-source row whose category can't be read is not rejected (lenient).
    assert matches_role_category(_sig("W24 | just a tagline")) is True
