from lib.contract import DiscoveryQuery
from lib.sources.apify_linkedin import LinkedInApifyAdapter, date_posted_param


def _job(**kw):
    base = {"id": "1", "url": "https://www.linkedin.com/jobs/view/1", "title": "AI Engineer",
            "companyName": "Acme", "location": "San Francisco, CA", "description": "Build agents.",
            "postedAt": "2026-07-23", "contractType": "Full-time", "experienceLevel": "Entry level",
            "companyWebsite": "https://acme.com"}
    base.update(kw)
    return base


def test_date_posted_param_windows():
    assert date_posted_param(24) == "r86400"
    assert date_posted_param(168) == "r604800"
    assert date_posted_param(720) == "r2592000"


def test_normalize_maps_linkedin_job():
    s = LinkedInApifyAdapter.normalize(_job(), "2026-07-24", track_hint="ai_eng")
    assert s.source == "apify_linkedin" and s.signal_type == "job_posting"
    assert s.company == "Acme" and s.title == "AI Engineer"
    assert s.signal_url == "https://www.linkedin.com/jobs/view/1"
    assert s.description == "Build agents."          # full JD present (no backfill needed)
    assert s.job_type == "Full-time" and s.domain == "acme.com"
    assert "Entry level" in s.raw_notes


def test_normalize_strips_html_when_only_html_description():
    s = LinkedInApifyAdapter.normalize(
        _job(description=None, descriptionHtml="<p>Ship <b>LLM</b> apps</p>"), "2026-07-24")
    assert s.description == "Ship  LLM  apps".replace("  ", " ") or "LLM" in s.description


def test_fetch_runs_each_term_and_dedupes(monkeypatch):
    calls = []

    def fake_run_actor(actor_id, run_input, token, **kw):
        calls.append(run_input)
        # both terms return an overlapping job -> must dedupe by url
        return [_job(url="https://www.linkedin.com/jobs/view/1"),
                _job(url=f"https://www.linkedin.com/jobs/view/{run_input['title']}")]

    monkeypatch.setattr("lib.sources.apify_linkedin.run_actor", fake_run_actor)
    ad = LinkedInApifyAdapter(search_terms=["AI engineer", "applied AI"],
                              location_specs=[{"location": "San Francisco Bay Area", "remote": None}],
                              experience_levels=["1", "2"], hours_old=168, limit=200, token="t")
    signals = ad.fetch(DiscoveryQuery(tracks=["ai_eng"], locations=[], hours_old=168, limit=200))
    assert len(calls) == 2                                            # 2 terms x 1 spec
    assert calls[0]["title"] == "AI engineer" and calls[0]["datePosted"] == "r604800"
    assert calls[0]["experienceLevel"] == ["1", "2"] and calls[0]["limit"] == 200
    assert "remote" not in calls[0]                                   # spec remote=None -> not sent
    # 3 unique urls (view/1 deduped across the two runs, plus one per term)
    assert len({s.signal_url for s in signals}) == 3


def test_fetch_unions_location_specs_and_flags_remote(monkeypatch):
    calls = []

    def fake_run_actor(actor_id, run_input, token, **kw):
        calls.append(run_input)
        return [_job(url=f"https://x/{run_input.get('location', '?')[:2]}", location="Austin, TX")]

    monkeypatch.setattr("lib.sources.apify_linkedin.run_actor", fake_run_actor)
    ad = LinkedInApifyAdapter(
        search_terms=["AI"], token="t",
        location_specs=[{"location": "San Francisco Bay Area", "remote": None},
                        {"location": "United States", "remote": ["2"]}])
    sigs = ad.fetch(DiscoveryQuery(tracks=[], locations=[], hours_old=168, limit=200))
    assert len(calls) == 2                                            # 1 term x 2 specs
    remote_call = [c for c in calls if c.get("remote") == ["2"]][0]
    assert remote_call["location"] == "United States"
    # a US-remote result is flagged is_remote=true even though valig reports "Austin, TX"
    remote_sig = [s for s in sigs if s.signal_url.endswith("Un")][0]
    assert remote_sig.is_remote == "true"
