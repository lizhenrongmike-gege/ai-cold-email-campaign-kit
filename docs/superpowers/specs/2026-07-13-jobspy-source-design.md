# Design — JobSpy multi-board source (Stage 1 discovery expansion)

> Spec for adding **JobSpy** (`python-jobspy`) as a role-level discovery source, so Stage 1
> reaches the big consumer job boards (Indeed / Google / ZipRecruiter / LinkedIn) that our
> ATS-based (`ashby_jobs`) and YC (`apify_yc_jobs`, `yc`) sources miss. Read alongside
> `1-sources.md` (source contract) and `2-filtering.md` (the two-layer filter this source
> feeds). Draft-only, discovery-only posture is unchanged.

## 1. Goal & context

Today Stage 1 discovers roles from YC and the Ashby ATS. This widens the net to the
**mass-market aggregator boards** via **JobSpy** — a maintained, open-source Python library
that scrapes LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter, Bayt, and BDJobs behind one
`scrape_jobs(...)` call and returns a DataFrame. No scraper code of ours.

JobSpy is genuinely **additive**, not overlapping: `ashby_jobs` covers the ATS funnel and
the YC sources cover YC; JobSpy covers the big boards neither touches. It is also the source
`1-sources.md:104` and the `registry.py` comment already earmarked ("Plan 4 … where the
two-layer filter earns its keep").

**Accepted tradeoff, by design.** These boards are noisier and skew toward larger companies
than our ICP (early-stage, generalist). That is exactly what the two-layer filter absorbs:
Layer 1 cuts seniority/YOE deterministically, and the Layer-2 agent pass judges track + stage
fit. Breadth in discovery is safe because Stage 2 is the precision layer.

## 2. Non-negotiables preserved

- **Source-agnostic Stage 1.** The adapter only *normalizes* JobSpy rows into `HiringSignal`.
  No lookups, no enrichment, no source-specific fields leak downstream.
- **No enrichment in Stage 1.** JobSpy sometimes returns `company_num_employees`; we map it
  to `headcount` when present, but never fetch it. Founders/email stay for Stage 3 (Apollo),
  honoring *"Apollo is enrichment, never discovery."*
- **Draft-only, low-volume** posture unchanged. Discovery source only; nothing sends.
- **Maintained tools, not hand-rolled scrapers.** JobSpy is the maintained library; we write
  only thin normalization — the same posture already accepted for `apify_yc_jobs`/`ashby_jobs`.
- **Prove-first enablement.** JobSpy is registered but **not** added to `ENABLED_SOURCES`, so
  the default sweep is unchanged until it is proven — the same discipline as
  `apify_yc_jobs`/`yc`. It runs explicitly via `--sources jobspy` and its own CLI.

## 3. Architecture — purely additive

```
lib/sources/jobspy.py       NEW   JobSpyAdapter -> HiringSignal(job_posting)
lib/sources/registry.py     EDIT  add _jobspy_factory + one _FACTORIES entry (ENABLED_SOURCES unchanged)
requirements.txt            EDIT  add python-jobspy>=1.1.80
1-sources.md                EDIT  promote JobSpy from "Later" to a full section
```

No changes to `lib/contract.py`, `lib/discovery.py`, `lib/filtering.py`, `lib/find_roles.py`,
`lib/filters/*`, or the Ashby/YC sources. New rows flow through the existing seen-store dedupe
and the existing two-layer filter unchanged.

### 3.1 Import safety (protects the proven sources)

`registry.py` imports source modules at top level, and `find_roles` imports the registry on
every run. So `jobspy.py` must **not** import `python-jobspy` at module top — a missing
package would crash the whole pipeline (including Ashby). Instead:

- `from jobspy import scrape_jobs` is done **lazily inside `fetch()`** (via a small
  `_default_scraper()` helper), raising a clear
  `RuntimeError("python-jobspy not installed; run: pip install python-jobspy")` only when
  JobSpy is actually run.
- Importing `registry.py` / running `find_roles` therefore works even before
  `python-jobspy` is installed. Covered by a test.

### 3.2 Injectable scraper (testability without network or pandas)

`JobSpyAdapter(..., scraper=None)`. When `scraper` is `None`, `fetch()` lazily loads
`scrape_jobs`. Tests inject a fake `scraper` returning a **list of dicts** (no network, no
pandas). `fetch()` normalizes either shape:

```python
result = self._scraper(**call)
rows = result.to_dict("records") if hasattr(result, "to_dict") else list(result)
```

## 4. The 2×2 sweep matrix (tracks × locations)

**Why a matrix — the key difference from Ashby.** Ashby pulls *every* job from a company
board and filters location **client-side** afterward (that is why `find_roles` keeps
`DiscoveryQuery.locations=[]` and lets the downstream `matches_location` gate do the work).
JobSpy is the opposite: `location` and `is_remote` are **server-side query params** sent to
each board. You cannot "pull all locations then filter" — you must *ask* each board for a
specific location/remote combination. And JobSpy search is keyword-based, so each track needs
its own `search_term`. Hence a 2×2 matrix:

```
search_term (per track)  ×  location spec (per location)
  "AI engineer"          ×  {SF-based, remote}
  "go to market"         ×  {SF-based, remote}
  = 4 sweeps: remote-ai + sf-ai + remote-gtm + sf-gtm
```

Each sweep is one `scrape_jobs` call that internally hits all configured boards concurrently,
so it is **4 calls, not 16**. Collapsing to one broad call (`location="United States"`, no
remote flag) was rejected: it returns onsite jobs from *everywhere* (NYC, Austin, …) and loses
the SF-only + remote-only precision.

**Location wiring — baked default matrix, no orchestrator change (decided).** The adapter
carries a fixed default matrix `[sf, remote]`; the factory bakes it in. The adapter does
**not** read the `--location` flag at fetch time. When a run narrows with `--location sf` or
`--location remote`, the existing downstream `matches_location` gate narrows the **output**;
JobSpy still fetches both quadrants (a small, accepted over-fetch). This keeps the proven
orchestrator untouched and matches the daily both-tracks/both-locations sweep by default.

**Location specs** (label → JobSpy params):

| Label | `location` | `is_remote` | Targets |
|---|---|---|---|
| `sf` | `"San Francisco, CA"` | `None` | onsite/hybrid roles in SF |
| `remote` | `"United States"` | `True` | US-remote roles |

**Search terms** (per track, drive each board's keyword search; the *title regex* in §6 does
the precise gating):

| Track | `search_term` |
|---|---|
| `ai_eng` | `"AI engineer"` |
| `gtm_eng` | `"go to market"` |

Every returned row still carries its own `location`/`is_remote`, which the downstream
`matches_location` gate re-checks — defense in depth against a board returning an off-target row.

## 5. `fetch()` algorithm

```
for search_term in self.search_terms:          # one per track
    for spec in self.location_specs:            # sf, remote
        call scrape_jobs(site_name=self.sites, search_term=search_term,
                         google_search_term=search_term, location=spec.location,
                         is_remote=spec.is_remote, results_wanted=self.results_per_query,
                         hours_old=self.hours_old, country_indeed="usa",
                         description_format="markdown")
        collect rows
dedupe rows on (job_url_direct or job_url)      # within-batch; core seen-store dedupes across runs
keep rows whose title matches self.title_regex  # parity with ashby_jobs (§6)
normalize each -> HiringSignal
sort freshest-first (date_posted desc)
return out[:limit]                              # source-total cap
```

- `results_per_query` (per combo, default 25) governs per-quadrant recall; `limit`
  (source total, default 50) caps the union after dedupe/title-filter/sort — so all four
  quadrants get representation and the source still has a ceiling.
- Recency: JobSpy's `hours_old` filters server-side; the authoritative gate remains
  `find_roles.within_hours` on `date_posted`. Rows with a blank `date_posted` are dropped by
  that downstream gate (conservative, accepted).

## 6. Title-regex parity with Ashby

JobSpy's keyword search is fuzzy. To tighten it to the **identical** title net the rest of the
pipeline uses, the adapter applies `union_keyword(tracks, broad)` — **imported from
`ashby_jobs`** — as a case-insensitive title regex on each row. Single source of truth for the
title regex; no duplicated judgment. `--broad` widens it exactly as it does for Ashby. This is
a deliberate reuse; if the shared regex ever needs to live in a neutral module, that extraction
is a later, separate change.

## 7. Field mapping (JobSpy row → `HiringSignal`)

`normalize(row, captured_date, track_hint="")`:

| JobSpy field | `HiringSignal` |
|---|---|
| `company` | `company` |
| `job_url_direct` (else `job_url`) | `signal_url` |
| `company_url_direct`/`company_url` → `registrable_domain` | `domain` |
| `title` | `title` |
| `location` | `location` |
| `is_remote` (bool) | `is_remote` → `"true"`/`"false"`/`""` |
| `date_posted` (already `YYYY-MM-DD`) | `date_posted` |
| `job_type` | `job_type` |
| `interval`/`min_amount`/`max_amount`/`currency` (else `salary_source`) | `salary` (built string) |
| `description` | `description` |
| `company_num_employees` | `headcount` |
| `site`, `company_industry`, `id` | `raw_notes` (pipe-joined) |
| — | `source="jobspy"`, `signal_type="job_posting"`, `track_hint=""` (both-track sweep; Layer 2 assigns) |
| — (JobSpy has none) | `founded`, `people` = `""` |

`dedupe_key` is computed by the core (`run_discovery`) as the standard **normalized company +
normalized title** — unchanged.

## 8. Registry wiring (`lib/sources/registry.py`)

```python
def _jobspy_factory(query, broad=False):
    return JobSpyAdapter(
        search_terms=[SEARCH_TERM_BY_TRACK[t] for t in (query.tracks or DEFAULT_TRACKS)],
        title_regex=union_keyword(getattr(query, "tracks", []) or [], broad),
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        # location_specs defaults to [sf, remote] inside the adapter
    )

_FACTORIES = {"ashby_jobs": _ashby_factory, "jobspy": _jobspy_factory}
ENABLED_SOURCES = ["ashby_jobs"]   # jobspy runs via --sources jobspy until proven
```

`ENABLED_SOURCES` is **unchanged**. Flipping JobSpy into the default sweep later is a one-word
change, noted in a comment.

## 9. CLI (`__main__`), mirroring `ashby_jobs`

```bash
python3 -m lib.sources.jobspy --track ai_eng --limit 50
python3 -m lib.sources.jobspy --track gtm_eng --hours-old 336 --limit 50
python3 -m lib.sources.jobspy --sites indeed,google --limit 25          # drop the flaky boards
python3 -m lib.sources.jobspy --search-term "forward deployed engineer" --limit 25
```

| Flag | Meaning |
|---|---|
| `--track {ai_eng,gtm_eng}` | narrow to one profile; sets its search term, title regex, and `track_hint`. Omit → both tracks. |
| `--search-term TEXT` | override the per-track search term(s) with a single term |
| `--sites LIST` | comma list of boards; default `indeed,google,zip_recruiter,linkedin` |
| `--hours-old N` | recency window (default 168 = 7 days) |
| `--results-per-query N` | per-quadrant recall (default 25) |
| `--limit N` | source-total cap on freshest rows (default 50) |
| `--broad` | widen the title regex (same Tier-B alternation as Ashby) |

Ends by calling `run_discovery(adapter, query, captured_date)` → appends to
`outputs/signals.csv` and prints `"[1] DISCOVER (jobspy): N new signals -> outputs/signals.csv"`.

## 10. Testing — `tests/test_jobspy.py` (mirror `test_ashby_jobs.py`)

All with an injected fake `scraper` returning a list of dicts — **no live API, no pandas.**

- `normalize()` field mapping on a sample JobSpy record: salary build from
  `interval`/`min`/`max`; `is_remote` → `"true"/"false"/""`; `domain` via `registrable_domain`;
  `headcount` from `company_num_employees`; `raw_notes` includes `site`.
- `fetch()` runs the 2×2 matrix (assert the fake scraper is called once per
  search_term × location spec = 4 calls) and passes each spec's `location`/`is_remote`.
- `fetch()` applies the title regex (drops off-topic titles), caps at `limit`, sorts
  freshest-first, and dedupes duplicate URLs across quadrants.
- **Import safety:** importing `lib.sources.registry` succeeds with `python-jobspy` absent
  (top-level import must not require it).
- Registry: `build_adapters(query, ["jobspy"])` returns a `JobSpyAdapter`; unknown-source
  error path unchanged.
- `find_roles --sources jobspy` with an injected `discover` (mirror `test_find_roles`) runs
  the adapter without touching the network.
- Full suite stays green: `python3 -m pytest -q`.

## 11. Docs to update

- `1-sources.md`: new "JobSpy multi-board adapter" section (boards, deps, the 2×2 matrix, the
  title-regex parity, CLI); drop JobSpy from the "Later adapters" bullet.

## 12. Limitations & risks (accepted)

- **Big-board noise / larger-company skew.** Mitigation: two-layer filter + Layer-2 judgment;
  this is the source "where the filter earns its keep."
- **LinkedIn reliability.** LinkedIn rate-limits/blocks and may need proxies; unattended runs
  can partially fail. Mitigation: it is one of four boards, easily dropped via `--sites`; a
  failed board does not fail the run. No proxy/credential engineering in v1 (documented).
- **Heavier deps.** `python-jobspy` pulls in `pandas` + `tls-client`. Accepted; isolated to
  this source via lazy import.
- **Over-fetch on narrowed `--location`.** A `--location remote` run still fetches SF and drops
  it downstream. Accepted (low-volume tool; keeps the orchestrator untouched).
- **Blank `date_posted` from some boards.** Those rows are dropped by the downstream recency
  gate. Accepted (conservative).

## 13. Out of scope

Glassdoor/Bayt/BDJobs by default (opt-in via `--sites`), proxy/credential handling, auto-
enabling JobSpy in the default sweep, scheduling, and anything that sends. JobSpy-only,
discovery-only.

## 14. Build sequence (for the plan)

1. `requirements.txt` — add `python-jobspy>=1.1.80`.
2. `lib/sources/jobspy.py` — `JobSpyAdapter` (lazy import, injectable scraper, 2×2 matrix,
   `normalize()`, title-regex parity) + CLI + per-track search terms + location specs.
3. `tests/test_jobspy.py` — mapping / matrix / title-filter / import-safety / registry (TDD).
4. `lib/sources/registry.py` — add `_jobspy_factory` + `_FACTORIES` entry (ENABLED_SOURCES
   unchanged); extend `test_registry.py`.
5. Docs (§11).
