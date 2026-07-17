import argparse

import pytest

from lib.contract import compute_dedupe_key
from lib.sources.jobspy import (
    JobSpyAdapter, LocationSpec, build_cli_adapter, search_term_for, DEFAULT_TRACKS,
)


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


def test_normalize_unescapes_markdown_year_floor():
    s = JobSpyAdapter.normalize(
        _jobspy_row(description=r"Requirements: 3\+ years of experience with LLMs."), "2026-07-16")
    assert "3+ years" in s.description and "\\" not in s.description


def test_layer1_rejects_escaped_year_floor_after_normalize():
    from lib.filters.layer1 import classify_layer1
    s = JobSpyAdapter.normalize(
        _jobspy_row(title="AI Engineer",
                    description=r"About us. Requirements: 5\+ years of professional experience building ML systems."),
        "2026-07-16")
    assert classify_layer1(s).action == "reject"   # escaped 5\+ years now caught


def test_normalize_date_falls_back_to_capture_date_when_missing():
    # JobSpy filtered server-side by hours_old, so an undated row (e.g. LinkedIn) is still
    # recent -> stamp the capture date so the recency gate keeps it.
    s = JobSpyAdapter.normalize(_jobspy_row(date_posted=None), "2026-07-13")
    assert s.date_posted == "2026-07-13"


def test_normalize_keeps_real_date_when_present():
    s = JobSpyAdapter.normalize(_jobspy_row(date_posted="2026-07-10"), "2026-07-13")
    assert s.date_posted == "2026-07-10"


def test_search_term_for_default_and_broad():
    base = search_term_for("ai_eng")
    assert '"AI engineer"' in base and "agentic" in base
    broad = search_term_for("ai_eng", broad=True)
    assert broad.startswith(base) and "member of technical staff" in broad.lower()
    assert DEFAULT_TRACKS == ["ai_eng", "gtm_eng"]


class _Q:
    tracks = ["ai_eng", "gtm_eng"]
    locations = []
    hours_old = 168
    limit = 100


def _remote_only(**kw):
    kw.setdefault("search_terms", ["t"])
    kw.setdefault("location_specs", [LocationSpec("remote", "United States", None, True)])
    kw.setdefault("captured_date", "2026-07-13")
    return JobSpyAdapter(**kw)


def test_fetch_runs_2x2_matrix_and_passes_spec_params():
    calls = []

    def fake(**kw):
        calls.append(kw)
        return [_jobspy_row(title="AI Engineer", id=f"{kw['location']}-{len(calls)}",
                            job_url=f"https://x/{len(calls)}")]

    adapter = JobSpyAdapter(search_terms=["term_ai", "term_gtm"],
                            scraper=fake, captured_date="2026-07-13")
    adapter.fetch(_Q())
    assert len(calls) == 4                                   # 2 terms x 2 specs
    bay = [c for c in calls if c["location"] == "San Francisco, CA"]
    rem = [c for c in calls if c["location"] == "United States"]
    assert len(bay) == 2 and len(rem) == 2
    assert all(c.get("distance") == 50 and "is_remote" not in c for c in bay)
    assert all(c.get("is_remote") is True and "distance" not in c for c in rem)
    assert all(c["results_wanted"] == 25 for c in calls)


def test_fetch_no_title_filter_keeps_offvocab_title():
    adapter = _remote_only(scraper=lambda **k: [_jobspy_row(title="Member of Technical Staff")])
    out = adapter.fetch(_Q())
    assert [s.title for s in out] == ["Member of Technical Staff"]


def test_fetch_title_filter_drops_offtopic():
    adapter = _remote_only(
        title_regex=r"\bAI\b|machine learning",
        scraper=lambda **k: [_jobspy_row(title="Chef", job_url="https://x/1"),
                             _jobspy_row(title="AI Engineer", job_url="https://x/2")],
    )
    assert [s.title for s in adapter.fetch(_Q())] == ["AI Engineer"]


def test_fetch_dedupes_urls_across_quadrants():
    adapter = JobSpyAdapter(
        search_terms=["a", "b"], captured_date="2026-07-13",
        scraper=lambda **k: [_jobspy_row(title="AI Engineer",
                                         job_url_direct="https://acme.ai/careers/1")],
    )
    assert len(adapter.fetch(_Q())) == 1                     # 4 identical URLs -> 1


def test_fetch_sorts_newest_first_and_caps_limit():
    rows = [_jobspy_row(title="AI Engineer", date_posted=d, job_url=f"https://x/{d}")
            for d in ["2026-07-05", "2026-07-12", "2026-07-08"]]
    adapter = _remote_only(max_results=2, scraper=lambda **k: [dict(r) for r in rows])
    out = adapter.fetch(_Q())
    assert [s.date_posted for s in out] == ["2026-07-12", "2026-07-08"]


def test_fetch_cleans_nan_missing_values():
    # Real JobSpy returns a DataFrame whose empty cells become float('nan'); those must
    # be coerced to absent so normalize() doesn't crash (registrable_domain on a float).
    nan = float("nan")
    adapter = _remote_only(scraper=lambda **k: [_jobspy_row(
        company_url_direct=nan, company_url=nan, company_num_employees=nan,
        min_amount=nan, max_amount=nan, is_remote=nan)])
    out = adapter.fetch(_Q())
    assert len(out) == 1
    s = out[0]
    assert s.domain == ""          # NaN urls coerced -> "" (was: AttributeError)
    assert s.headcount == ""
    assert s.salary == ""          # NaN amounts -> no salary string
    assert s.is_remote == ""       # NaN bool -> "" (not "nan")


def test_fetch_tolerates_combo_failure():
    def flaky(**k):
        if k["location"] == "United States":
            raise RuntimeError("blocked")
        return [_jobspy_row(title="AI Engineer", job_url="https://x/ok")]
    adapter = JobSpyAdapter(search_terms=["a"], scraper=flaky, captured_date="2026-07-13")
    out = adapter.fetch(_Q())                                # remote raises; bay_area survives
    assert [s.title for s in out] == ["AI Engineer"]


def test_default_scraper_missing_dep(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "jobspy":
            raise ImportError("no module named jobspy")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    import lib.sources.jobspy as mod
    with pytest.raises(RuntimeError, match="python-jobspy not installed"):
        mod._default_scraper()


def _args(**over):
    base = dict(track=None, search_term=None, sites="indeed,google",
                hours_old=168, distance=40, results_per_query=25, limit=50,
                broad=False, title_filter=False, linkedin_fetch_description=False)
    base.update(over)
    return argparse.Namespace(**base)


def test_build_cli_adapter_both_tracks_no_title_filter():
    ad = build_cli_adapter(_args())
    assert len(ad.search_terms) == 2                         # both tracks
    assert ad.sites == ["indeed", "google"]
    assert ad.title_pattern is None                          # off by default
    bay = [s for s in ad.location_specs if s.label == "bay_area"][0]
    assert bay.distance == 40                                # --distance wired


def test_build_cli_adapter_single_track_with_title_filter():
    ad = build_cli_adapter(_args(track="ai_eng", title_filter=True, broad=True))
    assert len(ad.search_terms) == 1
    assert ad.title_pattern is not None                      # --title-filter opts in
    assert ad.track_hint == "ai_eng"


def test_build_cli_adapter_search_term_override():
    ad = build_cli_adapter(_args(search_term="forward deployed engineer"))
    assert ad.search_terms == ["forward deployed engineer"]


def test_build_cli_adapter_linkedin_fetch_description():
    assert build_cli_adapter(_args()).linkedin_fetch_description is False        # off by default
    assert build_cli_adapter(_args(linkedin_fetch_description=True)).linkedin_fetch_description is True


def test_fetch_passes_linkedin_fetch_description_to_scraper():
    calls = []

    def fake(**kw):
        calls.append(kw)
        return [_jobspy_row(title="AI Engineer", job_url=f"https://x/{len(calls)}")]

    adapter = JobSpyAdapter(search_terms=["t"], linkedin_fetch_description=True,
                            scraper=fake, captured_date="2026-07-13")
    adapter.fetch(_Q())
    assert calls and all(c["linkedin_fetch_description"] is True for c in calls)

    calls.clear()
    JobSpyAdapter(search_terms=["t"], scraper=fake, captured_date="2026-07-13").fetch(_Q())
    assert all(c["linkedin_fetch_description"] is False for c in calls)           # default off
