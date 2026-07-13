# Design — Ashby all-companies ATS source (Stage 1 discovery expansion)

> Spec for adding **Ashby** as a role-level discovery source, so Stage 1 is no longer
> YC-only. Read alongside `1-sources.md` (source contract) and `2-filtering.md`
> (the two-layer filter this source feeds). Draft-only posture is unchanged.

## 1. Goal & context

Today Stage 1 discovers roles from YC only (`apify_yc_jobs`, `yc`). This widens the net
to the **ATS platforms real startups actually post on**, starting with **Ashby**.

The original pipeline thesis noted the *earliest* companies are "pre-ATS" (caught by
YC/HN). ATS sources are the complementary funnel: slightly-later-but-still-early startups
that have grown enough to run a real careers page. Among the three big ATS
(Ashby / Lever / Greenhouse), **Ashby's customer base skews startup/growth-stage**, so
aggregating *all* of Ashby lands in-ICP with the least enterprise noise. Lever (mid) and
Greenhouse (enterprise-skew) are deferred.

**Core reframe that shapes this design:** the target roles are *topic*-defined
("AI / agent-adjacent generalist"; "growth / GTM-adjacent"), **not** function-defined
("engineer"). The `ai_eng` STRONG anchor is *loomAI · AI Innovation **Associate*** — a
non-engineering title. So the discovery net searches by **topic across all departments**,
never `department = engineering`. Breadth in discovery is safe because **Stage 2 is the
precision layer** (Layer 1 cuts seniority/YOE; Layer 2's track gate cuts keyword-dragged
non-fits).

## 2. Non-negotiables preserved

- **Source-agnostic Stage 1.** The new adapter only *normalizes* what Ashby returns into
  `HiringSignal`. No lookups, no enrichment, no source-specific fields leak downstream.
- **No enrichment in Stage 1.** Ashby gives no team size / founders — those fields stay
  blank. Team size, if ever decisive, is recovered in **Stage 3 (Apollo)**, honoring the
  rule *"Apollo is enrichment, never discovery."*
- **Draft-only, low-volume** posture unchanged. This is a discovery source only.
- **Maintained tools, not hand-rolled scrapers.** We use a maintained Apify actor over
  Ashby's public data, the same posture already accepted for `apify_yc_jobs`.

## 3. Architecture — purely additive

```
lib/sources/ashby_jobs.py   NEW  AshbyJobsAdapter -> HiringSignal(job_posting)
lib/sources/_apify.py       NEW  run_actor(actor_id, run_input, token) -> list[dict]
lib/sources/apify_yc_jobs.py EDIT  reuse _apify.run_actor (DRY; no behavior change)
lib/filters/layer1.py       EDIT  intern boost + prose year-floor guard (see §7)
```

No changes to `lib/contract.py`, `lib/discovery.py`, or `lib/filtering.py`. New rows flow
through the existing seen-store dedupe and the existing two-layer filter unchanged.

### 3.1 Shared Apify helper (`lib/sources/_apify.py`)

`apify_yc_jobs.py` already contains the exact `run-sync-get-dataset-items` HTTP call
(build URL, `Authorization: Bearer <token>`, `raise_for_status` with error detail,
return `items`). With a second Apify adapter arriving, extract it once:

```python
def run_actor(actor_id: str, run_input: dict, token: str) -> list[dict]: ...
```

Both adapters import it. Leading `_` marks it an internal helper, not a `SourceAdapter`
(the discovery runner never treats it as a source). This is an internal refactor — the
`apify_yc_jobs` behavior and output are identical afterward (covered by its existing test).

## 4. The actor & field mapping

Actor: **`deadlyaccurate/ashby-jobs-scraper`** ("Ashby Jobs Scraper — All Companies, All
Jobs"). Pay-per-event, **runs on the Apify free plan** (~$0.05 per full scrape; the $5/mo
free credit covers ~100 runs). Only *rental* actors require a paid plan; this is not one.
Reuses the existing `APIFY_API_TOKEN` in `.env`.

Fallback actors if this one degrades: `v0iddo/ashby-public-jobs`, `vnx0/ashby-jobs-scraper`
(same shape; swap `actor_id`).

**Run input (defaults):**

| Field | Value | Why |
|---|---|---|
| `mode` | `"search"` | keyword-filter titles across all auto-discovered companies |
| `keywordFilter` | per-track regex (§6) | topic net on the title |
| `includeDescriptions` | `true` | **required** — Stage 2 Layer 1/Layer 2 read description text |
| `includeCompensation` | `true` | populate `salary` |
| `locationFilter` | from `--location` (regex) | SF Bay / remote focus |
| `remoteOnly` | from `--remote` | optional remote gate |
| `maxCompanies` | from `--max-companies` (0 = all) | cost/volume cap |
| `outputFormat` | `"unified"` | flat, stable schema |

`departmentFilter` is **not** set by default (it would exclude generalist/associate roles).

**Output → `HiringSignal` mapping** (`normalize()`):

| Actor field | `HiringSignal` |
|---|---|
| `company` | `company` |
| `title` | `title` |
| `location` (else `city`/`region`/`country`) | `location` |
| `isRemote` (bool) | `is_remote` → `"true"`/`"false"`/`""` |
| `employmentType` | `job_type` |
| `compensationTierSummary` | `salary` |
| `publishedAt` (date prefix) | `date_posted` |
| `jobUrl` (else `applyUrl`) | `signal_url` |
| `description` | `description` |
| `companySlug`, `department`, `team`, `jobId`, `workplaceType`, `secondaryLocations` | `raw_notes` (pipe-joined) |
| — | `source="ashby_jobs"`, `signal_type="job_posting"`, `track_hint` from `--track` |
| — (Ashby has none) | `domain`, `headcount`, `founded`, `people` = `""` |

## 5. CLI

Mirrors the `apify_yc_jobs` `--track` / override idiom.

```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --location "san francisco|remote" --limit 50
python3 -m lib.sources.ashby_jobs --track gtm_eng --remote --limit 50
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 100        # max recall
python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
```

| Flag | Meaning |
|---|---|
| `--track {ai_eng,gtm_eng}` | sets the default `keywordFilter` regex + `track_hint` |
| `--title REGEX` | override the track default keyword regex |
| `--broad` | append the Tier-B (wider, noisier) alternation to the track default |
| `--location REGEX` | `locationFilter` (e.g. `"san francisco|bay area|remote"`) |
| `--remote` | set `remoteOnly=true` |
| `--max-companies N` | `maxCompanies` (0 = all; default 0) |
| `--limit N` | cap rows emitted (also `maxResults` if the actor supports it) |

## 6. Keyword strategy (topic-based, two-tier per track)

Default = topic-precise (manageable human review load). `--broad` = max recall (more to
review). Regex is applied to the **title only**, assumed case-insensitive (verified on the
calibration run, §6.1).

**`ai_eng` default:**
```
\bAI\b|artificial intelligence|\bML\b|machine learning|\bLLM\b|gen.?ai|agentic|\bagent\b|applied ai|forward deployed|\bFDE\b
```
**`ai_eng` `--broad` appends:**
```
|founding engineer|member of technical staff|\bMTS\b|solutions engineer|full.?stack|software engineer
```

**`gtm_eng` default:**
```
gtm|go.?to.?market|growth|revops|rev ops|revenue operations|sales engineer|solutions engineer|developer relations|devrel|developer advocate|lifecycle|demand gen
```
**`gtm_eng` `--broad` appends:**
```
|product manager|\bPM\b|marketing|business development|\bBDR\b|\bSDR\b
```

Regex mechanics: word boundaries on short tokens (`\bAI\b` avoids "Em**ai**l"/"Ret**ai**l";
also `\bML\b`, `\bPM\b`, `\bFDE\b`, `\bMTS\b`), `\bagent\b` catches agent/agentic/agents,
`go.?to.?market` absorbs the hyphen/space variants.

### 6.1 Finalize by calibration, not by guessing

Title variance in the wild is high and non-standard. **First task after the adapter is
built:** one broad, cheap calibration pull per track (~$0.05), eyeball the *actual* titles
Ashby returns, then lock the default regex from real data. Also confirm on that run: (a)
`keywordFilter` case-sensitivity, (b) that `isRemote`/`compensationTierSummary`/
`publishedAt` arrive as assumed.

## 7. Stage-2 Layer-1 adjustments this source forces

Both are small edits to `lib/filters/layer1.py`, folded into this build because they are
what makes the new source filter correctly:

1. **Internship boost.** Add `intern(ship)?` to `EARLY_CAREER_RE` so internships are
   *boosted* (currently they fall through as `neutral`). Fits the early-career ICP.
2. **Prose year-floor guard.** Ashby has no structured experience metadata — the floor
   lives in the description prose, so `_first_year_floor(text)` can misread
   "founded **3 years** ago" as a `3+ yr` requirement and silently reject a good role.
   Harden it to only count a `N years` match when it sits near **experience** context
   (a small window containing `experience` / `exp` / `required` / `minimum` / `background`)
   — deliberately *not* generic words like "of", so "3 years **of** runway" is not caught.
   This also improves precision for existing sources; it must not regress current
   `test_layer1_filter.py` cases.

## 8. Dedupe & cross-source behavior

`run_discovery` handles dedupe unchanged. Ashby rows are `job_posting`, so the key is the
standard **normalized company + normalized title**. A company present in both YC
(`yc_batch_listing`, company-level) and Ashby (`job_posting`, role-level) legitimately
appears as two different rows — that is existing, intended behavior (different signal
types), and Stage-4 reconciliation is per-person, not per-row.

## 9. Testing

- **`tests/test_ashby_jobs.py`** (mirror `test_apify_yc_jobs.py`): `normalize()` field
  mapping on a sample Ashby record; track-default keyword logic (`--track` → regex,
  `--broad` append, `--title` override); `fetch()` with the Apify HTTP call mocked. **No
  live API in tests.**
- **`tests/test_layer1_filter.py`** (extend): internship now boosts; prose year-floor
  guard rejects "3+ years of experience" but does **not** reject "founded 3 years ago".
- **`tests/test_apify_yc_jobs.py`**: still green after the `_apify.run_actor` extraction.
- Full suite: `python3 -m pytest -q`.

## 10. Docs to update

- `1-sources.md`: new "Ashby all-companies adapter" section; move Greenhouse/Lever under
  "Later adapters".
- `2-filtering.md`: note that role-level rows now also arrive from `ashby_jobs`; document
  the two Layer-1 edits.
- `HANDOFF.md` / `AGENTS.md`: one-line pointer to the new source.

## 11. Limitations & risks (accepted)

- **Title-only keyword match** → creatively-titled roles ("Member of Technical Staff") can
  be missed. Mitigation: `--broad` + Stage 2's semantic judgment.
- **Prose year-floor precision** on description-only sources. Mitigation: §7.2 guard.
- **No ICP team-size from the row.** Mitigation: Ashby's startup skew + Stage-2 judgment;
  Stage-3 Apollo recovers team size only if it becomes decisive.
- **Single third-party actor dependency.** Mitigation: named fallback actors (§4).
- **Case-sensitivity / field-shape assumptions.** Mitigation: calibration run (§6.1).

## 12. Out of scope

Lever, Greenhouse, JobSpy, scheduling, and anything that sends. Ashby-only, discovery-only.

## 13. Build sequence (for the plan)

1. `lib/sources/_apify.py` — extract `run_actor`; repoint `apify_yc_jobs`; keep its test green.
2. `lib/sources/ashby_jobs.py` — adapter + `normalize()` + CLI + track-default keywords.
3. `tests/test_ashby_jobs.py` — mapping / keyword-logic / mocked fetch (TDD).
4. `lib/filters/layer1.py` — intern boost + prose year-floor guard; extend
   `test_layer1_filter.py`.
5. **Calibration run** (§6.1) — lock the default regexes from real Ashby titles.
6. Docs (§10).
