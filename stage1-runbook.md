# Stage 1 Runbook — how to run the sweeps

Stage 1 = **discover role postings → gate them → `outputs/candidates.csv`**. Three ways to
kick it off, simplest first. All of them end at `candidates.csv`; then Layer 2 (the fit pass)
turns that into `outputs/roles-<date>.md`.

---

## 1. Presets — the simple way (start here)

One command, **one knob** (`--hours-old`). Every other search parameter (sources, tracks,
boards, locations, keywords) is baked into the preset.

```bash
python3 -m lib.sweep <preset> --hours-old <N>
```

| preset  | sweeps | 
|---------|--------|
| `all`   | Ashby + JobSpy + apify_yc, both tracks (ai_eng + gtm_eng) |
| `ashby` | Ashby only |
| `jobspy`| JobSpy only (Indeed/Google/LinkedIn; LinkedIn JDs enriched by default — slower, ~minutes) |
| `yc`    | apify_yc (YC Work-at-a-Startup) only |

```bash
python3 -m lib.sweep all --hours-old 72     # everything, last 72 hours
python3 -m lib.sweep yc  --hours-old 168    # YC only, last 7 days
python3 -m lib.sweep jobspy                 # JobSpy only, default 168h (7 days)
```

`--hours-old` is the **only** tunable: `24` = last day, `72` = 3 days, `168` = 7 days (default).

---

## 2. What a sweep actually does

```
DISCOVER (each source) → dedupe vs outputs/seen.csv → recency + location + Layer-1 gates
   → outputs/candidates.csv
```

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
  `candidates.csv`, or follow `find-roles.md` — output is a ranked `outputs/roles-<date>.md`.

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

# apify_yc — keyword search across the YC job ecosystem (spends Apify credits)
python3 -m lib.sources.apify_yc_jobs --track ai_eng --search-query "AI agent" --limit 25

# YC company scout (free, company-level, pick the batch yourself)
python3 -m lib.sources.yc --batch summer-2026 --max-team-size 15 --hiring-only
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
| Everything, last N hours | `python3 -m lib.sweep all --hours-old N` |
| One source, baked config | `python3 -m lib.sweep {ashby,jobspy,yc} --hours-old N` |
| Custom boards / deep LinkedIn / a specific YC batch | the per-source CLI (§3) |
| Custom source list + track/location | `python3 -m lib.find_roles --sources … --location … --track …` |

## Cost & speed notes
- **apify_yc / `yc` preset spends Apify credits** (paid, needs `APIFY_API_TOKEN`). Ashby and
  JobSpy are free.
- The `all` and `jobspy` presets **enrich LinkedIn JDs by default** (so Layer 1/2 can judge those
  rows) — this makes the sweep slower (~minutes, more block-prone). For a quick, LinkedIn-shallow
  run use the JobSpy power CLI *without* `--linkedin-fetch-description`.
