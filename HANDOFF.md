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

## 2. Current state (verified)

**Stage 1 DISCOVER is built, tested, merged to `main`** — `python3 -m pytest -q` → **11 pass**:
- `lib/contract.py` — `HiringSignal` record + `SourceAdapter` protocol + source-aware dedupe.
- `lib/discovery.py` — runs any adapter, dedupes against `outputs/seen.csv`, **appends** to `signals.csv` (idempotent — re-runs surface only new companies).
- `lib/sources/yc.py` — YC adapter via `yc-oss/api` (static JSON, no key, no scraping).
- Run it: `python3 -m lib.sources.yc --batch summer-2025 --max-team-size 15 --hiring-only --limit 25`
- Judgment docs: `1-sources.md`, `2-filtering.md`.

**Not built yet:** Stage 2 automation, Stage 3, Stage 4.

**Stale / leftover (clean up as you touch them):** `CLAUDE.md` still lists pre-rename
names (`lib/yc_client.py`, `1-icp-rubric.md`) — sync it to the v2 layout and add an
`AGENTS.md` pointer. `lib/apollo_client.py` is still the OLD sales version (refactor in
Stage 3). `3-copy-frameworks.md` and `README.md` are old TiltIt content.

## 3. Immediate next step — write Stage 2 (FILTER)

Turn `outputs/signals.csv` → per-track `outputs/<track>/signals-filtered.csv` (signal
fields + `track, kept, cut_reason, fit_label, matched_anchor, fit_reason`), driven by
`2-filtering.md`. Tracks: `ai_eng`, `gtm_eng`. `fit_label` ∈ `strong|possible|edge`;
below edge → reject → `outputs/rejected.csv`.

The filter is two layers (defined in `2-filtering.md`):
- **Layer 2 — do this now (agent judgment).** Current data is **YC company-level
  signals with no job description**, so apply the **"YC company-level fit"** criteria in
  `2-filtering.md`: assign `track_hint` + `fit_label` from each signal's
  `description`/`location`/`headcount`/`isHiring`. No LLM API — you (the coding agent)
  classify in-session by reading the doc.
- **Layer 1 — defer.** Deterministic `lib/filters/` scripts that reject
  experience-ceiling postings ("3+ yrs required", senior titles) and boost early-career
  ones. They read a job **`description`**, which YC signals don't have. Build Layer 1
  **with the JobSpy source (Stage/Plan 4)**, not now — YAGNI.

Recommended minimal build (same pattern as discovery — thin mechanics, judgment in
markdown): a `lib/filtering.py` that reads `signals.csv`, scopes by `--track`, and
writes the `signals-filtered.csv` scaffold with the extra columns; you fill
`fit_label`/`track`/reasons by applying `2-filtering.md`. Don't bake judgment into code.

After Stage 2: **Stage 3** refactor `apollo_client.py` → enrichment-only; **Stage 4**
parse `GTM.docx` → `career_profile.yaml` (incl. authoring the missing `ai_eng`
professional summary), `4-note-framework.md`, `draft_client.py` (draft-only, cap 25).
Full sequence in spec §11.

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
