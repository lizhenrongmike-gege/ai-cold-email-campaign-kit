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

## YC adapter (`lib/sources/yc.py`) — via `yc-oss/api`

Reads `yc-oss/api`, a maintained static-JSON mirror of YC's directory on GitHub Pages:
**no auth, no key, no rate limits, updated daily.** Emits `yc_batch_listing` signals
(company-level; `title` empty — YC has no role text, but `long_description` and
`all_locations` are populated, and `isHiring` flags real intent).

```bash
python3 -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 50
python3 -m lib.sources.yc --batch summer-2025 --hiring-only --max-team-size 15
```

- **Pick the batch slug yourself** (judgment) — check the current newest at
  `https://yc-oss.github.io/api/` (e.g. `winter-2026`, `spring-2026`). The thin client
  never guesses it.
- **`--hiring-only`** filters to `isHiring=true` — stronger hiring intent than a bare
  batch listing.
- **`--max-team-size`** (default 15) filters client-side to small teams.
- Endpoints: `…/batches/<slug>.json`, `…/companies/hiring.json`, `…/companies/all.json`.
  Founders/open-jobs are not in the batch file (a per-company `api` URL has more) —
  deferred.

## Later adapters

- **HN** (`lib/sources/hn.py`, Plan 3) — official HN API → `hn_whoishiring_post` signals with real `title`/`description`/`role_hint`.
- **JobSpy** (`lib/sources/jobspy.py`, Plan 4) — `python-jobspy` library → `job_posting` signals across boards (Indeed/Google/ZipRecruiter first). Where the two-layer filter (`2-filtering.md`) earns its keep.
