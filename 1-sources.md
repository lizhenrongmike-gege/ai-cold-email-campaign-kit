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

## Ashby all-companies adapter (`lib/sources/ashby_jobs.py`) — via Apify

Cross-company role source for the ATS funnel. Runs the maintained Apify actor
`deadlyaccurate/ashby-jobs-scraper` in `mode="search"`, which auto-discovers every
company using Ashby and title-filters across them, returning role-level data (title,
description, location, remote flag, employment type, compensation, apply URL). Emits
`job_posting` signals with `source=ashby_jobs`. Free-plan compatible (pay-per-event,
~$0.05 per full scrape). Requires `APIFY_API_TOKEN` in `.env`.

The net is **topic-based, not function-based**: `--track ai_eng`/`gtm_eng` set a default
title regex spanning all departments (the best-fit roles are often non-engineering, e.g.
"AI Innovation Associate"). `--broad` widens recall; `--title` overrides. There is no
`departmentFilter` — it would exclude generalist roles. Ashby returns no company metadata,
so `headcount`/`founded`/`people` are blank (recovered in Stage 3 only if decisive).

```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --location "san francisco|remote" --limit 50
python3 -m lib.sources.ashby_jobs --track gtm_eng --remote --limit 50
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 100 --max-companies 200
```

- `--max-companies N` caps the number of companies scraped (0 = all); omit to use the actor default.

## Later adapters

- **HN** (`lib/sources/hn.py`, Plan 3) — official HN API → `hn_whoishiring_post` signals with real `title`/`description`/`role_hint`.
- **JobSpy** (`lib/sources/jobspy.py`, Plan 4) — `python-jobspy` library → `job_posting` signals across boards (Indeed/Google/ZipRecruiter first). Where the two-layer filter (`2-filtering.md`) earns its keep.
- **Greenhouse / Lever** (`lib/sources/greenhouse.py`, `lib/sources/lever.py`) — same ATS
  funnel as Ashby. Greenhouse skews enterprise (use targeted board tokens, not broad
  aggregation); Lever is mid. Deferred until Ashby is proven.
