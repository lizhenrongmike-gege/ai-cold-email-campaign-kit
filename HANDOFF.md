# HANDOFF — Startup Role Sourcing Kit

> For the next coding agent picking this up. Read this first; go to
> `docs/superpowers/specs/2026-06-15-startup-role-sourcing-design.md` (full design, v2)
> only if you need depth. **Agent-agnostic: no LLM API calls in the pipeline** — judgment
> is markdown you apply in-session; mechanics are thin `python3` scripts.

## 1. What this project is

A personal job-search **sourcing tool** for one user (a new-grad / early-career
generalist). It surfaces "hidden" hiring signals for **two tracks — AI engineer
(agent-adjacent) and GTM engineer (growth/sales-adjacent), based in SF or fully
remote** — and drafts one tailored, high-conversion note to the person in charge
(hiring manager / founder). **Draft-only: the human reviews and sends.** It's the
architecture of a cold-email sales kit, inverted into a job hunt.

Pipeline — files are the state between stages:
```
[1] DISCOVER → outputs/signals.csv                  adapters → normalized HiringSignal, deduped
[2] FILTER   → outputs/<track>/signals-filtered.csv classify fit per 2-filtering.md   ← YOU ARE HERE
[3] ENRICH   → outputs/<track>/contacts.csv         Apollo, enrichment-only
[4] DRAFT    → outputs/<track>/notes/*.md           career_profile.yaml + note framework → Gmail draft
```

## 2. Current state (verified June 27, 2026)

**Stage 1 DISCOVER is built and tested**:
- `lib/contract.py` — `HiringSignal` record + `SourceAdapter` protocol + source-aware dedupe.
- `lib/discovery.py` — runs any adapter, dedupes against `outputs/seen.csv`, **appends** to `signals.csv` (idempotent — re-runs surface only new companies).
- `lib/sources/apify_yc_jobs.py` — primary YC role-level adapter via maintained Apify Actor `parsebird/yc-jobs-scraper`; emits `job_posting` rows with title/description/location/experience/founders/apply URL. Requires `APIFY_API_TOKEN` in `.env`.
- `lib/sources/yc.py` — secondary YC company-listing/scout adapter via `yc-oss/api` (static JSON, no key, no hand-rolled scraping).
- `lib/sources/ashby_jobs.py` — Ashby all-companies role source via the **free public posting
  API** over a maintained slug list (`lib/sources/ashby_slugs.py`, ~3,161 companies). Recency
  gate (`--hours-old`, default 7 days) + topic title regex. No Apify/auth/cost. (Pivoted from
  a broken Apify actor — see `docs/superpowers/specs/2026-07-13-ashby-direct-api-revision.md`.)
- Run role-level YC jobs:
  `python3 -m lib.sources.apify_yc_jobs --track ai_eng --location remote --limit 25`
- Run company-level YC scout:
  `python3 -m lib.sources.yc --batch summer-2025 --max-team-size 15 --hiring-only --limit 25`
- Judgment docs: `1-sources.md`, `2-filtering.md`.

Recent Stage-1 integration run:
- `outputs/signals.csv` currently has **45 local rows**:
  - `yc`: 10 company-only scout rows
  - `apify_yc_jobs`: 35 role-level YC job rows
- High-volume source test used Apify role filters that the actor actually allows:
  `software-engineer`, `product-manager`, `data-scientist`, etc. `role=ai` is invalid.
- Useful command pattern:
  `python3 -m lib.sources.apify_yc_jobs --track ai_eng --role software-engineer --location "San Francisco" --limit 100`

**Stage 2 mechanics are built and tested; Layer-2 judgment remains in-session**:
- `lib/filters/layer1.py` — deterministic role-level seniority/YOE/early-career handling.
  Important: it now scans Apify metadata in `raw_notes`, because experience floors such
  as `3+ years` / `6+ years` come from the actor metadata, not always the description.
- `lib/filtering.py` — reads `outputs/signals.csv`, applies Layer 1, and writes
  `outputs/<track>/signals-filtered.csv` plus `outputs/rejected.csv`.
- Run it:
  `python3 -m lib.filtering --track ai_eng`
  `python3 -m lib.filtering --track gtm_eng`
- The output includes blank agent-judgment columns (`fit_label`, `matched_anchor`,
  `fit_reason`, `why_now`, `why_me`, `artifact_angle`, `missing_evidence`) to fill by
  applying `2-filtering.md`.

Current local `ai_eng` Stage-2 state:
- `outputs/ai_eng/signals-filtered.csv`: **15 rows**
  - 5 role-level rows (`evidence_level=role_text`)
  - 10 company-only YC rows left untouched / `research_more`
- `outputs/rejected.csv`: **30 rows**
  - 21 rejected by senior-title gate
  - 9 rejected by required-years-floor gate
- Layer-2 has been manually applied to the 5 role-level survivors only:
  - `14.ai — Full Stack Engineering Internship (now and Summer 2026)`:
    `fit_label=strong`, `outreach_readiness=enrich`
  - `Circleback — Software Engineer`:
    `fit_label=strong`, `outreach_readiness=enrich`
  - `Circleback — Software Engineering Intern (Summer 2027)`:
    `fit_label=possible`, `outreach_readiness=research_more`
  - `Maritime Fusion — Business Development & Strategic Partnerships Lead`:
    rejected by Layer 2 (`ai_eng` track mismatch)
  - `Maritime Fusion — R&D Technician`:
    rejected by Layer 2 (hardware/lab technician track mismatch)

**Not built yet:** Stage 3, Stage 4.

**Repo state warning:** Several source/doc/test changes are currently uncommitted. Run
`git status --short` before editing. `outputs/` is gitignored and contains local run
state only.

**Stale / leftover (clean up as you touch them):** `CLAUDE.md` still lists pre-rename
names (`lib/yc_client.py`, `1-icp-rubric.md`) — sync it to the v2 layout and add an
`AGENTS.md` pointer. `lib/apollo_client.py` is still the OLD sales version (refactor in
Stage 3). `3-copy-frameworks.md` and `README.md` are old TiltIt content.

## 3. Immediate next focus — Stage 3 enrichment for reviewed role-level candidates

The current problem is no longer "does the pipeline work?" — Stage 1 + Stage 2 have
been integration-tested against real Apify YC Jobs data. The next practical step is
Stage 3: take only rows with `outreach_readiness=enrich` from
`outputs/ai_eng/signals-filtered.csv` and find the person in charge.

Current enrich candidates:
1. `14.ai — Full Stack Engineering Internship (now and Summer 2026)`
2. `Circleback — Software Engineer`

Do **not** enrich:
- company-only YC scout rows (`evidence_level=company_only`) unless the user explicitly
  wants another research pass.
- Layer-2 rejected role rows.
- `Circleback — Software Engineering Intern (Summer 2027)` unless the user decides that
  future internship timing matters.

The filter is two layers (defined in `2-filtering.md`):
- **Layer 1 — built for role-level postings.** Deterministic `lib/filters/` scripts
  that reject experience-ceiling postings ("3+ yrs required", senior titles), demote
  near-ceilings, and boost early-career ones. Applies to `signal_type=job_posting`
  sources such as `apify_yc_jobs` and later JobSpy. YC company-listing rows bypass it.
- **Layer 2 — agent judgment.** Apply anchors in `2-filtering.md`. For `apify_yc_jobs`,
  classify real role text. For `yc_batch_listing`, use the **"YC company-level fit"**
  criteria and default to `research_more` unless there is a specific artifact hook or
  another explicit hiring source.

Stage 3 should refactor `apollo_client.py` from the old sales version into an
enrichment-only client:
- input: filtered rows with `outreach_readiness=enrich`
- target: founder / hiring manager / person in charge
- output: `outputs/<track>/contacts.csv`
- no discovery via Apollo
- no email sending

After Stage 3: **Stage 4** parse `GTM.docx` → `career_profile.yaml` (incl. authoring
the missing `ai_eng` professional summary), create `4-note-framework.md`, and build
`draft_client.py` (Gmail draft-only, cap 25). Full sequence in spec §11.

## 4. Key design choices (respect these)

- **Source-agnostic discovery.** Every source is an adapter emitting `HiringSignal`; the
  core/filter/enrich/draft never touch source-specific fields. Add sources, don't change
  the core.
- **Use maintained tools, never hand-rolled scrapers.** YC = `yc-oss/api`, HN = official
  HN API, job boards = `python-jobspy` library. Adapters only normalize.
- **Agent-agnostic, no LLM API.** Mechanics = deterministic `python3` scripts; judgment =
  tool-neutral markdown (`2-filtering.md`) applied in-session. This is intentional so any
  signed-in coding agent (Codex, Claude Code, …) can drive it without metered API.
- **Draft-only, always** (until the user explicitly changes it); hard cap **25** drafts/run.
- **Seen-store is append-only** (`outputs/seen.csv`); discovery never clobbers
  `signals.csv`. Dedupe is **source-aware**: job posting = normalized company + title;
  company-level (YC) = domain, fallback normalized name.
- **`fit_label` IS the scoring** — no separate grading gate. **Anchors are the spec:** the
  labeled example JDs in `2-filtering.md` (loomAI = strong, WeKruit = possible, Socure =
  edge) define the boundaries; classify new items by comparison, weighting **core-function
  fit to the user's strengths** (AI/agent-eng primary, GTM growth-systems secondary) most
  heavily — peripheral signals (stage, visa, remote) don't rescue a core mismatch. Add or
  relabel anchors to retune; no code change.
- **Reconciliation is per-person** (Stage 4): one note per contact, in the higher-fit track.

## Pointers
- Full design (v2): `docs/superpowers/specs/2026-06-15-startup-role-sourcing-design.md`.
  Rationale: `docs/PROJECT_BRIEF.md`. Build order: spec §11. Stage-1 plan:
  `docs/superpowers/plans/2026-06-15-plan1-foundation-yc-discovery.md`.
- **Env gotchas:** `python3`/`pip3` only (no `python`). Use `requests`/`curl`, **not**
  stdlib `urllib` (SSL cert-verify fails here). Tests: `python3 -m pytest -q`.
