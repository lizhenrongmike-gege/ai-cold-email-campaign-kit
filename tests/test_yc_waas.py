import html
import json

from lib.contract import DiscoveryQuery
from lib.sources.yc_waas import (
    WaaSAdapter, normalize, parse_company_page, fetch_hiring_companies,
)


def _page(company):
    """Build a minimal Inertia company page HTML around a company object."""
    blob = html.escape(json.dumps({"props": {"company": company}}), quote=True)
    return f'<div id="app" data-page="{blob}"></div>'


AGENTMAIL = {
    "name": "AgentMail", "slug": "agentmail", "batch": "Summer 2025", "teamSize": 5,
    "website": "https://agentmail.to",
    "founders": [{"name": "Jane Doe", "linkedin": "https://www.linkedin.com/in/jane"}],
    "jobs": [
        {"id": 99327, "title": "GTM Engineer", "location": "San Francisco",
         "jobType": "Full-time", "minExperience": "Any (new grads ok)",
         "salaryRange": "$100k-$150k", "sponsorsVisa": True, "equityRange": "0.1%-0.5%"},
        {"id": 99400, "title": "Growth Intern", "location": "Remote (US)",
         "jobType": "Internship", "minExperience": "3+ years", "sponsorsVisa": False},
    ],
}


def test_parse_company_page_extracts_company_with_jobs():
    company = parse_company_page(_page(AGENTMAIL))
    assert company["slug"] == "agentmail"
    assert [j["title"] for j in company["jobs"]] == ["GTM Engineer", "Growth Intern"]


def test_parse_company_page_returns_none_without_data_page():
    assert parse_company_page("<html>no inertia here</html>") is None


def test_normalize_maps_job_and_company_to_hiring_signal():
    s = normalize(AGENTMAIL["jobs"][0], AGENTMAIL, "2026-07-21",
                  jd="Build agentic email systems.", apply_url="https://apply.example/99327")
    assert s.source == "yc_waas"
    assert s.signal_type == "job_posting"
    assert s.company == "AgentMail"
    assert s.title == "GTM Engineer"
    assert s.signal_url == "https://apply.example/99327"    # real apply URL from the job page
    assert s.job_type == "Full-time"
    assert s.location == "San Francisco"
    assert s.date_posted == ""            # WaaS exposes none -> recency falls back to capture time
    assert s.description == "Build agentic email systems."  # JD fetched from the public job page
    assert s.headcount == "5"
    # founder is carried as the ready point of contact for Stage 3
    assert s.contact_name == "Jane Doe"
    assert s.contact_linkedin == "https://www.linkedin.com/in/jane"
    assert s.contact_role == "founder"
    assert "Any (new grads ok)" in s.raw_notes and "Summer 2025" in s.raw_notes


def test_normalize_remote_and_experience_floor_signals():
    s = normalize(AGENTMAIL["jobs"][1], AGENTMAIL, "2026-07-21")
    assert s.is_remote == "true"
    assert s.job_type == "Internship"
    assert "3+ years" in s.raw_notes      # a real floor Layer 1 can act on


def test_fetch_hiring_companies_filters_is_hiring():
    class FakeResp:
        def raise_for_status(self): return None
        def json(self): return [{"slug": "a", "isHiring": True},
                                {"slug": "b", "isHiring": False},
                                {"slug": "c", "isHiring": True}]

    class FakeSession:
        def get(self, url, timeout=None): return FakeResp()

    hiring = fetch_hiring_companies(FakeSession())
    assert [c["slug"] for c in hiring] == ["a", "c"]


def test_adapter_fetch_composes_yc_oss_and_company_pages():
    class Resp:
        def __init__(self, status, payload=None, text=""):
            self.status_code = status; self._payload = payload; self.text = text
        def raise_for_status(self): return None
        def json(self): return self._payload

    class FakeSession:
        headers = {}
        def get(self, url, timeout=None, headers=None):
            if "yc-oss" in url:
                return Resp(200, payload=[{"slug": "agentmail", "isHiring": True},
                                          {"slug": "dead", "isHiring": True}])
            if "/companies/agentmail" in url:
                return Resp(200, text=_page(AGENTMAIL))
            return Resp(404, text="")          # 'dead' slug -> skipped, doesn't abort

    # fetch_jd=False keeps this a composition test (no per-job JD page fetches)
    ad = WaaSAdapter(session=FakeSession(), captured_date="2026-07-21", fetch_jd=False)
    signals = ad.fetch(DiscoveryQuery(tracks=[], locations=[], limit=10))
    assert {s.title for s in signals} == {"GTM Engineer", "Growth Intern"}
    assert all(s.source == "yc_waas" for s in signals)
    assert all(s.contact_role == "founder" for s in signals)   # founder contact carried even w/o JD
