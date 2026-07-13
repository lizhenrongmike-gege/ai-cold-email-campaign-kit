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


def test_gather_drops_stale_and_undated():
    sigs = [_sig("AI Engineer", days_ago=1), _sig("AI Engineer", days_ago=30),
            _sig("AI Engineer", days_ago=1)]
    sigs[2].date_posted = ""  # undated
    rows = gather_candidates(sigs, hours_old=168, location_mode="both", now=NOW)
    assert len(rows) == 1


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
