# CLAUDE.md — Startup Role Sourcing Kit (Brain File)

> Orchestration brain. Claude Code is the runtime. Judgment lives here and in the
> numbered strategy docs; mechanics live in thin, deterministic clients under `lib/`.
> **Read the matching strategy doc BEFORE executing any stage.**
>
> First session only: read `docs/PROJECT_BRIEF.md` once for full rationale and decisions.
>
> **⚠ Continuing the build / new agent → read `HANDOFF.md` first.** This file predates the
> v2 refactor and is partially stale on names (e.g. `lib/yc_client.py` is now
> `lib/sources/yc.py`; `1-icp-rubric.md`/`2-sources.md` are now `1-sources.md` +
> `2-filtering.md`). Where it disagrees with `HANDOFF.md` or
> `docs/superpowers/specs/2026-06-15-startup-role-sourcing-design.md` (v2), those win.

## Goal
Source early-stage, generalist-friendly AI / GTM roles at very new companies
(roughly <15 people, founded <18 months) and produce ONE hand-finishable,
personalized founder note per fit — **drafted, never sent.**

This is a job-search sourcing tool, not a cold-sales blaster. Low volume, high
personalization, reputation-sensitive. The early-founder community is small; one
spammy send burns it. Posture is a feature, not a constraint.

## Pipeline (run in order)
```
[1] DISCOVER → pull hiring/company signals per source → outputs/companies.csv
[2] SCORE    → 1-icp-rubric.md → tier each company for fit → outputs/companies-scored.csv
[3] ENRICH   → 3-enrichment.md → founder + verified email → outputs/contacts.csv
[4] DRAFT    → 4-note-framework.md + career_ledger.yaml → Gmail DRAFTS in lizhenrong1718@gmail.com (DRAFT ONLY; --local writes outputs/<track>/notes/*.md instead)
```
State is files in `outputs/`. Every stage is inspectable — stop and let me review
between stages before running the next one.

## Critical rules
1. **DRAFT-ONLY** is the default and the only mode until I explicitly say otherwise.
   No client sends email. `draft_client.py` writes Gmail drafts; it must never send.
2. **Hard cap** per run. Ask me for the number; default 10 new founder drafts.
3. **Tier 3 / DQ companies are not contacted.** Scoring decides who gets a draft.
4. **Keys load from `.env` only.** Never print keys in output, logs, or chat.
5. **Judgment in markdown** (rubric, frameworks); **mechanics in thin Python**
   (`lib/*.py` = argparse + requests, no decisions). Don't bury logic in code.
6. **Read the matching strategy doc before each stage.** Don't improvise a stage.
7. **Apollo is ENRICHMENT, never discovery.** Do not source companies from Apollo
   firmographics — that misses the hiring-intent signal, which is the whole point.
8. **Accuracy over reach.** Ground every note claim in `career_ledger.yaml`. No
   invented experience, no inflated metrics, no claims past the ledger's ceilings.

## Strategy docs (read before the matching stage)
- `docs/PROJECT_BRIEF.md` → full context + rationale (read once at kickoff)
- `2-sources.md`          → per-source pull instructions + normalized schema (before [1])
- `1-icp-rubric.md`       → fit scoring + tiers (before [2])
- `3-enrichment.md`       → founder ID + email validation (before [3])
- `4-note-framework.md`   → founder-note craft, grounded in the ledger (before [4])

## Folder structure
```
startup-role-sourcing/
├── CLAUDE.md                ← this file (auto-loaded every session)
├── 1-icp-rubric.md          ← fit FOR ME: stage/size, generalist, AI/GTM, signal recency
├── 2-sources.md             ← how to pull each source + the normalized companies.csv schema
├── 3-enrichment.md          ← founder identification + email-validation rules
├── 4-note-framework.md      ← founder-note craft rules, grounded in career_ledger.yaml
├── career_ledger.yaml       ← (already have it) proof-point bank for personalization
├── docs/
│   └── PROJECT_BRIEF.md      ← full handoff context (read once at kickoff)
├── lib/
│   ├── yc_client.py         ← newest-batch YC company puller          [START HERE]
│   ├── hn_client.py         ← monthly HN "Who's Hiring" parser
│   ├── apollo_client.py     ← founder + verified email (or Apollo MCP)
│   └── draft_client.py      ← Gmail draft-only; NEVER auto-send
├── outputs/                 ← companies.csv → companies-scored.csv → contacts.csv → notes/
└── .env                     ← API keys (gitignored, never committed)
```

## Build order
Build and prove ONE source end-to-end before adding others.
1. `lib/yc_client.py` — YC newest-batch puller (highest signal). **Start here.**
2. `2-sources.md` + `1-icp-rubric.md` — so [1] normalizes and [2] can tier it.
3. `lib/hn_client.py` — monthly HN "Who's Hiring" parser (second source).
4. `3-enrichment.md` + reuse my existing email-validation layer.
5. `lib/draft_client.py` — reuse my existing Gmail OAuth2 draft code; draft-only.
6. Later: Wellfound / TrueUp / X discovery; n8n scheduling.

## What I already own (slot in, don't rebuild)
- `career_ledger.yaml` — structured proof-point bank.
- Networking pipeline — SMTP/format email validation + Gmail OAuth2 draft layer.
- Apollo — connected; use for enrichment only.
- Resume-tailoring engine — embedding-matched proof-point selection to reuse in [4].
