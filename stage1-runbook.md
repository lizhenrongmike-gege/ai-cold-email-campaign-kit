# Stage 1 Runbook — how to run the sweeps

Stage 1 = **discover role postings → gate them → `candidates.csv`**. Several ways to kick it
off, simplest first. Each sweep writes `candidates.csv` into its **source folder**
(`outputs/<source>/candidates.csv`); then Layer 2 (the fit pass) turns that into a ranked
`outputs/<source>/roles-<date>.md`.

---

## 1. Run ONE channel — the exact command (start here)

One command, **one knob** (`--hours-old`). Everything else (tracks, boards, locations,
keywords) is baked into the preset. Pick your channel and copy-paste:

```bash
python3 -m lib.sweep jobspy --hours-old 168     # JobSpy: Indeed + Google + LinkedIn
python3 -m lib.sweep ashby  --hours-old 168     # Ashby: ~3,161 ATS boards
python3 -m lib.sweep waas   --hours-old 720     # YC: full coverage (recommended), free
python3 -m lib.sweep all    --hours-old 72      # everything at once (Ashby + JobSpy + apify_yc)
```

| preset  | channel it runs | writes to | cost / speed |
|---------|------------------|-----------|--------------|
| `jobspy`| JobSpy — Indeed/Google/LinkedIn (LinkedIn JDs enriched by default) | `outputs/jobspy/candidates.csv` | free · slower (~min) |
| `ashby` | Ashby — all public ATS boards, both tracks | `outputs/ashby/candidates.csv` | free · ~minutes |
| `waas`  | **YC — full coverage** (yc-oss/api + public company pages, all ~1,500 hiring cos) | `outputs/yc/candidates.csv` | **free · ~2 min** |
| `yc`    | YC via the parsebird **Apify actor** — *legacy: ~29-company cap, spends credits* | `outputs/yc/candidates.csv` | ⚠ Apify credits |
| `all`   | Ashby + JobSpy + apify_yc together, both tracks | `outputs/full/candidates.csv` | mixed |

`--hours-old` is the **only** tunable: `24` = last day, `72` = 3 days, `168` = 7 days (default).
YC exposes no post date, so its rows fall back to *capture* time — use a wide window (`720`) so
freshly-captured YC roles all pass.

> **For YC, prefer `waas` over `yc`.** The old `yc` preset uses the parsebird Apify actor, which
> only reads page 1 of YC's search (~29 companies) and costs credits. `waas` reaches every hiring
> company for free. For a *deterministic YC role query* (filter interns / experience / location /
> visa without Layer 2), use the dedicated **`lib.yc_roles`** tool — see `yc-roles.md`.

---

## 2. What a sweep actually does

```
DISCOVER (each source) → append to outputs/signals.csv → dedupe vs outputs/seen.csv
   → recency + location + role-category + Layer-1 gates → outputs/<source>/candidates.csv
```

`outputs/signals.csv` and `outputs/seen.csv` are the **shared, cross-source** master store +
dedupe ledger (they stay at the `outputs/` root); only the per-run `candidates.csv` is filed
under the source folder.

- **Append + dedup:** each source appends its survivors to `outputs/signals.csv`; dedup is by
  `dedupe_key` (company+title) against `seen.csv` — across prior runs *and* across the other
  sources in the same run (the same role on Indeed + LinkedIn collapses to one).
- **Failure-isolated + live progress:** sources run one after another and **stream progress** so a
  long run is obviously alive (Ashby pulls ~3,161 boards and can take a few minutes). One source
  failing (bad Apify token, board down) logs `FAILED` and the others still finish:
  ```
  [sweep] (1/3) ashby_jobs: fetching…
  [sweep] ashby_jobs: 14 new (96s)
  [sweep] (2/3) jobspy: fetching…
  [sweep] jobspy: 31 new (48s)
  [sweep] (3/3) apify_yc_jobs: FAILED after 2s (RuntimeError: no credits)
  ```
- **Layer 1** (deterministic) is applied here: cuts clean-senior titles and ≥3-yr experience
  floors, boosts early-career. What lands in `candidates.csv` has already passed it.
- **Next step (Layer 2, the agent fit pass):** dispatch the `layer2-filter` subagent on
  `candidates.csv`, or follow `find-roles.md` — output is a ranked
  `outputs/<source>/roles-<date>.md`.

### Screening only the newest batch (not the whole window)

By default `candidates.csv` is a rolling snapshot of *every* role posted within `--hours-old`,
so re-running re-surfaces still-recent roles to Layer 2. To screen only fresh roles instead:

```bash
python3 -m lib.sweep all --hours-old 72 --new-only      # only roles NEWLY captured in THIS sweep
python3 -m lib.sweep all --since 2026-07-19T09:00        # only roles first captured at/after a time
```

Each candidate is tagged with a `first_seen` capture time; `--new-only` keeps just this run's new
captures (ideal for a daily Layer-2 pass), and `--since <ISO>` keeps everything captured since a
given moment. Both flags also exist on `python3 -m lib.find_roles`.

---

## 3. Power mode — per-source CLIs (full control, ad-hoc)

Use these when you want to override the baked preset config (specific boards, wider net,
LinkedIn deep-fetch, a specific YC batch). Each **appends to `outputs/signals.csv`**.

```bash
# JobSpy — pick boards, widen, or pull LinkedIn descriptions (slower)
python3 -m lib.sources.jobspy --track ai_eng --sites indeed,linkedin \
        --linkedin-fetch-description --hours-old 168 --limit 50

# Ashby — topic net across all departments; --broad widens recall
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 50

# YC full coverage (free, no auth, all hiring companies) — the standard YC channel
python3 -m lib.sources.yc_waas --max-companies 1500 --max-workers 12

# apify_yc — keyword search via the parsebird actor (spends credits; ~29-company search cap)
python3 -m lib.sources.apify_yc_jobs --track ai_eng --search-query "AI agent" --limit 25

# YC company scout (free, company-level, pick the batch yourself)
python3 -m lib.sources.yc --batch summer-2026 --max-team-size 15 --hiring-only
```

**YC role query (no sweep, no Layer 2) —** the fastest way to pull + slice YC roles
deterministically (interns, experience floor, location, visa). See `yc-roles.md`:
```bash
python3 -m lib.yc_roles fetch                                       # refresh cache (~20s)
python3 -m lib.yc_roles filter --job-type internship --location both
```

---

## 4. Multi-source with explicit control — `find_roles`

Presets are thin wrappers over this. Use it directly when you want a custom **source list**
plus `--location` / `--track` / `--broad`:

```bash
python3 -m lib.find_roles --sources jobspy,ashby_jobs --location both --hours-old 168
python3 -m lib.find_roles --sources jobspy --track ai_eng --location sf --broad
```

Flags: `--sources` (comma list; default = enabled), `--location` (`both`/`remote`/`sf`),
`--track` (`ai_eng`/`gtm_eng`; default both), `--hours-old`, `--limit`, `--broad`.

---

## Which do I use?

| I want… | Command |
|---|---|
| Just JobSpy | `python3 -m lib.sweep jobspy --hours-old N` |
| Just Ashby | `python3 -m lib.sweep ashby --hours-old N` |
| Just YC (full coverage, free) | `python3 -m lib.sweep waas --hours-old 720` |
| Everything, last N hours | `python3 -m lib.sweep all --hours-old N` |
| A deterministic YC role list (interns / experience / visa) | `python3 -m lib.yc_roles fetch` → `filter …` (`yc-roles.md`) |
| Custom boards / deep LinkedIn / a specific YC batch | the per-source CLI (§3) |
| Custom source list + track/location | `python3 -m lib.find_roles --sources … --location … --track …` |

## Cost & speed notes
- **YC: use `waas` (free, full coverage), not `yc`.** The `yc` preset / `apify_yc` actor spends
  Apify credits (needs `APIFY_API_TOKEN`) *and* only sees ~29 companies per search. Ashby, JobSpy,
  and `waas` are all free.
- The `all` and `jobspy` presets **enrich LinkedIn JDs by default** (so Layer 1/2 can judge those
  rows) — this makes the sweep slower (~minutes, more block-prone). For a quick, LinkedIn-shallow
  run use the JobSpy power CLI *without* `--linkedin-fetch-description`.
