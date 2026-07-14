import pytest

from lib.contract import compute_dedupe_key
from lib.sources.jobspy import JobSpyAdapter, search_term_for, DEFAULT_TRACKS


def _jobspy_row(**overrides):
    base = {
        "id": "li-123", "site": "linkedin", "title": "AI Engineer",
        "company": "Acme AI", "company_url": "https://www.acme.ai",
        "company_url_direct": "https://www.acme.ai",
        "location": "San Francisco, CA", "job_type": "fulltime",
        "date_posted": "2026-07-12", "is_remote": False,
        "min_amount": 150000, "max_amount": 200000, "currency": "USD",
        "interval": "yearly", "salary_source": "direct_data",
        "description": "Build AI agents.", "company_num_employees": "11 to 50",
        "company_industry": "Software", "job_url": "https://linkedin.com/jobs/123",
        "job_url_direct": "https://acme.ai/careers/123",
    }
    base.update(overrides)
    return base


def test_normalize_maps_jobspy_row():
    s = JobSpyAdapter.normalize(_jobspy_row(), "2026-07-13", track_hint="")
    assert s.source == "jobspy" and s.signal_type == "job_posting"
    assert s.company == "Acme AI"
    assert s.signal_url == "https://acme.ai/careers/123"       # job_url_direct preferred
    assert s.domain == "acme.ai"
    assert s.title == "AI Engineer"
    assert s.location == "San Francisco, CA"
    assert s.is_remote == "false"
    assert s.date_posted == "2026-07-12"
    assert s.job_type == "fulltime"
    assert s.salary == "USD 150000-200000 / yearly"
    assert s.headcount == "11 to 50"
    assert "linkedin" in s.raw_notes
    s.dedupe_key = compute_dedupe_key(s)
    assert s.dedupe_key == "acme ai::ai engineer"


def test_normalize_remote_and_url_fallback():
    s = JobSpyAdapter.normalize(
        _jobspy_row(is_remote=True, job_url_direct=None), "2026-07-13")
    assert s.is_remote == "true"
    assert s.signal_url == "https://linkedin.com/jobs/123"     # falls back to job_url


def test_normalize_no_salary_when_no_amounts():
    s = JobSpyAdapter.normalize(
        _jobspy_row(min_amount=None, max_amount=None), "2026-07-13")
    assert s.salary == ""


def test_search_term_for_default_and_broad():
    base = search_term_for("ai_eng")
    assert '"AI engineer"' in base and "agentic" in base
    broad = search_term_for("ai_eng", broad=True)
    assert broad.startswith(base) and "member of technical staff" in broad.lower()
    assert DEFAULT_TRACKS == ["ai_eng", "gtm_eng"]
