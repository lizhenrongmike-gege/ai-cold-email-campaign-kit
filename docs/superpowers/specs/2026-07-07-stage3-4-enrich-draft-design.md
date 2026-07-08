# Design Spec — Stage 3 (Enrich) + Stage 4 (Draft)

**Date:** 2026-07-07
**Status:** Approved design, pre-implementation
**Extends:** `2026-06-15-startup-role-sourcing-design.md` (v2). This spec details Stages 3–4 and
**supersedes v2 decision #8** — the pipeline is no longer "no LLM API." It is now **API-hybrid**
(deterministic plumbing + Claude API for the reasoning steps). See §2.
**Rationale sources this session:** founder-email research (subject/body/artifact), Apollo cost
decision, generation-architecture decision. Standing rules: `CLAUDE.md`, `AGENTS.md`.

---

## 1. Purpose & scope

- **Stage 3 — ENRICH:** for each Layer-2 survivor we intend to draft, resolve the **person in
  charge** + a **verified email** (via Apollo only), and gather **company context** for the note
  (free, from the Apify data already in `signals.csv`). Output: `outputs/<track>/contacts.csv`.
- **Stage 4 — DRAFT:** generate one hand-finishable, highly personalized founder email
  (**subject + body**) per contact, grounded strictly in `career_profile.yaml`. **Draft-only** — the
  human reviews and sends. Output: `outputs/<track>/notes/<company>.md` + a Gmail draft.

Everything before generation is assembled deterministically or by cheap upstream calls, so the draft
step is a single, bounded writing job.

---

## 2. Cross-cutting decisions locked this session

| # | Decision |
|---|----------|
| 1 | **API-hybrid** (supersedes v2 #8). Mechanics + guardrails stay deterministic; the three *reasoning* steps run on the Claude API. |
| 2 | **Model tiering.** `claude-haiku-4-5` for volume reasoning (Layer-2 fit classification, company-context distill). `claude-opus-4-8` for the ~25 final drafts (quality). |
| 3 | **Reasoning-step seam.** Each reasoning step sits behind a clean interface (`lib/llm/`) with an API implementation as the default and room for an in-session/no-API implementation later. Never blocked on the choice. |
| 4 | **Keys.** `ANTHROPIC_API_KEY` and `APOLLO_API_KEY` from `.env` only, never printed. |
| 5 | **Cost is trivial at this volume.** Prompt caching + structured outputs keep a full run of 25 Opus drafts at ~$0.30, plus pennies for Haiku classification. This was the original reason for "no API"; at personal-job-search volume it does not apply. |
| 6 | **Posture unchanged.** Draft-only always; hard cap **25** drafts/run; human hand-finishes and sends. |

**Prompt-caching note:** the note framework + few-shot examples form a byte-stable prefix and must
exceed the Opus 4.8 cache minimum (4096 tokens) to cache; if it's shorter, caching silently no-ops
and cost is still trivial.

---

## 3. Stage 3 — ENRICH (Apollo-only, credit-thrifty)

**Provider decision:** Apollo is the **only** enrichment provider, used for **all** companies
regardless of size. The full DIY email stack (SMTP verifier, catch-all corroboration, footprint
search, tiering) is **not built** — Apollo returns a verified email with status, which deletes that
entire failure-prone subsystem. Buy the $59/mo plan (2,500 credits) once the pipeline is proven to
produce good drafts; until then, the free tier (100 credits/mo) covers proving it out.

### 3.1 What Apollo does — two actions, only one costs a credit
1. **People-search (free):** filter by organization + title/seniority/department. **Size-aware
   routing** (judgment in `3-enrichment.md`):
   - Founder-led / tiny (≤ ~20, or role title contains "Founding"): target the founder / C-suite.
     We already have founder names from Apify (`people` field) to match against.
   - Established: target the function's hiring owner — Head of Engineering, Eng Manager, or
     Recruiter/Talent — **not** the CEO by default.
2. **People-match reveal (1 credit):** reveal a verified email for the **one** chosen person.

### 3.2 Credit-thrift rules (structural)
- Search is free; only reveal costs. Reveal **once** per target.
- Reveal **only** for Layer-2 survivors with `outreach_readiness = enrich`.
- Never reveal for `research_more` or rejected rows.
- Total reveals ≈ drafts; capped by the draft cap (25/run).

### 3.3 Company context (free — no Apollo, no new scraping)
The email's hook material comes from the Apify data already in `signals.csv` (`description`,
`one_liner`, `tagline`, founders, `team_size`, batch, location). Top up only when thin, with **1–2
targeted `web_fetch`es** (homepage + latest post) — never a full crawl. A **Haiku** distill call
(structured output) turns the gathered text into the context block:
`what_they_build, recent_hook, hook_source_url, stage_signal, problem_hypothesis`.

### 3.4 Access & code
- **MCP first.** For proving the pipeline, the in-session agent drives Apollo directly via **MCP**
  (`apollo_mixed_people_api_search` → `apollo_people_match`) — zero build. **Refactor to a thin
  `apollo_client` only after** the pipeline runs end-to-end and the generated email quality is good
  enough to justify the spend (money on the Apollo plan, effort on the client). Either way:
  **enrichment-only — no discovery via Apollo, no sending.**
- **⚠ Free plan blocks the Apollo *API*, but the *web app* allows manual reveals (probed
  2026-07-08).** Both `apollo_people_match` and `apollo_mixed_people_api_search` return
  `API_INACCESSIBLE` on the free plan — so **automated** enrichment needs the paid plan. But the
  free **web app** (75 credits shown) reveals contacts and exports them. So the prove-it phase
  sources real, Apollo-verified contacts via **web-app reveal → CSV export → map to `contacts.csv`**;
  automated Stage-3 enrichment via the API is the **post-purchase** build. Same contract either way.
- During the MCP phase, the **deterministic** parts stay in code (`lib/enrich.py`): the size-aware
  person-selection rule, the reveal-eligibility gate (`enrich`-only), and `contacts.csv` assembly.
  The agent calls Apollo MCP for search/reveal and hands results to those functions. The thin-client
  refactor later moves the MCP calls behind a testable interface.
- The old sales `apollo_client.py` (company discovery + ICP constants) is refactored/removed.
- A `lib/enrichment/` provider interface is kept as a thin seam so a future Hunter/DIY provider can
  slot in *if* Apollo is ever dropped — but only Apollo is implemented now.

### 3.5 Output
`outputs/<track>/contacts.csv` — person fields (`first_name, last_name, title, is_founder,
person_linkedin, email, email_status`) + the `company_context` block + carried keys
(`company, domain, dedupe_key, track, fit_label`).

---

## 4. Stage 4 — DRAFT

### 4.1 `career_profile.yaml` (one-time, `lib/parse_resume.py`)
Parse `GTM.docx` → `career_profile.yaml`, run once. **Author the missing `ai_eng`
professional_summary** from the same experience (no new claims). Structure:
- `professional_summaries: {ai_eng, gtm_eng}`
- `experience[]` / `builds[]` — per bullet: `claim, metric, methods, keywords`
- `artifacts[]` per track — `{name, one_line, outcome, url, keywords}`
- `ceilings` — exactly what the resume states
**Resume bullets are the ceiling.** No claim/metric/framing beyond them.

### 4.2 Reconcile (per person, `lib/reconcile.py`)
`ai_eng/contacts.csv` + `gtm_eng/contacts.csv` → dedupe per person → `outputs/draft-worklist.csv`:
one row per person, in the **higher `fit_label`** track, capped at 25.

### 4.3 Content pillars (→ `4-note-framework.md`)
Grounded in this session's research:

- **Artifact:** exactly **one** role-relevant **link** (never an attachment, never a portfolio
  dump), embedding-matched to the role, carrying one quantified outcome. Heavier material is
  *offered* only if they reply.
- **Subject:** honest self-description — **no impersonation, no clickbait**. Format:
  `[sharp qualifier] interested in [role title] @ [company]` (≤ ~9 words, low caps).
  Examples of the pattern: "CMU Engineer Interested in Data Science @ Asana."
- **Body:** three moves, ~75–110 words:
  1. Why you're writing + a specific true company hook (homework) + **name the exact role** +
     the honest "you're leading hiring for this, so I'm reaching out directly" framing.
  2. Narrative → why me: background mapped to the role + one quantified proof + the one artifact link.
  3. Focusing statement + a **low-friction, interest-based ask** ("would you be open to a quick
     15 min?"). The goal is to get **time, not the job**.
- **Guardrails:** name the exact role; one link; one proof; one ask; never attach; never impersonate.

### 4.4 Generation architecture — **single Opus 4.8 call per contact**
Decided against multi-agent, part-by-part, and long-chain/memory: the email is one short coherent
artifact, and all decomposition (fit classification, artifact match, context) already happened
upstream. One coherent artifact needs one coherent writer.

- **Brief assembly (deterministic, `lib/draft.py`):** track `professional_summary` +
  embedding-matched bullets (reuse the resume-tailoring engine) + the matched artifact + the
  `company_context` hook + the exact role `title`.
- **One `claude-opus-4-8` call:** `system` = frozen `4-note-framework.md` + subject formula +
  2–3 few-shot *good* emails + guardrails (**prompt-cached** prefix); `user` = this contact's brief
  (volatile, after the cache breakpoint). **Output = subject + body together via structured output**
  (`output_config.format` / `messages.parse()`), so the subject reflects the body's real angle.
  Adaptive thinking on, `effort: high`.
- **Human hand-finish = the final quality pass** (draft-only). An automated humanizer/self-critique
  pass is deferred — redundant with the human step.

### 4.5 `draft_client` (draft-only)
Gmail **draft creation only** — no `send()` path exists in the module (hard invariant). Reuse the
existing Gmail OAuth2 layer, or the Gmail MCP `create_draft`. Writes
`outputs/<track>/notes/<company>.md` + a Gmail draft. Cap 25.

### 4.6 Feedback seam (Phase-4 park)
`draft.py` writes `results.csv` columns now
(`company, role, track, matched_anchor, fit_label, sent_date, replied`). The reply-poller (Gmail API:
a sent thread that gains a reply → `replied=true`) is deferred. Ingestion = reply-rate by
`matched_anchor` / `fit_label` → retune anchors (**the anchors are the rubric**; no model retraining).

---

## 5. End-to-end data flow

```
[1] DISCOVER  adapters → signals.csv                         (source-agnostic, deduped)
[2] FILTER    per --track: Layer 1 (deterministic scripts) + Layer 2 (Haiku classify)
              → outputs/<track>/signals-filtered.csv
[3] ENRICH    Apollo person + verified email  ·  company_context from Apify (+Haiku distill)
              → outputs/<track>/contacts.csv        (reveal only for outreach_readiness=enrich)
[R] RECONCILE per person, higher fit_label, cap 25 → outputs/draft-worklist.csv
[4] DRAFT     deterministic brief → single Opus 4.8 (subject+body, structured, cached framework)
              → outputs/<track>/notes/<company>.md + Gmail draft   [DRAFT ONLY]
```

---

## 6. Output schemas

- **`contacts.csv`** — the single contact contract: **Stage-4 input == Stage-3 output**. Field
  names align to the Apollo people export (probed 2026-07-08) so mapping is a rename. ~22 fields:
  - *from the signal:* `company, domain, role_title, apply_url, track, fit_label, dedupe_key`
  - *company context (Apify; funding from Apollo):* `what_they_build, team_size, batch, recent_hook,
    hook_source_url, latest_funding, last_raised_at`
  - *person (Apollo reveal):* `first_name, last_name, person_title, is_founder, email, email_status`
    (`Verified`/`Likely`/`Unavailable`), `email_catchall` (`Not Catch-all`/`Catch-all`),
    `person_linkedin, apollo_contact_id`.
  - Apollo export → this contract drops ~50 unused columns (phones, industry/NAICS, technologies,
    revenue, address, social, Apollo's own send-tracking, secondary/tertiary email).
- **`draft-worklist.csv`** — one row per person (higher-fit track): identity + email + track +
  fit_label + the fields the brief needs.
- **`career_profile.yaml`** — §4.1.
- **`results.csv`** — `company, role, track, matched_anchor, fit_label, sent_date, replied`.

---

## 7. Files (new / changed)

**Judgment (markdown):** `3-enrichment.md` (person-in-charge, size-aware routing, when to reveal),
`4-note-framework.md` (subject formula + body moves + guardrails + few-shot).
**Mechanics (python):** `lib/enrichment/` (provider interface + `apollo`), `lib/enrich.py`,
`lib/reconcile.py`, `lib/parse_resume.py` (one-time), `lib/draft.py`, `lib/draft_client.py`,
`lib/llm/` (the reasoning-step seam: `classify`, `distill`, `draft` implementations).
**Refactor/remove:** old sales `apollo_client.py` (discovery + ICP constants); old TiltIt
`README.md` / `3-copy-frameworks.md`.
**Grounding (gitignored):** `career_profile.yaml`, `GTM.docx`.

---

## 8. Guardrails (non-negotiable)

Draft-only, ever, until explicitly changed; hard cap **25**; Apollo **enrichment-only**, never
discovery, never send; `.env` keys never printed; `career_profile.yaml` is the ceiling; **no
impersonation, no attachments** in drafts; `.env`, `outputs/`, `career_profile.yaml`, `GTM.docx`
gitignored.

---

## 9. Build order

**Reordered** because the free plan blocks the Apollo people API (§3.4): the purchase gate is draft
*quality*, which is provable without automated enrichment.

1. **Plan A — Stage 4 draft, proven on a manual contact.** `lib/parse_resume.py` →
   `career_profile.yaml` (+ authored `ai_eng` summary), `4-note-framework.md`, `lib/draft.py`
   (single Opus, brief → structured subject+body), `lib/draft_client.py` (draft-only). Feed it one
   **manually-sourced** contact (email by hand) + the free Apify `company_context`. **This is the
   gate:** prove the email quality is good enough to justify the spend.
2. **Decision point — buy Apollo** once the drafts are good.
3. **Plan B — Stage 3 automated enrichment + Reconcile.** `lib/enrichment/` + `lib/enrich.py`
   (Apollo MCP person + reveal, size-aware, credit-thrifty) + `company_context` distill,
   `lib/reconcile.py`, `3-enrichment.md`. The people API works now that the plan is paid. Prove
   `contacts.csv` on **14.ai** and **Circleback**.
4. **After Stage 3 is stable:** refactor Apollo MCP → a thin testable `apollo_client`.
5. **Later:** reply-poller (feedback loop); optional humanizer pass; Hunter/DIY provider behind the
   enrichment seam *only if* Apollo is dropped.

---

## 10. Testing

- **Stage 3 (MCP phase):** the Apollo calls are driven in-session, so unit tests target the
  **deterministic** functions directly — size-aware person selection and the reveal-eligibility gate
  (assert it returns "reveal" **only** for `enrich` rows), plus `contacts.csv` assembly and
  `company_context` distill against a fixture. Full mocked-Apollo unit coverage arrives with the
  thin-client refactor. LLM calls mocked.
- **Stage 4:** brief assembly is deterministic (unit-testable); note-framework guardrails are
  checkable (role named, exactly one link, no attachment, no impersonation markers); assert
  `draft_client` exposes **no send path**. LLM calls mocked.
- TDD per task; `python3 -m pytest -q`.

---

## 11. Open items (non-blocking)

- **Apollo coverage of tiny YC founders (probed 2026-07-08, web app):** 14.ai (3 ppl) → **miss**;
  Sixtyfour (~10 ppl) → **hit**, `saarth@sixtyfour.ai`, `Verified` + `Not Catch-all`. Read: Apollo
  covers small-but-established startups, misses the very tiniest (sub-~5). Stage 3 needs a
  **skip-or-manual fallback** for the tiniest founder-led cos; not a blocker.
- **`ai_eng` professional summary** — authored during `parse_resume`.
- **Anchor backfill** — continues as real runs come in.
- **Deferred Stage-1/2 refinements (recorded so they aren't lost; current output is "valid enough"
  per the owner):**
  - **Approach B** — add optional structured signal fields (`min_years_experience`,
    `seniority_level`) + the field-tiering contract, so Layer 1 reads a clean field instead of
    parsing Apify's `raw_notes` format.
  - **Config area** — `config/sources.yaml` per-source **pull list** (recall-first `searchQuery` +
    broadened `roleFilter`), so discovery casts the wide net that surfaced the ICP variants.
  - **Year-floor gate stays a hard reject** — confirmed as a *conversion* filter (explicit "3+ yrs
    required" signals a role the owner won't win), not relaxed.
