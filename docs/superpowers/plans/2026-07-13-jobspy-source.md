# JobSpy Multi-Board Source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add JobSpy (`python-jobspy`) as a Stage-1 discovery source that sweeps Indeed / Google / ZipRecruiter / LinkedIn for AI and GTM roles across the SF Bay Area and US-remote, emitting `HiringSignal` records into the existing pipeline.

**Architecture:** A thin `JobSpyAdapter` (`lib/sources/jobspy.py`) conforming to the source contract (`name` + `fetch(query) -> list[HiringSignal]`). It runs a 2×2 sweep matrix (2 tracks × {bay_area, remote}) via JobSpy's `scrape_jobs`, normalizes rows into `HiringSignal`, and is registered in `registry.py` but NOT auto-enabled. `python-jobspy` is lazy-imported so it can't break the proven sources. One shared change widens the location gate to the greater Bay Area.

**Tech Stack:** Python 3, `python-jobspy` (lazy-imported; pulls `pandas`+`tls-client`), `pytest`. Existing: `lib/contract.py`, `lib/discovery.py`, `lib/sources/ashby_jobs.py` (reused `union_keyword`).

## Global Constraints

- **Python 3 only.** JobSpy performs its own HTTP; do not add `urllib`-based networking.
- **`python-jobspy>=1.1.80`, lazy-imported.** `from jobspy import scrape_jobs` happens only inside a helper called at fetch time — never at module top. Importing `lib.sources.registry` must succeed with the package absent. (Naming: our module is `lib.sources.jobspy`; under absolute imports the lazy `from jobspy import ...` targets the installed top-level package — no conflict.)
- **Discovery-only / draft-only.** This source only normalizes; it never enriches, scores, or sends.
- **Thin adapter, mechanics only.** No fit decisions in the adapter — the two-layer filter downstream is the precision layer.
- **Recall-first.** Comprehensive board `search_term`; client-side title filter OFF by default (avoid false negatives).
- **`ENABLED_SOURCES` stays `["ashby_jobs"]`** (prove-first). JobSpy runs via `--sources jobspy` / its own CLI.
- **Tests use injected fakes** — no live API, no `pandas` import in tests.
- **No secrets in output/logs.** JobSpy needs no API key.
- Commit messages end with: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

### Task 1: Widen the Bay-Area location gate

**Files:**
- Modify: `lib/filters/location.py:7`
- Test: `tests/test_location_filter.py`

**Interfaces:**
- Consumes: `matches_location(signal, mode)` (existing, unchanged signature).
- Produces: nothing new — only broadens which `location` strings pass `mode="sf"`/`"both"`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_location_filter.py`:

```python
def test_sf_mode_accepts_greater_bay_area():
    for city in ["Sunnyvale, CA", "Menlo Park, CA", "San Jose, CA",
                 "Santa Clara, CA", "Redwood City, CA", "Cupertino, CA"]:
        assert matches_location(_sig(location=city), "sf") is True, city


def test_sf_mode_still_rejects_non_bay_area():
    assert matches_location(_sig(location="London"), "sf") is False
    assert matches_location(_sig(location="Berlin", is_remote="true"), "sf") is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_location_filter.py::test_sf_mode_accepts_greater_bay_area -v`
Expected: FAIL — "Sunnyvale, CA" does not match the current `_SF_RE`.

- [ ] **Step 3: Widen the regex**

In `lib/filters/location.py`, replace line 7:

```python
_SF_RE = re.compile(r"san francisco|\bsf\b|bay area|palo alto|south bay|mountain view", re.I)
```

with:

```python
_SF_RE = re.compile(
    r"san francisco|\bsf\b|bay area|palo alto|south bay|mountain view|"
    r"menlo park|sunnyvale|santa clara|san jose|cupertino|redwood city|"
    r"san mateo|los altos|foster city",
    re.I,
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_location_filter.py -v`
Expected: PASS — all cases including the pre-existing `test_sf_mode`/`test_both_mode`.

- [ ] **Step 5: Commit**

```bash
git add lib/filters/location.py tests/test_location_filter.py
git commit -m "$(printf 'feat: widen SF location gate to greater Bay Area\n\nAccept peninsula/South Bay hubs (Menlo Park, Sunnyvale, Santa Clara,\nSan Jose, Cupertino, Redwood City, ...) so JobSpy Bay Area roles survive\nthe location gate. Benefits Ashby too.\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

### Task 2: JobSpy module scaffold + `normalize()` field mapping

**Files:**
- Modify: `requirements.txt`
- Create: `lib/sources/jobspy.py`
- Test: `tests/test_jobspy.py`

**Interfaces:**
- Consumes: `HiringSignal`, `registrable_domain` from `lib.contract`; `compute_dedupe_key` (test only); `union_keyword` from `lib.sources.ashby_jobs`.
- Produces (used by Tasks 3–5):
  - `DEFAULT_SITES: list[str]`, `DEFAULT_TRACKS: list[str]`, `SEARCH_TERM_BY_TRACK: dict`, `BROAD_SUFFIX: dict`.
  - `LocationSpec(label:str, location:str, distance:int|None, is_remote:bool|None)` frozen dataclass; `DEFAULT_LOCATION_SPECS: list[LocationSpec]`.
  - `search_term_for(track:str, broad:bool=False) -> str`.
  - `_default_scraper() -> callable` (raises `RuntimeError` if `python-jobspy` missing).
  - `JobSpyAdapter(search_terms, location_specs=None, sites=None, hours_old=168, results_per_query=25, max_results=None, title_regex=None, captured_date=None, track_hint="", country_indeed="usa", scraper=None)` with `name="jobspy"` and `@staticmethod normalize(row:dict, captured_date:str, track_hint:str="") -> HiringSignal`.

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:

```
python-jobspy>=1.1.80
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_jobspy.py`:

```python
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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m pytest tests/test_jobspy.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lib.sources.jobspy'`.

- [ ] **Step 4: Create the module scaffold + normalize**

Create `lib/sources/jobspy.py`:

```python
"""
JobSpy multi-board source adapter. Runs the maintained `python-jobspy` library across
LinkedIn / Indeed / Google / ZipRecruiter and emits role-level HiringSignal records.

Recall-first: a comprehensive board search term per track, no client-side title filter by
default (the two-layer filter downstream is the precision layer). `python-jobspy` is
lazy-imported so a missing package never breaks the registry / other sources.

CLI:
    python3 -m lib.sources.jobspy --track ai_eng --limit 50
    python3 -m lib.sources.jobspy --sites indeed,google --limit 25
    python3 -m lib.sources.jobspy --track ai_eng --title-filter --limit 25
"""
import argparse
import re
from dataclasses import dataclass
from datetime import date

from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery
from lib.sources.ashby_jobs import union_keyword

load_dotenv()

DEFAULT_SITES = ["indeed", "google", "zip_recruiter", "linkedin"]
DEFAULT_TRACKS = ["ai_eng", "gtm_eng"]

SEARCH_TERM_BY_TRACK = {
    "ai_eng": ('"AI engineer" OR "machine learning" OR "applied AI" OR LLM OR '
               '"generative AI" OR agentic OR "AI agent" OR "forward deployed"'),
    "gtm_eng": ('"go to market" OR "growth engineer" OR "revenue operations" OR revops OR '
                '"sales engineer" OR "solutions engineer" OR "developer relations" OR '
                '"developer advocate" OR "demand generation"'),
}
BROAD_SUFFIX = {
    "ai_eng": (' OR "founding engineer" OR "member of technical staff" OR '
               '"software engineer" OR "full stack"'),
    "gtm_eng": ' OR "product manager" OR marketing OR "business development" OR BDR OR SDR',
}


@dataclass(frozen=True)
class LocationSpec:
    label: str
    location: str
    distance: int | None
    is_remote: bool | None


DEFAULT_LOCATION_SPECS = [
    LocationSpec("bay_area", "San Francisco, CA", 50, None),
    LocationSpec("remote", "United States", None, True),
]


def search_term_for(track, broad=False):
    """Resolve the comprehensive board search term for a track (+broad vocabulary)."""
    base = SEARCH_TERM_BY_TRACK.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


def _default_scraper():
    """Lazily load python-jobspy so a missing package never breaks module import."""
    try:
        from jobspy import scrape_jobs
    except ImportError:
        raise RuntimeError(
            "python-jobspy not installed; run: pip install python-jobspy"
        ) from None
    return scrape_jobs


def _str(value):
    return "" if value is None else str(value)


def _date_prefix(value):
    return _str(value)[:10] if value else ""


def _salary(row):
    lo, hi = row.get("min_amount"), row.get("max_amount")
    cur = row.get("currency") or "USD"
    interval = row.get("interval")
    if lo and hi:
        base = f"{cur} {lo}-{hi}"
        return f"{base} / {interval}" if interval else base
    if lo:
        return f"{cur} {lo}+"
    return ""


class JobSpyAdapter:
    name = "jobspy"

    def __init__(self, search_terms, location_specs=None, sites=None,
                 hours_old=168, results_per_query=25, max_results=None,
                 title_regex=None, captured_date=None, track_hint="",
                 country_indeed="usa", scraper=None):
        self.search_terms = list(search_terms)
        self.location_specs = location_specs or DEFAULT_LOCATION_SPECS
        self.sites = sites or list(DEFAULT_SITES)
        self.hours_old = hours_old
        self.results_per_query = results_per_query
        self.max_results = max_results
        self.title_pattern = re.compile(title_regex, re.I) if title_regex else None
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.country_indeed = country_indeed
        self._scraper = scraper  # None -> lazy scrape_jobs

    @staticmethod
    def normalize(row, captured_date, track_hint=""):
        is_remote_val = row.get("is_remote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            row.get("site"), row.get("company_industry"), row.get("id"),
        ] if p)
        return HiringSignal(
            source="jobspy",
            signal_type="job_posting",
            company=_str(row.get("company")),
            signal_url=_str(row.get("job_url_direct") or row.get("job_url")),
            captured_date=captured_date,
            domain=registrable_domain(
                row.get("company_url_direct") or row.get("company_url") or ""),
            title=_str(row.get("title")),
            track_hint=track_hint,
            location=_str(row.get("location")),
            is_remote=is_remote,
            date_posted=_date_prefix(row.get("date_posted")),
            job_type=_str(row.get("job_type")),
            salary=_salary(row),
            description=_str(row.get("description")),
            headcount=_str(row.get("company_num_employees")),
            raw_notes=raw_notes,
        )
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_jobspy.py -v`
Expected: PASS (4 tests).

- [ ] **Step 6: Commit**

```bash
git add requirements.txt lib/sources/jobspy.py tests/test_jobspy.py
git commit -m "$(printf 'feat: JobSpy adapter scaffold + normalize field mapping\n\nModule constants, LocationSpec, search_term_for, lazy scraper loader, and\nnormalize() JobSpy row -> HiringSignal. Fetch/CLI follow.\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

### Task 3: `fetch()` — 2×2 matrix, dedupe, optional title filter, failure tolerance

**Files:**
- Modify: `lib/sources/jobspy.py`
- Test: `tests/test_jobspy.py`

**Interfaces:**
- Consumes: `JobSpyAdapter.__init__`, `normalize`, `_default_scraper`, `LocationSpec`, `DEFAULT_LOCATION_SPECS` (Task 2).
- Produces (used by Task 5 registry + integration): `JobSpyAdapter.fetch(query) -> list[HiringSignal]`. Calls the injected/lazy scraper once per `search_term × location_spec`; passes `distance` only for specs where it is not `None`, `is_remote` only where not `None`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_jobspy.py`:

```python
from lib.sources.jobspy import LocationSpec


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_jobspy.py -k fetch -v`
Expected: FAIL with `AttributeError: 'JobSpyAdapter' object has no attribute 'fetch'`.

- [ ] **Step 3: Implement `fetch` + `_scrape_combo`**

Append these methods to `class JobSpyAdapter` in `lib/sources/jobspy.py` (after `normalize`):

```python
    def _scrape(self, **call):
        scraper = self._scraper or _default_scraper()
        return scraper(**call)

    def _scrape_combo(self, term, spec, hours_old):
        google_term = f"{term} jobs near {spec.location}" if spec.location else term
        call = dict(
            site_name=self.sites, search_term=term, google_search_term=google_term,
            location=spec.location, results_wanted=self.results_per_query,
            hours_old=hours_old, country_indeed=self.country_indeed,
            description_format="markdown",
        )
        if spec.distance is not None:
            call["distance"] = spec.distance
        if spec.is_remote is not None:
            call["is_remote"] = spec.is_remote
        try:
            result = self._scrape(**call)
        except Exception as e:                               # one board/combo must not fail the sweep
            print(f"[jobspy] combo failed ({spec.label}, {term[:24]}...): {e}")
            return []
        return result.to_dict("records") if hasattr(result, "to_dict") else list(result)

    def fetch(self, query):
        hours_old = getattr(query, "hours_old", self.hours_old)
        limit = self.max_results or getattr(query, "limit", 100)
        collected = []
        for term in self.search_terms:
            for spec in self.location_specs:
                collected.extend(self._scrape_combo(term, spec, hours_old))
        seen, rows = set(), []
        for r in collected:
            key = r.get("job_url_direct") or r.get("job_url") or ""
            if key and key in seen:
                continue
            seen.add(key)
            rows.append(r)
        signals = [self.normalize(r, self.captured_date, self.track_hint) for r in rows]
        if self.title_pattern:
            signals = [s for s in signals if self.title_pattern.search(s.title or "")]
        signals.sort(key=lambda s: s.date_posted, reverse=True)  # freshest first
        return signals[:limit]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_jobspy.py -v`
Expected: PASS (all Task 2 + Task 3 tests).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/jobspy.py tests/test_jobspy.py
git commit -m "$(printf 'feat: JobSpy fetch — 2x2 sweep matrix + dedupe + optional title filter\n\nRuns one scrape per search_term x location spec, tolerates a failing\ncombo, dedupes by URL, applies the title regex only when set, sorts\nfreshest-first, caps at limit. Lazy scraper raises a clear error if\npython-jobspy is absent.\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

### Task 4: CLI entry point (`__main__`)

**Files:**
- Modify: `lib/sources/jobspy.py`
- Test: `tests/test_jobspy.py`

**Interfaces:**
- Consumes: `search_term_for`, `union_keyword`, `LocationSpec`, `JobSpyAdapter`, `run_discovery`, `DiscoveryQuery`.
- Produces: a runnable `python3 -m lib.sources.jobspy` that appends to `outputs/signals.csv`. Also a module-level `build_cli_adapter(args) -> JobSpyAdapter` helper so the arg-wiring is unit-testable without argparse/network.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_jobspy.py`:

```python
import argparse
from lib.sources.jobspy import build_cli_adapter


def _args(**over):
    base = dict(track=None, search_term=None, sites="indeed,google",
                hours_old=168, distance=40, results_per_query=25, limit=50,
                broad=False, title_filter=False)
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_jobspy.py -k cli -v`
Expected: FAIL — `ImportError: cannot import name 'build_cli_adapter'`.

- [ ] **Step 3: Implement `build_cli_adapter` + `__main__`**

Append to `lib/sources/jobspy.py`:

```python
def build_cli_adapter(args):
    """Wire parsed CLI args into a JobSpyAdapter (unit-testable, no network)."""
    tracks = [args.track] if args.track else DEFAULT_TRACKS
    if args.search_term:
        search_terms = [args.search_term]
    else:
        search_terms = [search_term_for(t, args.broad) for t in tracks]
    title_regex = union_keyword(tracks, args.broad) if args.title_filter else None
    sites = [s.strip() for s in args.sites.split(",") if s.strip()]
    specs = [
        LocationSpec("bay_area", "San Francisco, CA", args.distance, None),
        LocationSpec("remote", "United States", None, True),
    ]
    return JobSpyAdapter(
        search_terms=search_terms, location_specs=specs, sites=sites,
        hours_old=args.hours_old, results_per_query=args.results_per_query,
        max_results=args.limit, title_regex=title_regex,
        track_hint=args.track or "",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull jobs across boards via JobSpy -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"], default=None,
                    help="Narrow to one profile; sets its search term + track_hint. "
                         "Omit to sweep both tracks.")
    ap.add_argument("--search-term", default=None,
                    help="Override the per-track search term(s) with a single term.")
    ap.add_argument("--sites", default=",".join(DEFAULT_SITES),
                    help="Comma list of boards (default: indeed,google,zip_recruiter,linkedin).")
    ap.add_argument("--hours-old", type=int, default=168, help="Recency window (default 168 = 7d).")
    ap.add_argument("--distance", type=int, default=50, help="Radius (mi) for the bay_area sweep.")
    ap.add_argument("--results-per-query", type=int, default=25, help="Per-quadrant recall.")
    ap.add_argument("--limit", type=int, default=50, help="Source-total cap on freshest rows.")
    ap.add_argument("--broad", action="store_true", help="Widen the board search term (Tier-B vocab).")
    ap.add_argument("--title-filter", action="store_true",
                    help="Opt into the client-side title regex net (off by default).")
    args = ap.parse_args()

    adapter = build_cli_adapter(args)
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [], locations=[],
        hours_old=args.hours_old, limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (jobspy): {len(new)} new signals -> outputs/signals.csv")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_jobspy.py -v`
Expected: PASS (all).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/jobspy.py tests/test_jobspy.py
git commit -m "$(printf 'feat: JobSpy CLI (build_cli_adapter + __main__)\n\nMirrors the ashby_jobs CLI idiom: --track/--search-term/--sites/--broad/\n--title-filter/--distance -> run_discovery. Arg wiring is unit-tested\nvia build_cli_adapter (no network).\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

### Task 5: Register JobSpy + prove the sweep path

**Files:**
- Modify: `lib/sources/registry.py`
- Test: `tests/test_registry.py`

**Interfaces:**
- Consumes: `JobSpyAdapter`, `search_term_for`, `DEFAULT_TRACKS` from `lib.sources.jobspy`; `build_adapters` (existing).
- Produces: `_FACTORIES["jobspy"]`; `build_adapters(query, ["jobspy"])` returns a configured `JobSpyAdapter` with `title_regex=None` (recall-first). `ENABLED_SOURCES` unchanged.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_registry.py`:

```python
def test_build_jobspy_adapter_both_tracks_recall_first():
    [ad] = build_adapters(_q(["ai_eng", "gtm_eng"]), sources=["jobspy"])
    assert ad.name == "jobspy"
    assert len(ad.search_terms) == 2                         # both tracks resolved
    assert ad.title_pattern is None                          # title filter off by default


def test_jobspy_not_in_default_enabled_sources():
    assert "jobspy" not in ENABLED_SOURCES                   # prove-first


def test_registry_imports_without_python_jobspy():
    # Structural guarantee: importing the registry must not require the PyPI package.
    import importlib
    import lib.sources.registry as reg
    importlib.reload(reg)
    assert "jobspy" in reg._FACTORIES


def test_sweep_routes_to_jobspy_without_network():
    # Mirror test_find_roles: --sources jobspy builds + runs the adapter via the
    # registry through an injected discover (no scrape_jobs, no network).
    from lib.find_roles import sweep
    seen = []

    def fake_discover(adapter, query, captured_date):
        seen.append(adapter.name)
        return []

    sweep(_q(["ai_eng"]), sources=["jobspy"], broad=False, discover=fake_discover)
    assert seen == ["jobspy"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_registry.py -k jobspy -v`
Expected: FAIL — `unknown source(s): ['jobspy']`.

- [ ] **Step 3: Wire the factory into the registry**

In `lib/sources/registry.py`, add the import beneath the existing Ashby import:

```python
from lib.sources.jobspy import JobSpyAdapter, search_term_for, DEFAULT_TRACKS
```

Add the factory beneath `_ashby_factory`:

```python
def _jobspy_factory(query, broad=False):
    tracks = getattr(query, "tracks", []) or DEFAULT_TRACKS
    return JobSpyAdapter(
        search_terms=[search_term_for(t, broad) for t in tracks],
        title_regex=None,                       # recall-first: precision is downstream
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
    )
```

Replace the `_FACTORIES` dict:

```python
_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    "jobspy": _jobspy_factory,
    # add future sources here: "greenhouse": _greenhouse_factory, ...
}

ENABLED_SOURCES = ["ashby_jobs"]  # jobspy is registered but prove-first: run via --sources jobspy
```

- [ ] **Step 4: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS — all tests green, including `test_registry.py`, `test_jobspy.py`, `test_location_filter.py`, and the untouched `test_find_roles.py` (`--sources jobspy` routes through `sweep` → `build_adapters` → the new factory).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/registry.py tests/test_registry.py
git commit -m "$(printf 'feat: register JobSpy source (prove-first, not auto-enabled)\n\n_jobspy_factory resolves per-track search terms; title filter off\n(recall-first). ENABLED_SOURCES unchanged — run via --sources jobspy.\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

### Task 6: Document the source

**Files:**
- Modify: `1-sources.md`

**Interfaces:** none (docs only).

- [ ] **Step 1: Add the JobSpy section**

In `1-sources.md`, after the "Ashby all-companies adapter" section and before "## Later adapters", insert:

```markdown
## JobSpy multi-board adapter (`lib/sources/jobspy.py`) — via `python-jobspy`

Mass-market board source. Runs the maintained open-source `python-jobspy` library across
**Indeed / Google / ZipRecruiter / LinkedIn** (opt-in: Glassdoor/Bayt/BDJobs) in one
`scrape_jobs` call per query, emitting `job_posting` signals with `source=jobspy`. Covers the
big consumer boards that the ATS (Ashby) and YC sources miss. Requires `pip install
python-jobspy` (lazy-imported — absence never breaks other sources).

**2×2 sweep matrix.** Unlike Ashby (pull-all-then-filter), JobSpy's location/remote are
server-side, so it sweeps `{ai_eng, gtm_eng} × {bay_area, remote}` = 4 queries: the
`bay_area` spec anchors `San Francisco, CA` with a 50-mile radius (covers Menlo Park,
Sunnyvale, Santa Clara, San Jose, ...); the `remote` spec is US-remote. The downstream
`matches_location` gate (widened to the greater Bay Area) narrows output for `--location
sf`/`remote`.

**Recall-first.** The board `search_term` is a comprehensive boolean-OR per track; there is
**no client-side title filter by default** (that would drop off-vocabulary titles like
"Member of Technical Staff"). Precision is the downstream two-layer filter's job.
`--title-filter` opts into the tighter net; `--broad` widens the search vocabulary.

Registered but **not** in `ENABLED_SOURCES` (prove-first). Run explicitly:

​```bash
python3 -m lib.sources.jobspy --track ai_eng --limit 50
python3 -m lib.find_roles --sources jobspy --location both --hours-old 168
python3 -m lib.sources.jobspy --sites indeed,google --limit 25   # drop the flaky boards
​```
```

Then remove the JobSpy bullet from the "## Later adapters" list (the `- **JobSpy** ...` line).

- [ ] **Step 2: Commit**

```bash
git add 1-sources.md
git commit -m "$(printf 'docs: document the JobSpy multi-board source in 1-sources.md\n\nCo-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>')"
```

---

## Verification (after all tasks)

- [ ] `python3 -m pytest -q` — full suite green.
- [ ] `python3 -c "import lib.sources.registry"` — succeeds (import safety).
- [ ] Optional live smoke (needs `pip install python-jobspy`, real network):
  `python3 -m lib.sources.jobspy --track ai_eng --sites indeed --limit 5` — appends rows to `outputs/signals.csv`.
