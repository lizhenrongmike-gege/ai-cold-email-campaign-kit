# Design Spec — Stage 4 Redesign: SignalCard + Strategist + Writer

**Date:** 2026-07-21
**Status:** Approved design (brainstorming complete), pre-implementation
**Extends:** `2026-07-07-stage3-4-enrich-draft-design.md`.
**Supersedes** that spec's **§4.4 single-Opus-call decision** and its embedding-match assumption.
It **realizes** that spec's unbuilt §3.3 `problem_hypothesis` intent — the framing step it assumed
"already happened upstream" was never actually built; the shipped `build_brief` dumps the whole proof
bank on one writer. This spec builds the missing step.
**Rationale source this session:** quality review of the last run (`outputs/{gtm_eng,ai_eng}/notes/`)
+ founder-email research (AIDA / signal-based hook). Standing rules: `CLAUDE.md`, `AGENTS.md`.

---

## 1. Problem (from the last run)

Stage 4 today assembles one deterministic brief per contact (`lib/draft.py::build_brief`) and hands a
**single Opus 4.8 call** every job at once: infer the company's problem, frame a hook, pick a proof
from the whole bank, pick a matching artifact, bridge them, and write in voice within ceilings. Two
failures follow, both visible across the six drafts in the last run:

- **Generic hooks — description, not a problem frame.** The hook input (`recent_hook`) only sometimes
  carries a real tension. When it does — HUD: *"the product sells itself; the challenge is finding the
  right buyers at scale"* — the email is sharper (though even HUD only *quotes the JD's framing back*, still below the §2.1 bar).
  When it's funding+logos (Serval, Campfire) or a plain
  description (Cooper), the email is flat. **The writer is only as sharp as its input.**
- **Plugged-in proofs.** The brief hands the writer all 5 bullets + 3 artifacts and says "pick the
  best," so it defaults to the track flagship every time — the 14%→47% lifecycle proof appears in both
  Resend and Campfire; the Claude-extraction proof in both Cooper and Sixtyfour — and the bridge
  degrades to filler ("exactly what I like building").

**Root cause:** email quality tracks input-signal quality **1:1**, and the richest signal — the full
JD, computed at Stage 2 — is discarded before Stage 4. `signals-filtered.csv` keeps the full
`description`; `contacts.csv` keeps only compressed summaries. The single writer is asked to
manufacture a hook the pipeline never handed it.

---

## 2. Goal & non-goals

**Goal.** Reproduce the quality of the **three worked-example hooks** (§2.1) for **every** contact, by
moving the judgment upstream of the writer: compute a real problem frame and select the one matching
proof **before** writing, so the writer receives a pre-digested, high-signal plan and only has to
write it well. (Even HUD — the sharpest email of the last run — only *quotes the JD's framing back*;
that is the ceiling of the old approach and still **below** this bar.)

**Non-goals.** Changing the 4-move email *shape* (settled — this is an engineering problem, not a
strategy one); sending (draft-only stays); high volume; retraining models.

### 2.1 Quality bar — three worked-example hooks

The target output is one of three proven hook patterns, chosen per contact by the Strategist. These
are the few-shot examples baked into `4-note-framework.md` and the bar for the golden re-run (§11).
All three share one shape: **specific signal → the pain it implies → a hedged consequence → matched
proof + one link → low-friction ask.**

1. **`product_pain`** (technical / eng roles) — name a *specific* friction in their product / system /
   stack, then its likely cost, proving you'd already do the job. *"I noticed your demo form routes to
   a generic booking page rather than routing enterprise leads by size — at your scale that usually
   costs ~15–20% in pipeline drop-off. I build automated lead triage: [proof + link]."*
2. **`growth_signal`** (growth / GTM / sales roles) — a macro company trigger (funding / rapid hiring /
   expansion) → the strain it *usually* creates → why they need this skill now. *"You're rapidly
   expanding your mid-market AE team — rapid AE hiring typically strains top-of-funnel. I build
   programmatic outbound sourcing: [proof + link]."*
3. **`person`** (founder / VP who posts publicly; early-stage) — reference their *genuine* recent post
   or public work, land the shared problem peer-to-peer. *"Your post on LLMs hallucinating employee
   counts was spot on — I hit the same wall and solved it by [proof + link]. Would love to swap
   notes."*

**Adopted from the examples:** the signal→pain→consequence hook shape, angle-matched subjects, warm
low-friction CTA. **NOT adopted — our guardrails override:** the source examples *attach* a
portfolio/resume; **we link exactly one artifact, never attach.** Consequence clauses stay **general
and hedged** ("usually", "typically") — **never a fabricated specific metric about the target**, never
a claim about their internal numbers we don't have. Subjects stay honest — no clickbait, no
impersonation.

---

## 3. Architecture — three stages replacing the single call

```
[Enrich]     contacts.csv row (Apollo person + company fields)
             + full JD (re-plumbed from Stage 2) + best-effort web search
             → SignalCard  (observed facts only — no inference)
   ↓
[Strategize] SignalCard + the track's full proof bank (career_profile.yaml)
             → OutreachPlan { angle, problem_frame, chosen_proof, chosen_artifact, bridge_line }
   ↓         ← REVIEW CHECKPOINT: OutreachPlan persisted to disk before any prose is written
[Write]      OutreachPlan + 4-note-framework.md + ceilings
             → { subject, body }   [DRAFT ONLY]
```

Runs per row of the capped `draft-worklist.csv` (reconcile + cap unchanged from the prior spec).

**Why merge framing + selection into one Strategist call** (vs. two specialist calls): they are
**bidirectionally coupled** — the best hook depends on which proof can back it, and the best proof
depends on the hook. Two independent calls can diverge (framer commits to a person-hook about the
founder's post; selector independently grabs the lifecycle proof; the bridge is incoherent). One call
reasoning jointly cannot self-contradict, and the structured `OutreachPlan` keeps it fully
inspectable. (If maximal isolation is ever wanted, the safe variant is *sequential* — frame, then
select **conditioned on** the frame — never two independent calls.)

---

## 4. Stage A — SignalCard (supersedes the §3.3 `company_context` block)

**Observed facts only.** Inference (the problem frame, the angle, the matched proof) is the
Strategist's job, not the card's. Every field carries its **source URL** for audit.

| Field | Req? | Source |
|---|---|---|
| `value_prop` | ✓ | have it (`what_they_build`) — one sentence: what they sell |
| `stage` | ✓ | have it (Apollo) — team size + age bucket |
| `why_now` | ✓ | Apollo funding + JD + web search — the single freshest **dated** trigger (raise amt/date/lead, launch, expansion, growth stat, or "first-X hire") |
| `jd_mandate` | ✓ | **full JD** (re-plumbed from Stage 2) — the exact thing this hire owns / bottleneck the JD names, in the JD's own words |
| `product_friction` | optional | light `web_fetch` of their site / product / docs — one *genuine, specific* friction (signup / pricing / routing gap, missing capability) **+ URL**; feeds the `product_pain` hook |
| `person_recent_signal` | optional | web / X search — one *genuine* recent (≤60d) post/comment theme **+ URL** |
| `person_built` | optional | web search — one specific public artifact they made (repo/talk/post) |

**Guardrails.** Person fields **and `product_friction`** are **best-effort and never fabricated** —
empty is normal. When `product_friction` is absent, the `product_pain` hook is derived from
`jd_mandate` reframed as a *current* pain (what they're hiring to build is what's manual / missing
today, plus a hedged consequence). The Strategist falls back across angles when a signal is empty
(ties to `CLAUDE.md` rule #8, accuracy over reach).

### 4.1 Sources & providers
- **Apollo** (connected): funding, headcount, person title/name/LinkedIn → `stage`, part of `why_now`.
- **Full JD:** carry `signals-filtered.csv`'s `description` forward into the contacts contract as a
  new `jd_text` column (populated at Stage 3), then distill to `jd_mandate` at draft time. This
  restores the single richest discarded signal.
- **Web search — Vertex AI Search** (proven; keep it): company `why_now` freshest trigger +
  best-effort `person_recent_signal` / `person_built`. A light **Haiku 4.5** pass normalizes raw
  results into the card fields.
- **Dedicated LinkedIn/X post scrapers: deferred to Phase 2.** General web search under-indexes
  recent personal posts (auth-gated, stale). v1 keeps person signals best-effort from Vertex. The
  person collector sits behind the SignalCard interface, so an **Apify actor** (Apify plumbing already
  exists in `lib/sources/_apify.py`) drops in later without touching the Strategist or Writer — added
  only if v1 shows person-hooks meaningfully lift quality and Vertex misses too many.

### 4.2 Placement
Assembled at **Stage 4 draft-time**, per capped worklist row — not Stage 3 — so we only web-search /
JD-distill the rows we actually draft, and Stage 3 stays "person + verified email" (Apollo).

---

## 5. Stage B — Strategist

- **Input:** SignalCard + the track's **entire** proof bank + ceilings (`career_profile.yaml`).
- **Output (structured JSON):** `OutreachPlan`.
- **Judgment** in a new markdown doc (working name `4-strategy.md`); **mechanics** in
  `lib/llm/strategist.py` — one structured call, prompt-cached system prefix.
- **Model:** `claude-sonnet-5`.

`OutreachPlan`:

| Field | Meaning |
|---|---|
| `angle` | `product_pain` \| `growth_signal` \| `person` — the worked-example hook to lead with (§2.1) |
| `problem_frame` | **specific signal → the pain it implies → a hedged, general consequence** for THIS company+role (1–2 sentences), grounded in card facts — a felt tension, not a description of what they build |
| `chosen_proof` | the one bullet (by id) that answers the frame |
| `chosen_artifact` | the one artifact (by id) whose project **is** `chosen_proof` |
| `bridge_line` | one sentence connecting `problem_frame` → `chosen_proof` |

**Grounding.** `chosen_proof` / `chosen_artifact` must exist in `career_profile.yaml`; `problem_frame`
must trace to card facts; never exceed ceilings; if person fields are empty, `angle` ≠ `person`. The
plan references them by a **stable identifier** — artifact by `name`, bullet by index or an added
short `slug` (`career_profile.yaml` bullets currently carry no id; whether to add a `slug` field or
reference by index is finalized in the implementation plan). Consequence clauses in `problem_frame`
are **general and hedged** ("usually" / "typically") — never an invented target-specific metric. Angle
draws on its signal: `product_pain` ← `product_friction` / `jd_mandate`; `growth_signal` ← `why_now`;
`person` ← `person_recent_signal` / `person_built` (and requires them non-empty).

**Routing as judgment, not rules.** The three §2.1 angles (product-pain / growth-signal / person)
become **decision criteria in the prompt** — the Strategist weighs all available signals and picks the
angle, robust to inputs that don't fit a fixed rule. No hardcoded routing.

---

## 6. Stage C — Writer

- **Input:** `OutreachPlan` + `4-note-framework.md` + ceilings.
- **Output:** `{ subject, body }` — **DRAFT ONLY**, the 4-move shape (signal→pain→consequence hook,
  connection, matched proof + one link, low-friction ask), one link (== the plan's `chosen_artifact`),
  one proof (== `chosen_proof`), one ask. The **subject is angle-matched** to the hook (§2.1) — honest,
  no clickbait, no impersonation.
- **Mechanics:** `lib/llm/draft.py` adapted to consume the `OutreachPlan` instead of the raw brief;
  `build_brief` retired.
- **Model:** `claude-sonnet-5` — the brief is pre-digested, so writing is now the easy part. (Opus 4.8
  remains a drop-in for the writer if voice quality ever demands it.)
- **Delivery:** each draft is written to `outputs/<track>/notes/<company>.md` **and pushed to Gmail as
  a draft** (never sent) in the account **`lizhenrong1718@gmail.com`**, via the existing draft-only
  layer (`lib/draft_client.py`, or the Gmail MCP `create_draft`). `to:` is the verified founder
  address; the human reviews the draft in that inbox and sends by hand. **No `send()` path exists in
  the module** (hard invariant).

---

## 7. Decisions & rationale

| Decision | Call | Why |
|---|---|---|
| Merge framing + selection | **Yes** | bidirectional coupling → coherence by construction; still inspectable via the structured `OutreachPlan` |
| Embeddings for proof selection | **No** | the bank is 8 items/track — no retrieval-at-scale problem; the LLM judge reads the whole bank, picks with reasoning, *and* writes the bridge, which cosine similarity can't |
| LangChain wrapper | **No** | this is a fixed, linear pipeline of two structured calls, not a dynamic tool-using agent loop (where LangChain earns its keep). The repo is deliberately thin (Anthropic SDK + argparse); `lib/llm/draft.py` already does the structured-call-with-prompt-caching pattern, and a framework would obscure the explicit `cache_control` on the frozen judgment prefixes. **Revisit only** if enrichment becomes a genuine dynamic tool-using agent — then **LangGraph** (matching the owner's LangGraph background), not classic LangChain. |
| Models | Strategist + Writer on **Sonnet 5**; enrich-normalize on **Haiku 4.5** | intelligence budget on the Strategist. At ~10/run total cost is pennies; the split is justified by **reliability + inspectability + consistency**, not cost (3× Sonnet is ~1.8× one same-size Opus per-token — the win is elsewhere) |
| Dedicated post scrapers | **Deferred** (Phase 2) | don't build brittle scraper infra before the pipeline is proven; person collector is swappable behind the SignalCard |

---

## 8. Data plumbing

- **Add `jd_text`** to the contacts contract (`WORKLIST_COLUMNS` / `ContactRecord` in `lib/draft.py`),
  populated at Stage 3 by carrying `signals-filtered.csv`'s `description` forward. Restores the
  richest discarded signal.
- **Persist the `OutreachPlan`** to `outputs/<track>/plans/<company>.json` — the review checkpoint
  before the Writer runs. Inspect the plan (angle, frame, chosen proof) before any prose.

---

## 9. Repo-principle mapping (judgment in markdown, mechanics in thin python)

- **Judgment:** `4-strategy.md` (framing + selection criteria + routing guidance),
  `4-note-framework.md` (note craft — **updated** with the three §2.1 worked examples as few-shot,
  angle-matched subjects, and the signal→pain→consequence hook), `career_profile.yaml` (ceilings).
- **Mechanics:** `lib/enrich/signalcard.py` (collectors + Haiku normalize), `lib/search.py` (Vertex
  client), `lib/llm/strategist.py` (Strategist call), `lib/llm/draft.py` (Writer, adapted),
  orchestration in `lib/draft.py::run_draft` (enrich → strategize → write → Gmail draft),
  `lib/draft_client.py` (Gmail draft-only push to `lizhenrong1718@gmail.com`; no `send()` path).

---

## 10. Guardrails (unchanged, non-negotiable)

DRAFT-ONLY until explicitly changed — drafts are pushed to `lizhenrong1718@gmail.com` as **drafts
only**, the module has no `send()` path; hard cap per run (default 10 new drafts per `CLAUDE.md`);
Tier-3/DQ never contacted; `.env` keys never printed; `career_profile.yaml` is the ceiling; no
impersonation, no attachments, one link; **never fabricate a person signal**.

---

## 11. Testing approach

Each stage is independently testable via the dependency injection the repo already uses (`run_draft`
takes an injectable `generate`; tests use fake LLMs):

- **SignalCard builder:** fixed contacts row + mocked web search → asserted card (sources present;
  empty person fields tolerated).
- **Strategist:** fixed SignalCard + injected fake LLM → asserted `OutreachPlan` (angle chosen;
  `chosen_proof` ∈ bank; `chosen_artifact` matches `chosen_proof`; `angle`≠`person` when person empty).
- **Writer:** fixed `OutreachPlan` → structural asserts (subject present + honest / non-clickbait;
  exactly one link == the plan's `chosen_artifact`; within ceilings; no attachment / impersonation
  markers; no send path).
- **Golden run** over the six known companies (HUD / Cooper / Resend / Serval / Campfire / Sixtyfour):
  each draft must hit one of the three §2.1 hook patterns (signal→pain→consequence, matched proof, one
  link, honest angle-matched subject) — reviewed against the last run, whose flat hooks are the
  anti-pattern.

TDD per task; `python3 -m pytest -q`.

---

## 12. Build order

1. **`jd_text` carry-forward** — Stage 3 populates it from `signals-filtered.csv`; extend the contacts
   contract. (Unblocks the richest signal with the least code.)
2. **SignalCard builder** (`lib/enrich/signalcard.py` + `lib/search.py` Vertex client) — assemble the
   card from a contacts row + JD + best-effort web search. Prove on the six known companies' rows.
3. **`4-strategy.md` + `lib/llm/strategist.py`** — the merged Strategist producing the `OutreachPlan`;
   persist plans to disk.
4. **Adapt `lib/llm/draft.py` + `lib/draft.py::run_draft`; rewrite `4-note-framework.md`** — Writer
   consumes the `OutreachPlan`; retire `build_brief`; switch Writer to Sonnet 5; rebuild the note
   framework around the three §2.1 examples (few-shot, angle-matched subjects, signal→pain→consequence
   hook, one link — never attach).
5. **Golden re-run** the six companies; compare hooks + bridges to the last run.
6. **Phase 2 (out of scope now):** Apify LinkedIn/X post scraper behind the person collector, iff
   person-hooks prove high-value and Vertex misses too many; technographics only for larger targets.

---

## 13. Open items (non-blocking)

- **Web-search client:** Vertex AI Search grounding directly (recommended, per prior success) vs. the
  agent's built-in web tools — finalize in the plan.
- **Doc numbering:** `4-strategy.md` (new) alongside `4-note-framework.md`, vs. renumbering the writer
  to `5-` — finalize in the plan; low stakes.
- **Person-signal freshness window** (≤60d) and how aggressively Vertex is queried per contact —
  tune against the first real run.
- **Gmail account / auth:** drafts must land in **`lizhenrong1718@gmail.com`** — confirm the draft
  layer (existing OAuth2 layer or Gmail MCP `create_draft`) is authenticated as that account. Note it
  differs from the `userEmail` on file (`lizhenrongmike@gmail.com`), so if the Gmail MCP is connected
  as a different account the drafts would land in the wrong inbox. Finalized in the plan.
