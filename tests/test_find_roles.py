from datetime import datetime, timedelta, timezone

from lib.contract import HiringSignal, DiscoveryQuery
from lib.find_roles import gather_candidates, sweep, CANDIDATE_COLUMNS


NOW = datetime(2026, 7, 13, tzinfo=timezone.utc)


def _sig(title, days_ago=1, location="Remote", is_remote="true", desc="Build things."):
    d = (NOW - timedelta(days=days_ago)).date().isoformat()
    return HiringSignal(
        source="ashby_jobs", signal_type="job_posting", company="acme",
        signal_url="u", captured_date="2026-07-13", title=title,
        description=desc, location=location, is_remote=is_remote, date_posted=d,
    )


def test_gather_drops_stale_but_keeps_undated_via_capture_date():
    # Dateless sources (YC exposes no date_posted) fall back to capture time for recency, so a
    # freshly-captured undated row survives while a genuinely stale dated row is still dropped.
    sigs = [_sig("AI Engineer", days_ago=1), _sig("AI Engineer", days_ago=30),
            _sig("AI Engineer", days_ago=1)]
    sigs[2].date_posted = ""  # undated -> captured_date (2026-07-13, fresh) carries it
    rows = gather_candidates(sigs, hours_old=168, location_mode="both", now=NOW)
    assert len(rows) == 2  # fresh dated + undated-via-capture; the 30-day-old one is dropped


def test_gather_drops_undated_when_capture_date_is_stale():
    s = _sig("AI Engineer", days_ago=1)
    s.date_posted = ""
    s.captured_date = "2026-01-01"  # undated AND captured long ago -> still stale
    assert gather_candidates([s], hours_old=168, location_mode="both", now=NOW) == []


def test_gather_restricts_to_given_sources():
    ashby = _sig("AI Engineer")
    yc = _sig("AI Engineer")
    yc.source = "apify_yc_jobs"
    rows = gather_candidates([ashby, yc], 168, "both", now=NOW, sources=["apify_yc_jobs"])
    assert [r["source"] for r in rows] == ["apify_yc_jobs"]  # only the swept source survives


def test_gather_culls_by_location():
    sigs = [_sig("AI Engineer", location="Berlin", is_remote="false")]
    assert gather_candidates(sigs, 168, "both", now=NOW) == []


def test_gather_applies_layer1_reject_and_ranks_boost_first():
    sigs = [
        _sig("Senior Software Engineer"),                 # Layer 1 reject (senior)
        _sig("Software Engineer"),                        # neutral
        _sig("AI Engineering Intern"),                    # boost (intern)
    ]
    rows = gather_candidates(sigs, 168, "both", now=NOW)
    titles = [r["title"] for r in rows]
    assert "Senior Software Engineer" not in titles
    assert titles[0] == "AI Engineering Intern"           # boost sorts first
    assert set(CANDIDATE_COLUMNS) >= {"layer1_action", "layer1_label", "title", "signal_url"}


def test_sweep_runs_each_adapter_via_injected_discover():
    calls = []

    def fake_discover(adapter, query, captured_date):
        calls.append(adapter.name)
        return []

    q = DiscoveryQuery(tracks=["ai_eng", "gtm_eng"], locations=[], hours_old=168, limit=50)
    sweep(q, sources=["ashby_jobs"], broad=False, discover=fake_discover)
    assert calls == ["ashby_jobs"]


def test_sweep_isolates_source_failure():
    def flaky(adapter, query, captured):
        if adapter.name == "jobspy":
            raise RuntimeError("boom")
        return [1, 2]                       # pretend 2 new signals

    q = DiscoveryQuery(tracks=["ai_eng"], locations=[], hours_old=72, limit=50)
    results = sweep(q, sources=["ashby_jobs", "jobspy"], broad=False, discover=flaky)
    assert results["ashby_jobs"] == 2       # succeeded
    assert results["jobspy"] is None        # failed, isolated — sweep did NOT raise


def test_sweep_emits_progress(capsys):
    q = DiscoveryQuery(tracks=["ai_eng"], locations=[], hours_old=72, limit=50)
    sweep(q, sources=["ashby_jobs"], broad=False, discover=lambda a, qq, c: [])
    out = capsys.readouterr().out
    assert "ashby_jobs" in out and "fetching" in out          # a live heartbeat is printed


def test_gather_since_filters_to_newest_batch():
    a = _sig("AI Engineer");    a.dedupe_key = "k_old"
    b = _sig("AI Engineer II"); b.dedupe_key = "k_new"
    seen_map = {"k_old": "2026-07-10T09:00:00", "k_new": "2026-07-13T09:00:00"}
    rows = gather_candidates([a, b], 168, "both", now=NOW, seen_map=seen_map, since="2026-07-13")
    assert [r["title"] for r in rows] == ["AI Engineer II"]      # only the batch first-seen >= since
    assert rows[0]["first_seen"] == "2026-07-13T09:00:00"        # first_seen column populated
