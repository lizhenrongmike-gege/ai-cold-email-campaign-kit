from lib.contract import (
    HiringSignal, COLUMNS, compute_dedupe_key, registrable_domain,
    normalize_text, to_row, from_row,
)


def _posting(**kw):
    base = dict(source="jobspy", signal_type="job_posting", company="Acme, Inc.",
                signal_url="u", captured_date="2026-06-16", title="AI Engineer")
    base.update(kw)
    return HiringSignal(**base)


def test_columns_match_dataclass_fields():
    assert COLUMNS[:5] == ["source", "signal_type", "company", "signal_url", "captured_date"]
    assert "dedupe_key" in COLUMNS and "description" in COLUMNS


def test_registrable_domain_strips_scheme_www_path():
    assert registrable_domain("http://www.Foo.com/x") == "foo.com"
    assert registrable_domain("") == ""


def test_dedupe_key_job_posting_uses_company_and_title():
    assert compute_dedupe_key(_posting()) == "acme::ai engineer"


def test_dedupe_key_company_level_prefers_domain_then_name():
    yc = HiringSignal(source="yc", signal_type="yc_batch_listing", company="Acme, Inc.",
                      signal_url="u", captured_date="2026-06-16", domain="acme.ai")
    assert compute_dedupe_key(yc) == "acme.ai"
    yc.domain = ""
    assert compute_dedupe_key(yc) == "acme"


def test_to_row_from_row_roundtrip():
    s = _posting(description="x")
    s.dedupe_key = compute_dedupe_key(s)
    row = to_row(s)
    assert list(row.keys()) == COLUMNS
    assert from_row(row) == s
