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

**Recall-first posture (decided).** These boards are noisier and skew toward larger companies
than our ICP (early-stage, generalist). That is exactly what the two-layer filter absorbs, so
this source is tuned for **recall over precision**: cast a wide net at discovery and let the
real gates cut. Concretely — a comprehensive board search term and **no client-side title
filter by default** (§6), because the downstream recency + location + Layer-1 (seniority/YOE)
+ Layer-2 (agent track/fit) gates are the precision layer. The goal is **no false negatives**
at the source.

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

## 3. Architecture — additive, plus one shared gate widening

```
lib/sources/jobspy.py       NEW   JobSpyAdapter -> HiringSignal(job_posting)
lib/sources/registry.py     EDIT  add _jobspy_factory + one _FACTORIES entry (ENABLED_SOURCES unchanged)
lib/filters/location.py     EDIT  widen _SF_RE to the greater SF Bay Area / peninsula (§4)
requirements.txt            EDIT  add python-jobspy>=1.1.80
1-sources.md                EDIT  promote JobSpy from "Later" to a full section
```

No changes to `lib/contract.py`, `lib/discovery.py`, `lib/filtering.py`, `lib/find_roles.py`,
`lib/filters/layer1.py`, `lib/filters/recency.py`, or the Ashby/YC sources. New rows flow
through the existing seen-store dedupe and two-layer filter unchanged. The one shared edit
(`location.py`) is a targeted improvement that also benefits Ashby (§4) and must not regress
`tests/test_location_filter.py`.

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
JobSpy is the opposite: `location`, `distance`, and `is_remote` are **server-side query
params** sent to each board. You cannot "pull all locations then filter" — you must *ask*
each board for a specific location/remote combination. And JobSpy search is keyword-based, so
each track needs its own `search_term`. Hence a 2×2 matrix:

```
search_term (per track, comprehensive OR)  ×  location spec (per location)
  ai_eng OR-term    ×  {bay_area, remote}
  gtm_eng OR-term   ×  {bay_area, remote}
  = 4 sweeps: remote-ai + bayarea-ai + remote-gtm + bayarea-gtm
```

Each sweep is one `scrape_jobs` call that internally hits all configured boards concurrently,
so it is **4 calls, not 16**. Collapsing to one broad call (`location="United States"`, no
remote flag) was rejected: it returns onsite jobs from *everywhere* (NYC, Austin, …) and loses
the Bay-Area-only + remote-only precision.

**Location wiring — baked default matrix, no orchestrator change (decided).** The adapter
carries a fixed default matrix `[bay_area, remote]`; the factory bakes it in. The adapter does
**not** read the `--location` flag at fetch time. When a run narrows with `--location sf` or
`--location remote`, the existing downstream `matches_location` gate narrows the **output**;
JobSpy still fetches both quadrants (a small, accepted over-fetch). This keeps the proven
orchestrator untouched and matches the daily both-tracks/both-locations sweep by default.

**Location specs** (label → JobSpy params):

| Label | `location` | `distance` | `is_remote` | Targets |
|---|---|---|---|---|
| `bay_area` | `"San Francisco, CA"` | `50` (mi) | `None` | SF + peninsula/South Bay/East Bay (all within ~50 mi): Menlo Park, Palo Alto, Mountain View, Sunnyvale, Santa Clara, San Jose, Cupertino, Redwood City, plus East Bay hubs Oakland, Berkeley, Emeryville, Fremont — 50 mi from SF cannot reach San Jose without also covering the East Bay, so the gate accepts both |
| `remote` | `"United States"` | `None` | `True` | US-remote roles |

`distance` applies to Indeed / LinkedIn / ZipRecruiter / Glassdoor. For the Google board the
location is embedded in `google_search_term` (§6). Default distance is `50`, overridable via
`--distance`.

**Gate widening required for this to work end-to-end.** The downstream `_SF_RE`
(`lib/filters/location.py:7`) currently matches only
`san francisco | sf | bay area | palo alto | south bay | mountain view` — so a fetched
"Sunnyvale, CA" or "Menlo Park, CA" role would be **dropped by the gate**. Widen `_SF_RE` to
add the peninsula/South Bay hubs the radius now surfaces:

```
san francisco|\bsf\b|bay area|palo alto|south bay|mountain view|menlo park|
sunnyvale|santa clara|san jose|cupertino|redwood city|san mateo|los altos|foster city|
oakland|berkeley|emeryville|alameda|fremont|hayward|milpitas|
daly city|san bruno|millbrae|burlingame|campbell|los gatos
```

This benefits Ashby too (same gate). Existing `test_location_filter.py` cases (London/Berlin
excluded, San Francisco/Bay Area included) still pass.

**Search terms** (per track — comprehensive boolean-OR; primary recall lever, board-side). See
§6 for how boards interpret these and the `--broad` widening.

| Track | default `search_term` |
|---|---|
| `ai_eng` | `"AI engineer" OR "machine learning" OR "applied AI" OR LLM OR "generative AI" OR agentic OR "AI agent" OR "forward deployed"` |
| `gtm_eng` | `"go to market" OR "growth engineer" OR "revenue operations" OR revops OR "sales engineer" OR "solutions engineer" OR "developer relations" OR "developer advocate" OR "demand generation"` |

Every returned row still carries its own `location`/`is_remote`, which the downstream
`matches_location` gate re-checks — defense in depth against a board returning an off-target row.

## 5. `fetch()` algorithm

```
for search_term in self.search_terms:          # one per track
    for spec in self.location_specs:            # bay_area, remote
        google_term = f"{search_term} jobs near {spec.location}" if spec.location else search_term
        call scrape_jobs(site_name=self.sites, search_term=search_term,
                         google_search_term=google_term, location=spec.location,
                         distance=spec.distance, is_remote=spec.is_remote,
                         results_wanted=self.results_per_query, hours_old=self.hours_old,
                         country_indeed="usa", description_format="markdown")
        collect rows
dedupe rows on (job_url_direct or job_url)      # within-batch; core seen-store dedupes across runs
if self.title_regex: keep rows whose title matches it   # OFF by default (§6)
normalize each -> HiringSignal
sort freshest-first (date_posted desc)
return out[:limit]                              # source-total cap
```

- `results_per_query` (per combo, default 25) governs per-quadrant recall; `limit`
  (source total, default 50) caps the union after dedupe/(optional)title-filter/sort — so all
  four quadrants get representation and the source still has a ceiling.
- Recency: JobSpy's `hours_old` filters server-side; the authoritative gate remains
  `find_roles.within_hours` on `date_posted`. Rows with a blank `date_posted` are dropped by
  that downstream gate (conservative, accepted).
- A single board failing (e.g. LinkedIn blocked) must not fail the sweep — wrap each
  `scrape_jobs` call so an exception yields `[]` for that combo and logs a warning.

## 6. Search-term & title-filter strategy (recall-first)

**Two distinct layers — do not conflate them:**

1. **`search_term` (board-side, fuzzy):** free text handed to each board's *own* search
   engine — **not** a Python regex. Indeed and Google honor boolean operators
   (`"AI engineer" OR "machine learning" OR agentic`); LinkedIn and ZipRecruiter treat the
   string more loosely but still return relevant results. This is the **recall lever**: it
   decides what each board returns. We send the comprehensive OR term from §4. `--broad`
   appends the wider vocabulary (ai_eng: `OR "founding engineer" OR "member of technical staff" OR "software engineer" OR "full stack"`; gtm_eng: `OR "product manager" OR marketing OR "business development" OR BDR OR SDR`).

2. **Client-side title filter (precise regex):** `union_keyword(tracks, broad)` imported from
   `ashby_jobs`, applied to the title *after* fetch. **OFF by default for JobSpy.** Ashby
   *needs* a title regex because it has no search (it dumps every job on a board). JobSpy
   already searched, so re-applying a title regex would **drop legit roles whose titles lack
   the vocabulary** (e.g. "Member of Technical Staff" at an AI startup) — a false negative we
   explicitly avoid. Precision is delegated to the downstream gates. `--title-filter` opts
   into the regex net for a tighter, lower-volume run.

Net: maximize what the boards return; let recency + location + Layer 1 + Layer 2 cut.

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
    tracks = getattr(query, "tracks", []) or DEFAULT_TRACKS
    return JobSpyAdapter(
        # search_term_for(t, broad) bakes in the broad suffix and .get()s safely
        search_terms=[search_term_for(t, broad) for t in tracks],
        title_regex=None,                  # title filter OFF by default (§6)
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        # location_specs defaults to [bay_area, remote] inside the adapter
    )

_FACTORIES = {"ashby_jobs": _ashby_factory, "jobspy": _jobspy_factory}
ENABLED_SOURCES = ["ashby_jobs"]   # jobspy runs via --sources jobspy until proven
```

`ENABLED_SOURCES` is **unchanged**. Flipping JobSpy into the default sweep later is a one-word
change, noted in a comment. `SEARCH_TERM_BY_TRACK` and the `--broad` suffix vocabulary live in
`jobspy.py` (mirroring how `TRACK_DEFAULT_KEYWORD`/`BROAD_SUFFIX` live in `ashby_jobs.py`).

## 9. CLI (`__main__`), mirroring `ashby_jobs`

```bash
python3 -m lib.sources.jobspy --track ai_eng --limit 50
python3 -m lib.sources.jobspy --track gtm_eng --hours-old 336 --limit 50
python3 -m lib.sources.jobspy --sites indeed,google --limit 25          # drop the flaky boards
python3 -m lib.sources.jobspy --search-term "forward deployed engineer" --limit 25
python3 -m lib.sources.jobspy --track ai_eng --title-filter --limit 25  # tighter, lower volume
```

| Flag | Meaning |
|---|---|
| `--track {ai_eng,gtm_eng}` | narrow to one profile; sets its search term and `track_hint`. Omit → both tracks. |
| `--search-term TEXT` | override the per-track search term(s) with a single term |
| `--sites LIST` | comma list of boards; default `indeed,google,zip_recruiter,linkedin` |
| `--hours-old N` | recency window (default 168 = 7 days) |
| `--distance N` | radius in miles for the bay_area spec (default 50) |
| `--results-per-query N` | per-quadrant recall (default 25) |
| `--limit N` | source-total cap on freshest rows (default 50) |
| `--broad` | widen the board search term with the Tier-B vocabulary (§6) |
| `--title-filter` | opt into the client-side title regex net (off by default) |

Ends by calling `run_discovery(adapter, query, captured_date)` → appends to
`outputs/signals.csv` and prints `"[1] DISCOVER (jobspy): N new signals -> outputs/signals.csv"`.

## 10. Testing — `tests/test_jobspy.py` (mirror `test_ashby_jobs.py`)

All with an injected fake `scraper` returning a list of dicts — **no live API, no pandas.**

- `normalize()` field mapping on a sample JobSpy record: salary build from
  `interval`/`min`/`max`; `is_remote` → `"true"/"false"/""`; `domain` via `registrable_domain`;
  `headcount` from `company_num_employees`; `raw_notes` includes `site`.
- `fetch()` runs the 2×2 matrix (assert the fake scraper is called once per
  search_term × location spec = 4 calls) and passes each spec's `location`/`distance`/`is_remote`.
- `fetch()` with no title regex (default) keeps an off-vocabulary title (e.g. "Member of
  Technical Staff"); with `title_regex` set it drops off-topic titles.
- `fetch()` caps at `limit`, sorts freshest-first, and dedupes duplicate URLs across quadrants.
- `fetch()` tolerates a board/combo raising — that combo yields `[]`, the run continues.
- **Import safety:** importing `lib.sources.registry` succeeds with `python-jobspy` absent
  (top-level import must not require it).
- Registry: `build_adapters(query, ["jobspy"])` returns a `JobSpyAdapter`; unknown-source
  error path unchanged.
- `find_roles --sources jobspy` with an injected `discover` (mirror `test_find_roles`) runs
  the adapter without touching the network.

**Extend `tests/test_location_filter.py`:** `--location sf` now accepts `"Sunnyvale, CA"`,
`"Menlo Park, CA"`, `"San Jose, CA"`; still rejects `"London"`/`"Berlin"`.

Full suite stays green: `python3 -m pytest -q`.

## 11. Docs to update

- `1-sources.md`: new "JobSpy multi-board adapter" section (boards, deps, the 2×2 matrix, the
  recall-first search/no-title-filter strategy, CLI); drop JobSpy from the "Later adapters"
  bullet. Note the widened Bay-Area location gate.

## 12. Limitations & risks (accepted)

- **Big-board noise / larger-company skew.** Mitigation: two-layer filter + Layer-2 judgment;
  this is the source "where the filter earns its keep." Recall-first means higher Layer-2
  volume — accepted deliberately to avoid false negatives.
- **Boolean search term degrades on LinkedIn/ZipRecruiter.** They parse the OR string more
  loosely than Indeed/Google. Accepted: they still return relevant results, and Indeed+Google
  carry the comprehensive query fully.
- **LinkedIn reliability.** LinkedIn rate-limits/blocks and may need proxies; unattended runs
  can partially fail. Mitigation: it is one of four boards, easily dropped via `--sites`; a
  failed board does not fail the run (§5). No proxy/credential engineering in v1 (documented).
- **Heavier deps.** `python-jobspy` pulls in `pandas` + `tls-client`. Accepted; isolated to
  this source via lazy import.
- **Over-fetch on narrowed `--location`.** A `--location remote` run still fetches Bay Area and
  drops it downstream. Accepted (low-volume tool; keeps the orchestrator untouched).
- **Blank `date_posted` from some boards.** Those rows are dropped by the downstream recency
  gate. Accepted (conservative).

## 13. Out of scope

Glassdoor/Bayt/BDJobs by default (opt-in via `--sites`), proxy/credential handling, auto-
enabling JobSpy in the default sweep, scheduling, and anything that sends. JobSpy-only,
discovery-only.

## 14. Build sequence (for the plan)

1. `requirements.txt` — add `python-jobspy>=1.1.80`.
2. `lib/filters/location.py` — widen `_SF_RE` to the greater Bay Area; extend
   `test_location_filter.py`.
3. `lib/sources/jobspy.py` — `JobSpyAdapter` (lazy import, injectable scraper, 2×2 matrix,
   per-combo failure tolerance, `normalize()`, comprehensive search terms, optional title
   filter) + CLI + location specs.
4. `tests/test_jobspy.py` — mapping / matrix / title-filter opt-in / import-safety / registry
   / find_roles integration (TDD).
5. `lib/sources/registry.py` — add `_jobspy_factory` + `_FACTORIES` entry (ENABLED_SOURCES
   unchanged); extend `test_registry.py`.
6. Docs (§11).
