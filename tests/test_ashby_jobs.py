from datetime import datetime, timedelta, timezone

from lib.contract import compute_dedupe_key
from lib.sources.ashby_jobs import (
    AshbyJobsAdapter, build_keyword, union_keyword,
    TRACK_DEFAULT_KEYWORD, BROAD_SUFFIX,
)


def _iso_days_ago(n):
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat()


def _job(**overrides):
    base = {
        "id": "abc123",
        "title": "AI Engineer",
        "location": "San Francisco, CA",
        "isRemote": False,
        "isListed": True,
        "employmentType": "FullTime",
        "department": "Engineering",
        "team": "Applied AI",
        "workplaceType": "Hybrid",
        "secondaryLocations": "Remote - US",
        "publishedAt": _iso_days_ago(1),
        "jobUrl": "https://jobs.ashbyhq.com/ramp/abc123",
        "applyUrl": "https://jobs.ashbyhq.com/ramp/abc123/application",
        "descriptionPlain": "Build AI agents for customers.",
        "compensation": {
            "compensationTierSummary": "$150K – $200K • Offers Equity",
            "scrapeableCompensationSalarySummary": "$150K - $200K",
        },
    }
    base.update(overrides)
    return base


# --- normalize ---

def test_normalize_maps_direct_api_job():
    signal = AshbyJobsAdapter.normalize(_job(), "ramp", "2026-07-13", track_hint="ai_eng")
    assert signal.source == "ashby_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "ramp"                       # slug is the company
    assert signal.title == "AI Engineer"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url == "https://jobs.ashbyhq.com/ramp/abc123"
    assert signal.location == "San Francisco, CA"
    assert signal.is_remote == "false"
    assert signal.job_type == "FullTime"
    assert signal.salary == "$150K – $200K • Offers Equity"
    assert signal.description.startswith("Build AI agents")
    assert signal.domain == "" and signal.headcount == "" and signal.people == ""
    assert "Applied AI" in signal.raw_notes and "ramp" in signal.raw_notes
    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "ramp::ai engineer"


def test_normalize_salary_falls_back_to_scrapeable_summary():
    rec = _job(compensation={"scrapeableCompensationSalarySummary": "$120K - $160K"})
    assert AshbyJobsAdapter.normalize(rec, "ramp", "2026-07-13").salary == "$120K - $160K"


def test_normalize_remote_true_and_apply_url_fallback():
    signal = AshbyJobsAdapter.normalize(_job(isRemote=True, jobUrl=""), "ramp", "2026-07-13")
    assert signal.is_remote == "true"
    assert signal.signal_url.endswith("/application")


# --- keyword resolution ---

def test_build_keyword_default_and_broad_and_override():
    assert build_keyword("ai_eng", None, broad=False) == TRACK_DEFAULT_KEYWORD["ai_eng"]
    assert build_keyword("gtm_eng", None, broad=True) == (
        TRACK_DEFAULT_KEYWORD["gtm_eng"] + BROAD_SUFFIX["gtm_eng"])
    assert build_keyword("ai_eng", "forward deployed", broad=True) == "forward deployed"


# --- fetch ---

def _adapter(**kw):
    kw.setdefault("keyword", TRACK_DEFAULT_KEYWORD["ai_eng"])
    kw.setdefault("hours_old", 168)
    kw.setdefault("captured_date", "2026-07-13")
    kw.setdefault("track_hint", "ai_eng")
    kw.setdefault("slugs", ["ramp"])
    return AshbyJobsAdapter(**kw)


class _Q:
    limit = 100


def test_fetch_keeps_recent_titled_listed_jobs(monkeypatch):
    adapter = _adapter()
    board = ("ramp", [
        _job(title="AI Engineer"),                              # keep
        _job(title="Senior Chef", id="x2"),                     # cut: title
        _job(title="ML Engineer", id="x3", isListed=False),     # cut: unlisted
        _job(title="Applied AI Engineer", id="x4", publishedAt=_iso_days_ago(40)),  # cut: stale
    ])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    out = adapter.fetch(_Q())
    assert [s.title for s in out] == ["AI Engineer"]
    assert out[0].company == "ramp"
    assert out[0].track_hint == "ai_eng"


def test_fetch_truncates_to_limit(monkeypatch):
    adapter = _adapter(max_results=2)
    board = ("ramp", [_job(title="AI Engineer", id=str(i)) for i in range(5)])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    assert len(adapter.fetch(_Q())) == 2


def test_fetch_board_handles_non_200(monkeypatch):
    import lib.sources.ashby_jobs as mod

    class _R:
        status_code = 404
        def json(self): return {"jobs": [_job()]}
    monkeypatch.setattr(mod.requests, "get", lambda url, timeout: _R())
    adapter = _adapter()
    assert adapter._fetch_board("ghost") == ("ghost", [])


# --- union_keyword + newest-first ordering ---

def test_union_keyword_joins_both_tracks_by_default():
    both = union_keyword([], broad=False)
    assert TRACK_DEFAULT_KEYWORD["ai_eng"] in both
    assert TRACK_DEFAULT_KEYWORD["gtm_eng"] in both
    assert both == TRACK_DEFAULT_KEYWORD["ai_eng"] + "|" + TRACK_DEFAULT_KEYWORD["gtm_eng"]


def test_union_keyword_single_track_with_broad():
    assert union_keyword(["ai_eng"], broad=True) == (
        TRACK_DEFAULT_KEYWORD["ai_eng"] + BROAD_SUFFIX["ai_eng"])


def test_fetch_sorts_newest_first(monkeypatch):
    adapter = _adapter(max_results=10)
    board = ("ramp", [
        _job(title="AI Engineer", id="old", publishedAt=_iso_days_ago(5)),
        _job(title="AI Engineer", id="new", publishedAt=_iso_days_ago(1)),
        _job(title="AI Engineer", id="mid", publishedAt=_iso_days_ago(3)),
    ])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    out = adapter.fetch(_Q())
    assert [s.date_posted for s in out] == sorted(
        [s.date_posted for s in out], reverse=True)
    assert out[0].raw_notes  # smoke: normalized
