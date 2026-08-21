from lib.contract import compute_dedupe_key
from lib.sources.apify_yc_jobs import ApifyYCJobsAdapter


def _job(**overrides):
    base = {
        "jobId": "W6pjo0Q-senior-software-engineer",
        "title": "Software Engineer, AI Agents",
        "url": "https://www.ycombinator.com/companies/confido/jobs/W6pjo0Q-senior-software-engineer",
        "companyName": "Confido",
        "companyUrl": "https://www.ycombinator.com/companies/confido",
        "companyTagline": "AI-enabled financial automation for CPG brands",
        "ycBatch": "S21",
        "jobType": "Full-time",
        "roleCategory": "Engineering",
        "roleSubcategory": "Full stack",
        "salaryRange": "$210,000 - $280,000",
        "location": "New York, New York, US",
        "experience": "3+ years",
        "visaSponsorship": "Will sponsor",
        "description": "Confido is building an AI-native operating system for brands.",
        "companyDescription": "Confido is a next-generation financial automation company.",
        "companyFounded": 2020,
        "companyTeamSize": 28,
        "companyStatus": "Active",
        "companyWebsite": "https://www.confidotech.com",
        "founders": [
            {"name": "Kara Holinski", "role": "Founder"},
            {"name": "Justin Hunter", "role": "Founder"},
        ],
        "datePosted": "2026-03-17T03:36:35Z",
        "applyUrl": "https://account.ycombinator.com/authenticate?job=W6pjo0Q",
    }
    base.update(overrides)
    return base


def test_normalize_maps_apify_yc_job_to_hiring_signal():
    signal = ApifyYCJobsAdapter.normalize(_job(), "2026-06-18", track_hint="ai_eng")

    assert signal.source == "apify_yc_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "Confido"
    assert signal.title == "Software Engineer, AI Agents"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url.endswith("/W6pjo0Q-senior-software-engineer")
    assert signal.domain == "confidotech.com"
    assert signal.location == "New York, New York, US"
    assert signal.is_remote == "false"
    assert signal.date_posted == "2026-03-17"
    assert signal.job_type == "Full-time"
    assert signal.salary == "$210,000 - $280,000"
    assert signal.description.startswith("Confido is building")
    assert signal.headcount == "28"
    assert signal.founded == "2020"
    assert signal.people == "Kara Holinski (Founder); Justin Hunter (Founder)"
    assert "S21" in signal.raw_notes
    assert "3+ years" in signal.raw_notes
    assert "Will sponsor" in signal.raw_notes

    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "confido::software engineer ai agents"


def test_normalize_marks_remote_jobs():
    signal = ApifyYCJobsAdapter.normalize(_job(location="Remote"), "2026-06-18")

    assert signal.location == "Remote"
    assert signal.is_remote == "true"


def test_fetch_builds_actor_input_from_adapter_options(monkeypatch):
    adapter = ApifyYCJobsAdapter(
        role="software-engineer",
        location="san-francisco",
        max_pages=3,
        max_results=1,
        captured_date="2026-06-18",
        track_hint="ai_eng",
        token="token-for-test",
    )
    calls = []

    def fake_run_actor(run_input):
        calls.append(run_input)
        return [_job(), _job(companyName="OtherCo", title="Founding Engineer")]

    monkeypatch.setattr(adapter, "_run_actor", fake_run_actor)

    class Query:
        limit = 50

    out = adapter.fetch(Query())

    assert calls == [{
        "roleFilter": "software-engineer",
        "locationFilter": "san-francisco",
        "maxPages": 3,
        "maxResults": 1,
    }]
    assert len(out) == 1
    assert out[0].company == "Confido"
    assert out[0].captured_date == "2026-06-18"
    assert out[0].track_hint == "ai_eng"


def test_fetch_includes_search_query_and_allows_broad_role(monkeypatch):
    adapter = ApifyYCJobsAdapter(
        role="",  # broad: all categories
        location="",
        max_results=2,
        captured_date="2026-06-18",
        search_query="AI engineer",
        token="token-for-test",
    )
    calls = []

    def fake_run_actor(run_input):
        calls.append(run_input)
        return [_job()]

    monkeypatch.setattr(adapter, "_run_actor", fake_run_actor)

    class Query:
        limit = 50

    adapter.fetch(Query())

    assert calls[0]["searchQuery"] == "AI engineer"
    assert calls[0]["roleFilter"] == ""  # broad net, not category-restricted
    assert "locationFilter" not in calls[0]  # empty location is omitted


def test_run_actor_uses_apify_actor_id_and_keeps_token_out_of_url(monkeypatch):
    posts, gets = [], []

    class Resp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_post(url, headers, json, timeout):
        posts.append({"url": url, "headers": headers, "json": json})
        return Resp({"data": {"id": "r1", "defaultDatasetId": "d1", "status": "RUNNING"}})

    def fake_get(url, headers, timeout, params=None):
        gets.append({"url": url, "params": params})
        if "/datasets/" in url:
            return Resp([_job()])
        return Resp({"data": {"status": "SUCCEEDED"}})  # poll response

    monkeypatch.setattr("lib.sources._apify.requests.post", fake_post)
    monkeypatch.setattr("lib.sources._apify.requests.get", fake_get)
    monkeypatch.setattr("lib.sources._apify.time.sleep", lambda _s: None)

    adapter = ApifyYCJobsAdapter(token="secret-token")
    rows = adapter._run_actor({"maxResults": 1})

    assert len(rows) == 1
    # start hits the async /runs endpoint for the parsebird actor
    assert posts[0]["url"] == "https://api.apify.com/v2/acts/parsebird~yc-jobs-scraper/runs"
    assert posts[0]["headers"] == {"Authorization": "Bearer secret-token"}
    assert posts[0]["json"] == {"maxResults": 1}
    # it polled the run, then fetched the dataset
    assert any("/actor-runs/r1" in g["url"] for g in gets)
    assert any("/datasets/d1/items" in g["url"] for g in gets)
    # token never leaks into a URL
    for call in posts + gets:
        assert "secret-token" not in call["url"]
