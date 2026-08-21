# Role-Scoped, Post-Based Outreach (SignalCard v2) — Design

**Status:** draft for review · **Date:** 2026-07-23 · **Supersedes:** the enrichment + SignalCard shape from `2026-07-21-stage4-strategist-signalcard-design.md` and `2026-07-22-founder-research-vertex.md` (v1). The Strategist→Writer→draft *spine* and all safety invariants carry over unchanged.

## Goal

Replace the thin, snippet-based, typed-field SignalCard with a **role-scoped, post-content** pipeline: derive the problems this *role* implies, scrape the company's and the target person's actual LinkedIn posts (full text) plus role-scoped web, distill the haul to **3–4 flat, role-relevant signals** (each carrying `signal → implication` and one citable source), let the Strategist pick the single best angle, and have the Writer produce a **complete, application-shaped email** with a source-attributed hook. Draft-only.

## Why (what's wrong with v1)

Observed on a real 5-contact run:
1. **Snippet depth, not insight.** `product_friction` etc. are Haiku compressions of Vertex *search snippets*; nothing ever reads a page. Signals read like labels ("YC W25") with no implication.
2. **Off-mission `person` angle.** The `person_available` gate biased the Strategist toward the person signal whenever one existed — a recruiter's generic "interview volume climbing" post got bent into a recruiting-tool pitch, off the role being applied for.
3. **Doesn't read like an application.** No greeting, no "who I am / what I'm applying for," no sign-off; hooks state a claim without attributing where it came from.
4. **Curated facts silently overridden.** Vertex `why_now` replaced curated funding, sometimes with an older/third-party figure.

## Design principles

- **Role is the entry point.** Retrieval and filtering are scoped to the problems the *role* solves — not the whole company/person.
- **Filter removes noise; Strategist picks the angle.** Two distinct jobs, two models. Filtering by role-relevance is *not* imposing a hierarchy — after noise is gone, all surviving signals are presented flat and the Strategist chooses.
- **Everything arrives as processed text.** No agent ever fetches a URL. A summarizer turns each raw post into `signal → implication (for this role)` with one citable source.
- **Never fabricate; empty is valid.** Signals come only from retrieved content; person signals require verified authorship by the target. No scrape → graceful fallback to JD + curated facts.
- **Draft-only, config-gated, injectable.** No live scrape/search without tokens; every external boundary is injected for offline tests. Draft-only invariant unchanged (no send path).
- **Least-powerful model per job.** Haiku for theme derivation and the bulk filter; Sonnet for the Strategist and Writer.

## Pipeline

```
Stage 3.5 — ENRICH (new, richer)
  1. Theme derivation (Haiku)      role + JD mandate → 3–5 problem themes  [approach (c): track backbone + JD sharpen]
  2. Retrieve (broad, role-scoped) Apify company posts (~10) + Apify person posts (~10, via person_linkedin)
                                   + Vertex web queries scoped by theme        [recency window ~6 months]
  3. Filter + distill (Haiku)      cluster by theme → one signal per distinct theme (merge redundant, cite sharpest);
                                   person-authored posts always own slot; drop noise; cap 3–4 signals
  → SignalCard v2 (flat candidate signals)

Stage 4 — DECIDE + WRITE (spine unchanged)
  4. Strategist (Sonnet)           pick ONE candidate signal (angle) by role-fit; choose proof from flat bank; frame + bridge
  5. Writer (Sonnet)               complete application email: greeting → source-attributed hook → identity/intent
                                   → proof → optional link → CTA → sign-off
  6. draft-only to disk + optional Gmail draft
```

## The central interface — SignalCard v2 (the contract everything hangs off)

Rendered exactly like this to the Strategist (illustrative data, real structure):

```
SIGNALCARD — Campfire · AI GTM Engineer (gtm_eng)
CONTACT: Andrew Greener — Head of Business Operations (founder: no)
ROLE MANDATE: build/own the revenue tech stack — CRM integrations, automations, data for Sales & Marketing to scale
ROLE THEMES: outbound scaling · lead routing · GTM tool integration · funnel instrumentation

CANDIDATE SIGNALS  (role-relevant, flat — pick ONE angle):
  [0] company-post · theme: GTM tool integration · corroborated x2 · 2026-01
      SIGNAL → natively wiring Ramp + Rippling + Salesforce; posted about data "living in five tools"
      IMPLICATION → the revenue stack is being stitched together now; owning those integrations is the open gap
      CITE → "we're done with data living in five tools..." — https://linkedin.com/posts/... (John Glasgow, CEO)
  [1] person-post · Andrew Greener (the contact) · theme: funnel instrumentation · 2025-12
      SIGNAL → posted about rebuilding attribution/reporting after the raise
      IMPLICATION → he personally owns the reporting pain a GTM engineer would automate → warm peer angle
      CITE → "spent the week untangling our attribution..." — https://linkedin.com/posts/...
  [2] web · theme: funding/scale · 2025-06
      SIGNAL → $35M raise + 11 promotions in a few months
      IMPLICATION → hiring surge outruns GTM automation → capacity strain
      CITE → https://techcrunch.com/...
```

The proof bank is appended (as today) — see Proof bank below.

**Signal object schema (each candidate):**

| field | meaning |
|---|---|
| `source_type` | `company_post` \| `person_post` \| `web` |
| `theme` | which role theme it maps to |
| `author` | post author (for `person_post`, verified == the target contact) |
| `date` | ISO month |
| `signal` | what they said/did (processed, ≤1–2 lines) |
| `implication` | what it means *for this role* (the "so what") |
| `cite_quote` | the one sharpest line to attribute in the email (may be empty for `web`) |
| `cite_url` | the single citable source URL |
| `corroboration` | count of posts backing this theme (≥1) |

**Rules the Filter enforces (this is the crux):**
- **Same theme, multiple posts → ONE signal.** Merge the essence into `implication`; set `cite_*` to the single sharpest post; set `corroboration` to the count.
- **Different themes → separate signals.**
- **A person-authored post always gets its own slot**, even if its theme overlaps a company signal — so the peer "I read your post" angle competes fairly. Authorship must be verified (author matches the target's name/`person_linkedin`); an unverified "person" post is treated as `web`, never `person_post`.
- **Cap at 3–4 signals**, strongest and most distinct. Reserve a slot for a strong verified person-post when one exists.
- The Filter does **not** choose the final angle; it only removes noise and redundancy.

## Component specs

### 1. Theme derivation (Haiku) — approach (c)
- Input: `track`, distilled `jd_mandate`, `role_title`.
- A small **per-track backbone** (checked into a doc/config), e.g. `gtm_eng → [outbound scaling, lead routing, lifecycle/activation, funnel instrumentation, GTM tool integration]`; `ai_eng → [agent reliability, evals, model/inference optimization, production LLM systems, data/extraction pipelines]`.
- Haiku expands/sharpens with 1–2 JD-specific themes. Output: 3–5 short theme strings.
- Fallback if no LLM/JD: the track backbone alone.

### 2. Retrieval (role-scoped, broad)
- **Apify company posts:** resolve the company LinkedIn page (from `company`/`domain`), pull last ~10 posts (full text, author, date, url, reactions), recency ~6 months.
- **Apify person posts:** feed `person_linkedin` (already in `contacts.csv`), pull last ~10 posts. Works for founder or recruiter alike.
- **Vertex web:** per-theme queries (`"{company}" {theme}`) for non-LinkedIn content (blogs, news, X, podcasts). Snippet-level is acceptable here (discovery); LinkedIn is where full text matters.
- All behind injected adapters; config-gated on `APIFY_TOKEN` / `VERTEX_*`. Missing tokens → that source yields `[]` (no crash).

### 3. Filter + distill (Haiku, role-conditioned)
- Input: `role_title`, `jd_mandate`, `themes`, and the merged haul (company posts + person posts + web hits), each with full text + author + date + url.
- Output: the flat list of 3–4 signal objects per the schema/rules above.
- One pass over the batch (cheap). Prompt hard-rules: never fabricate; keep only theme-relevant items; verify person authorship; merge within theme; person-post own slot.

### 4. Strategist (Sonnet) — `4-strategy.md`
- Input: SignalCard v2 (flat signals) + proof bank.
- Output JSON: `{"chosen_signal": <int>, "problem_frame": "...", "chosen_proof": <int>, "chosen_artifact": "<name>", "bridge_line": "..."}`.
  - `chosen_signal` replaces the old `angle` enum — the angle *is* whichever candidate signal it leads with (role-fit is the selection criterion).
  - `problem_frame`: the chosen signal's `signal → implication` sharpened into a hook tied to the role; hedged; no fabricated target metrics.
- Validation (fail fast, as v1): `chosen_signal` in range; `chosen_proof` in range; `chosen_artifact` in bank; non-empty `problem_frame`/`bridge_line`.
- The chosen signal's `cite_quote`/`cite_url`/`source_type`/`author` are carried into the writer brief so the hook can be source-attributed.

### 5. Writer (Sonnet) — `4-note-framework.md`
Complete, application-shaped email. **Subject:** a short, specific line tied to the chosen signal's theme (an observation or question about *their* problem — e.g. "Question about Campfire's revenue-stack integrations"), never the old "[my label] interested in [role] @ [company]" template.
```
Hi [First],

[Source-attributed hook — "I saw your post about X / your $Y raise …" + the implication tied to the role, hedged. 1–2 sentences.]

[Identity + intent — "I'm an early-career [track descriptor] who builds [X]; I'm interested in the [role_title] opening." Makes the email unmistakably a job application.]

[Proof — the one chosen proof, within ceilings; the artifact link is OPTIONAL (never attach).]

[Bridge to their problem + soft CTA — "would you be open to a quick 15 min?"]

Best,
[Sender name]
```
- **Link optional.** Unlinked artifacts are first-class (see Proof bank).
- Source attribution must be honest to the real source (a LinkedIn post is a post, a raise is a raise — never invent "your website").
- Never exceed ceilings; invent nothing outside the card/bank.

### 6. Proof bank — unlinked artifacts (§8)
- `career_profile.yaml` artifacts: `url` becomes **optional**; add artifacts that have no repo/link.
- `render_bank` / `build_writer_brief` treat linked and unlinked artifacts **identically** — no ranking, no bias toward linked ones. The Strategist picks purely on context fit; the Writer includes the link only if one exists.

## Data contracts / changes

- **`career_profile.yaml`:** artifact `url` optional; add a top-level `name` (and optional `signoff`) for the email sign-off. *(Input needed from user: the name to sign with.)*
- **`ContactRecord` / `contacts.csv`:** already carries `person_linkedin`, `company`, `domain`. May add a resolved `company_linkedin` (optional; resolvable at retrieval time otherwise).
- **New enrichment output:** `list[Signal]` (schema above) → consumed by SignalCard v2.
- **SignalCard v2 dataclass:** `company, role_title, track, contact_*, jd_mandate, themes: list[str], signals: list[Signal]`, with `to_prompt()` rendering the format above. Removes `why_now/product_friction/person_recent_signal/person_built` typed fields and the `person_available()` gate.

## Error handling / fallbacks

- **No posts / no tokens:** enrichment returns an empty signal list → the card still renders `ROLE MANDATE` + a single `web/funding` signal from curated `contacts.csv` facts, so the Strategist can still run (degrades to a v1-like company/funding hook). Never crashes; per-contact isolation so one failure doesn't sink the run.
- **Unverified person authorship:** demote to `web`, never present as the person's own voice.
- **Curated vs scraped funding conflict:** curated `contacts.csv` funding is the default; a scraped funding signal is added as a *candidate* (with its source) — the Strategist/human reconciles; we never silently overwrite.

## Cost & sustainability

Per contact: 1 Haiku (themes) + 2 Apify runs + a few Vertex queries + 1 Haiku (filter) + 1 Sonnet (strategist) + 1 Sonnet (writer). Apify is the only new paid dependency; everything runs as deterministic Python off the main agent (no agent-context bloat), prompt-cached where static. Config-gated so a no-token run is free and offline.

## Scope

- **In:** LinkedIn company + person posts (full text via Apify), role-scoped web (Vertex), JD-derived themes, application-shaped writer, unlinked artifacts, per-track theme backbone.
- **Out / deferred:** website / product-teardown scraping (the "your demo form routes to a generic Calendly" tier); an n8n wrapper for that harder enrichment; any send path.

## Testing strategy

- Unit: theme derivation (fake Haiku), filter clustering rules (same-theme-merge, distinct-theme-keep, person-slot, authorship demotion, cap) with injected posts, Strategist validation, writer format (greeting + identity + sign-off + optional link present/absent), proof bank with unlinked artifacts.
- Integration (offline): full `run_draft` real-wiring path with all external adapters (Apify, Vertex, LLMs) monkeypatched — proves the flat card reaches the Strategist and a complete email is produced; asserts zero network calls (extend the autouse `VERTEX_*`/`APIFY_*` env guard).
- Draft-only grep guard preserved.

## Phasing (one spec, two buildable halves; the SignalCard v2 contract is the seam)

- **Phase A — decide + write** (no external deps): SignalCard v2 dataclass + `to_prompt`, Strategist (`chosen_signal`), Writer (application format), proof-bank unlinked artifacts, sign-off. Built and fully tested against a **stubbed** enrichment that emits a flat signal list. Delivers the format/quality wins (§7/§8) immediately.
- **Phase B — enrich** (external deps): theme derivation, Apify company/person scrapers, role-scoped Vertex, the Filter/distill layer, authorship verification, fallbacks — producing the real signal list that flows into Phase A.

## Open questions / decisions locked

- Locked: themes (c) track-backbone + JD-sharpen; 10 + 10 posts; ~6-month recency; filter cap 3–4; person-authored post always its own slot; Filter distills to `signal→implication`+cite; Strategist picks among flat signals; two-model (Haiku filter / Sonnet strategist).
- Needs user input before/at build: (1) the **sign-off name** for the writer; (2) branch choice — continue on `stage4-strategist-signalcard` (v2 supersedes v1 in place) or a fresh branch off it.
- Deferred by decision: website scraping, n8n wrapper.
