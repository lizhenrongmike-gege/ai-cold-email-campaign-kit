# Design Revision — Ashby source: direct public API (replaces the Apify actor)

> Supersedes the fetch/discovery mechanism in `2026-07-11-ashby-ats-source-design.md`.
> The `normalize()` contract, keyword strategy, CLI shape, and the Layer-1 edits from the
> original design still stand. Only **how jobs are pulled** changes.

## Why this revision

Live calibration proved the chosen Apify actor is broken: `deadlyaccurate/ashby-jobs-scraper`
auto-discovers companies from an external slug feed (`job-slugs.wd40.workers.dev/slugs/ashby`)
that now returns **404**, so it discovers 0 companies and returns 0 jobs. No Apify actor
offers working cross-company discovery (`v0iddo`/`vnx0` both require you to supply slugs).

Since a slug list is required either way, the paid actor stops earning its place. Ashby's
**own public posting API is free, needs no auth, and works** (verified: `ramp` → 128 jobs).
Pulling it directly over a maintained slug list is cheaper ($0 vs. $0.0015/job — a broad
actor sweep of ~50k jobs would cost ~$75), more robust (no third-party actor), and matches
the project rule "maintained public endpoints, not fragile scrapers."

## What stays the same

- `HiringSignal` contract, `run_discovery` dedupe/append, `filtering.py`, Layer 1 — untouched.
- `source="ashby_jobs"`, `signal_type="job_posting"`.
- Track keyword strategy (`TRACK_DEFAULT_KEYWORD` / `BROAD_SUFFIX` / `build_keyword`), topic-based, `--broad`.
- Source-agnostic, discovery-only, draft-only.
- `lib/sources/_apify.py` remains (now used only by `apify_yc_jobs`; harmless, still a clean helper).

## Architecture

Three isolated pieces:

1. **Slug universe** — `lib/sources/ashby_slugs.py`: `load_slugs()` fetches the maintained OSS
   list `ashby_companies.json` (raw GitHub, ~3,161 slugs, refreshed daily), normalizes
   (lowercase, unique, non-empty), and falls back to a small bundled list on any failure.
2. **Concurrent direct pull** — `AshbyJobsAdapter.fetch()`: a `ThreadPoolExecutor` maps each
   slug → one free GET `https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true`.
   HTTP 200 → its `jobs`; 404/error/timeout → skip that slug. No auth, no pagination.
3. **Filter + normalize** — per job, in order: `isListed` truthy → `publishedAt ≥ cutoff`
   (recency) → title matches the track regex → `normalize()`. Emitted list truncated to `--limit`.

Everything downstream (dedupe on normalized `company::title`, append to `signals.csv`,
Layer 1/2) is the existing pipeline, unchanged.

### Recency filter (honors `DiscoveryQuery.hours_old`)

`cutoff = now(UTC) − hours_old`; default **168 h (7 days)** — the value already in the
contract. A posting <7 days old is a strong "hiring now" signal (the project's recency
thesis) and it caps first-run volume. Jobs with missing/unparseable `publishedAt` are
excluded. Filter is client-side (the API has no date parameter).

### Field mapping (Ashby posting API → `HiringSignal`)

| API field | → `HiringSignal` |
|---|---|
| *(the slug we queried)* | `company` (Ashby has no org name in the response) |
| `title` | `title` |
| `jobUrl` (else `applyUrl`) | `signal_url` |
| `location` | `location` |
| `isRemote` (bool) | `is_remote` → `"true"`/`"false"`/`""` |
| `employmentType` | `job_type` |
| `compensation.compensationTierSummary` (else `.scrapeableCompensationSalarySummary`) | `salary` |
| `publishedAt` (date prefix) | `date_posted` |
| `descriptionPlain` | `description` |
| slug, `department`, `team`, `workplaceType`, `secondaryLocations`, `id` | `raw_notes` |
| — (Ashby has none) | `domain`, `headcount`, `founded`, `people` = `""` |

### CLI

```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --limit 50                 # 7-day default
python3 -m lib.sources.ashby_jobs --track gtm_eng --hours-old 336 --limit 50 # 14-day
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 100     # quick test slice
python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
```

| Flag | Meaning |
|---|---|
| `--track {ai_eng,gtm_eng}` | default title regex + `track_hint` |
| `--title REGEX` | override the track default |
| `--broad` | append the wider Tier-B alternation |
| `--hours-old N` | recency window (default 168 = 7 days) |
| `--max-slugs N` | cap boards fetched (0 = all ~3,161); for quick/test runs |
| `--limit N` | cap emitted rows |

`--location` / `--remote` are dropped (the API has no server-side location filter; location
is already a Stage-2 gate in `2-filtering.md`). Client-side location filtering is a future add.

## Limitations (accepted)

- **`company` is the Ashby slug**, not the polished display name (`ramp`, not `Ramp`; the API
  omits the org name). Consistent for dedupe; Stage 3 (Apollo) resolves the real entity/domain.
- **Slug-list freshness** depends on the OSS source's daily refresh; a bundled fallback keeps
  the adapter working if the source is down (reduced coverage).
- **~3,161 requests per full run** (~2–4 min at modest concurrency). Polite: capped concurrency,
  short timeout, failures skipped. No retry/backoff in v1 (429 → skip); add later if needed.
- **No server-side date/title filter** — both are client-side (fine; fetch is free).

## Cost

**$0.** Free public API, no auth, no Apify.

## Out of scope

Lever/Greenhouse (same OSS list has their slugs — later), client-side location filtering,
retry/backoff, scheduling, anything that sends.
