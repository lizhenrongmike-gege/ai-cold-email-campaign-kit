# 1 — Sources (Discovery / Stage [1])

Discovery is **source-agnostic**: every source is an adapter emitting `HiringSignal`
records into one append-only `outputs/signals.csv`. The core never knows which source
a row came from. **Use maintained data sources, not hand-rolled scrapers** — adapters
only do thin normalization into the contract.

## The contract (`lib/contract.py`)

`HiringSignal` — required: `source, signal_type, company, signal_url, captured_date`;
optional (filled when known): `domain, title, track_hint, location, is_remote,
date_posted, job_type, salary, description, headcount, founded, people, raw_notes,
dedupe_key`. Adding a field here updates every source and stage at once.

A source is a class with `name` + `fetch(query: DiscoveryQuery) -> list[HiringSignal]`.
Source-specific knobs live on the adapter instance; `DiscoveryQuery` carries only the
common params (`tracks, locations, remote, hours_old, limit`).

## Seen-store + dedupe (`lib/discovery.py`)

`run_discovery` computes each `dedupe_key`, drops any already in `outputs/seen.csv`,
**appends** the rest to `signals.csv`, and records their keys. Re-running is safe and
idempotent — each run surfaces only what's new.

`dedupe_key` is **source-aware**: job postings → normalized `company` + normalized
`title`; company-level signals (YC) → `domain`, fallback normalized company name.

## YC Jobs adapter (`lib/sources/apify_yc_jobs.py`) — via Apify

Primary YC source for role-level hiring intent. Runs the maintained Apify Actor
`parsebird/yc-jobs-scraper`, which pulls YC Work at a Startup job postings and returns
job-centric data: `title`, full `description`, role/category, location, compensation,
experience/visa fields, founder data, company metadata, and apply URL. Emits
`job_posting` signals with `source=apify_yc_jobs`.

This is the YC source to use when the goal is to decide whether a role is strong enough
for resume + artifact outreach. It carries enough information for Stage [2] filtering;
the company-directory source below usually does not.

Requires `APIFY_API_TOKEN` in `.env`.

```bash
python3 -m lib.sources.apify_yc_jobs --track ai_eng --location remote --limit 25
python3 -m lib.sources.apify_yc_jobs --role software-engineer --location san-francisco --limit 25
python3 -m lib.sources.apify_yc_jobs --track gtm_eng --location remote --limit 25
```

- `--track ai_eng` defaults to Apify role `software-engineer`.
- `--track gtm_eng` defaults to Apify role `sales`; override with `--role`
  for `marketing`, `operations`, or another supported Apify role.
- The adapter is a thin source wrapper; it does not score or classify jobs.
- Dedupe is the standard job-posting key: normalized company + normalized title.

## YC company-listing adapter (`lib/sources/yc.py`) — via `yc-oss/api`

Secondary scout source. Reads `yc-oss/api`, a maintained static-JSON mirror of YC's
directory on GitHub Pages: **no auth, no key, no rate limits, updated daily.** Emits
`yc_batch_listing` signals (company-level; `title` empty — YC has no role text, but
`long_description` and `all_locations` are populated, and `isHiring` can indicate
general hiring intent).

```bash
python3 -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 50
python3 -m lib.sources.yc --batch summer-2025 --hiring-only --max-team-size 15
```

- **Pick the batch slug yourself** (judgment) — check the current newest at
  `https://yc-oss.github.io/api/` (e.g. `winter-2026`, `spring-2026`). The thin client
  never guesses it.
- **`--hiring-only`** filters to `isHiring=true` — stronger hiring intent than a bare
  batch listing, but still weaker than a role-level job posting.
- **`--max-team-size`** (default 15) filters client-side to small teams.
- Endpoints: `…/batches/<slug>.json`, `…/companies/hiring.json`, `…/companies/all.json`.
  Founders/open-jobs are not in the batch file (a per-company `api` URL has more) —
  deferred.
- Treat these rows as `company_only` scout signals by default. They should usually lead
  to `research_more`, not immediate contact enrichment or drafting, unless another source
  confirms explicit hiring or the agent finds a specific artifact hook.

## Ashby all-companies adapter (`lib/sources/ashby_jobs.py`) — via the public API

Cross-company role source for the ATS funnel. Pulls Ashby's **free public posting API**
(`api.ashbyhq.com/posting-api/job-board/{slug}`) directly over a maintained slug list
(`lib/sources/ashby_slugs.py`, ~3,161 companies from a daily-refreshed OSS source). No auth,
no Apify, $0. Concurrent fetch; per board it keeps `isListed` + recent
(`publishedAt` within `--hours-old`, default 168 = 7 days) + title-regex matches, then emits
`job_posting` signals with `source=ashby_jobs`.

The net is **topic-based, not function-based**: `--track ai_eng`/`gtm_eng` set a default
title regex spanning all departments (best-fit roles are often non-engineering, e.g.
"AI Innovation Associate"). `--broad` widens recall; `--title` overrides. Ashby's API returns
no org name, so `company` is the Ashby **slug** (Stage 3 resolves the real entity); and no
company metadata, so `headcount`/`founded`/`people` are blank.

```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --limit 50
python3 -m lib.sources.ashby_jobs --track gtm_eng --hours-old 336 --limit 50
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 100
```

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

**Per-board reality (from live runs).** *Indeed / Google* are the workhorses — rich metadata
(description, date, salary, headcount) but big-company skew. *ZipRecruiter* sits behind
Cloudflare and returns `403` from datacenter IPs (works from a residential IP or via a
proxy); a blocked board degrades to 0 rows, never a crash. *LinkedIn* surfaces the best
ICP-fit (actual startups) but its list view has **no description and sparse dates** — pass
`--linkedin-fetch-description` to fetch each job page for the description (slower,
more block-prone) so Layer 1/2 can judge the row. LinkedIn also omits a per-row
`date_posted`, but `scrape_jobs` already constrained results to `hours_old` server-side, so the
adapter **falls back to the capture date** for undated rows — they stay in the recency gate
instead of being dropped. So `--sites linkedin --linkedin-fetch-description` yields judgeable,
recency-passing rows end-to-end.

Registered but **not** in `ENABLED_SOURCES` (prove-first). Run explicitly:

```bash
python3 -m lib.sources.jobspy --track ai_eng --limit 50
python3 -m lib.find_roles --sources jobspy --location both --hours-old 168
python3 -m lib.sources.jobspy --sites indeed,google --limit 25   # drop the flaky boards
python3 -m lib.sources.jobspy --sites linkedin --linkedin-fetch-description --limit 25
```

## Later adapters

- **HN** (`lib/sources/hn.py`, Plan 3) — official HN API → `hn_whoishiring_post` signals with real `title`/`description`/`role_hint`.
- **Greenhouse / Lever** (`lib/sources/greenhouse.py`, `lib/sources/lever.py`) — same ATS
  funnel as Ashby. Greenhouse skews enterprise (use targeted board tokens, not broad
  aggregation); Lever is mid. Deferred until Ashby is proven.
