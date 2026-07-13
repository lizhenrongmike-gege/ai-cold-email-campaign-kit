from lib.contract import compute_dedupe_key
from lib.sources.ashby_jobs import AshbyJobsAdapter


def _job(**overrides):
    base = {
        "company": "Sierra",
        "companySlug": "sierra",
        "jobId": "abc123",
        "title": "AI Innovation Associate",
        "department": "Go-To-Market",
        "team": "Applied AI",
        "employmentType": "FullTime",
        "location": "San Francisco, CA",
        "secondaryLocations": "Remote - US",
        "isRemote": False,
        "workplaceType": "Hybrid",
        "publishedAt": "2026-06-30T12:00:00Z",
        "jobUrl": "https://jobs.ashbyhq.com/sierra/abc123",
        "applyUrl": "https://jobs.ashbyhq.com/sierra/abc123/application",
        "compensationTierSummary": "$140K – $180K",
        "country": "United States",
        "region": "California",
        "city": "San Francisco",
        "description": "Build AI demos and agentic workflows for customers.",
    }
    base.update(overrides)
    return base


def test_normalize_maps_ashby_job_to_hiring_signal():
    signal = AshbyJobsAdapter.normalize(_job(), "2026-07-12", track_hint="ai_eng")

    assert signal.source == "ashby_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "Sierra"
    assert signal.title == "AI Innovation Associate"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url == "https://jobs.ashbyhq.com/sierra/abc123"
    assert signal.location == "San Francisco, CA"
    assert signal.is_remote == "false"
    assert signal.date_posted == "2026-06-30"
    assert signal.job_type == "FullTime"
    assert signal.salary == "$140K – $180K"
    assert signal.description.startswith("Build AI demos")
    # Ashby supplies no company metadata:
    assert signal.domain == ""
    assert signal.headcount == ""
    assert signal.founded == ""
    assert signal.people == ""
    # raw_notes carries the Ashby-specific context:
    assert "sierra" in signal.raw_notes
    assert "Applied AI" in signal.raw_notes

    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "sierra::ai innovation associate"


def test_normalize_marks_remote_true_and_falls_back_to_apply_url():
    signal = AshbyJobsAdapter.normalize(
        _job(isRemote=True, jobUrl="", location=""), "2026-07-12"
    )

    assert signal.is_remote == "true"
    # jobUrl empty -> use applyUrl
    assert signal.signal_url.endswith("/application")
    # location empty -> composed from city/region/country
    assert signal.location == "San Francisco, California, United States"


def test_normalize_blank_remote_when_field_absent():
    signal = AshbyJobsAdapter.normalize(_job(isRemote=None), "2026-07-12")
    assert signal.is_remote == ""


from lib.sources.ashby_jobs import build_keyword, TRACK_DEFAULT_KEYWORD, BROAD_SUFFIX


def test_build_keyword_uses_track_default():
    assert build_keyword("ai_eng", None, broad=False) == TRACK_DEFAULT_KEYWORD["ai_eng"]


def test_build_keyword_appends_broad_suffix():
    expected = TRACK_DEFAULT_KEYWORD["gtm_eng"] + BROAD_SUFFIX["gtm_eng"]
    assert build_keyword("gtm_eng", None, broad=True) == expected


def test_build_keyword_title_overrides_everything():
    assert build_keyword("ai_eng", "forward deployed", broad=True) == "forward deployed"


def test_fetch_builds_search_run_input(monkeypatch):
    adapter = AshbyJobsAdapter(
        keyword=r"\bAI\b|agentic",
        location="san francisco|remote",
        remote_only=True,
        max_companies=50,
        max_results=1,
        captured_date="2026-07-12",
        track_hint="ai_eng",
        token="token-for-test",
    )
    calls = []

    def fake_run_actor(run_input):
        calls.append(run_input)
        return [_job(), _job(company="OtherCo", title="Founding Engineer")]

    monkeypatch.setattr(adapter, "_run_actor", fake_run_actor)

    class Query:
        limit = 50

    out = adapter.fetch(Query())

    assert calls == [{
        "mode": "search",
        "keywordFilter": r"\bAI\b|agentic",
        "includeDescriptions": True,
        "includeCompensation": True,
        "outputFormat": "unified",
        "locationFilter": "san francisco|remote",
        "remoteOnly": True,
        "maxCompanies": 50,
    }]
    assert len(out) == 1  # capped by max_results
    assert out[0].company == "Sierra"
    assert out[0].track_hint == "ai_eng"
    assert out[0].captured_date == "2026-07-12"


def test_fetch_omits_optional_filters_when_unset(monkeypatch):
    adapter = AshbyJobsAdapter(
        keyword="gtm",
        max_results=5,
        captured_date="2026-07-12",
        token="token-for-test",
    )
    calls = []
    monkeypatch.setattr(adapter, "_run_actor", lambda run_input: calls.append(run_input) or [])

    class Query:
        limit = 50

    adapter.fetch(Query())

    assert "locationFilter" not in calls[0]
    assert "remoteOnly" not in calls[0]
    assert "maxCompanies" not in calls[0]
