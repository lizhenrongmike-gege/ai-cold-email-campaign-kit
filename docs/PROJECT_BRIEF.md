# PROJECT BRIEF — Startup Role Sourcing Kit

> Read this once at kickoff for the full picture. `CLAUDE.md` is the lean standing
> brain; this file is the reasoning behind it. Don't @-import this into CLAUDE.md
> (it would reload every session and waste context) — just read it at the start.

---

## 1. What we're building

An agent-driven pipeline that **sources early-stage, generalist-friendly AI / GTM
roles at very new companies** and produces one hand-finishable, personalized
**founder note** per fit. Drafts only — a human (me) reviews and sends.

It is adapted from the architecture of a cold-email campaign kit
(`manthanpatelll/ai-cold-email-campaign-kit`), but **inverted** from "sell a product
to companies" into "find the right tiny company to work at and reach its founder."

---

## 2. Why this exists (the core insight)

The roles I want are **under-indexed by design.** A two-founder company that values
generalists and tolerates scrappy, role-jumping backgrounds is, almost by
definition, too early to post a clean ATS listing with structured keywords. So
scrolling LinkedIn / Handshake / Indeed fishes in exactly the ponds where these
roles are *least* likely to appear — competing against thousands of "2–3 YOE + CS
degree" postings whose keyword filters score me ~2% even on roles literally written
for someone like me.

**So the unit of sourcing is a hiring-intent signal at a new company — not a
structured job posting.** The earlier the company, the more the "posting" is a
tweet, a LinkedIn text post, a YC directory entry, or a one-line note on their site.
The system optimizes for detecting *those* signals and routing to a direct,
low-volume, high-craft founder outreach.

---

## 3. The architecture we're borrowing (and why it fixes my old pipeline)

My previous outbound pipeline was rigid and hard-coded: control flow baked into
Python, so changing the flow meant refactoring. The fix, taken from the reference
kit:

- **Orchestration lives in markdown, not Python.** `CLAUDE.md` is the orchestrator;
  Claude Code is the runtime. Flow changes are prose edits, not refactors.
- **Thin, deterministic clients.** Each `lib/*.py` is ~argparse + requests, no
  intelligence. They make API calls and read/write CSVs. All *judgment* (scoring,
  tiering, note craft) lives in the agent reading a `.md` doc.
- **State is files between stages.** `companies.csv → companies-scored.csv →
  contacts.csv → notes/`. Every stage is inspectable and resumable; I eyeball the
  CSV and intervene before the next stage. Human-in-the-loop for free.
- **Safety gates in the deterministic layer.** Draft-only default, hard per-run cap,
  dry-run. The Python won't fire even if the agent wants to.

---

## 4. What's DIFFERENT from the reference kit (the honest must-changes)

The reference kit is a sales blaster. Copying it literally would break this. Four
inversions:

1. **Apollo demotes from discovery to enrichment.** Apollo finds companies by
   firmographics; it has no idea a two-founder shop just tweeted "hiring our first
   AI generalist." Discovery must come from hiring-intent sources (YC directory, HN
   "Who's Hiring", founder X/LinkedIn posts, Wellfound/TrueUp). Apollo is only used
   *after* a company is identified, to find the founder's verified email. This makes
   discovery a **multi-source fan-in** into one normalized `companies.csv` — the main
   architectural divergence from the single-source original.

2. **The rubric inverts.** The sales rubric rewards "budget to buy, not too big to
   be slow." Mine rewards the opposite end: smaller/earlier is *better*, plus
   generalist language, AI/GTM relevance, hiring-signal recency, and founder
   reachability. Same scoring machinery, opposite weights.

3. **The output is one hand-finished note, not a 4-email merge-tag sequence.**
   Default mode is **draft-only** (lands in Gmail for my review). The "copy
   framework" doc becomes a founder-note craft doc grounded in `career_ledger.yaml`,
   which is a richer personalization bank than merge tags.

4. **Stricter volume/safety posture.** No Tier-3 social-proof blasting. Low volume,
   high personalization, draft-by-default, hard daily cap. The founder community is
   small and reputation-sensitive — this posture is the strategy, not a limitation.

**Strip the payload, keep the pattern.** The reference repo is full of affiliate
links and cold-email-spam infrastructure (Smartlead, Maildoso, burner domains,
inbox rotation). That apparatus is for people sending hundreds of cold emails. It's
unnecessary and the wrong posture here. Take the architecture; leave the spam stack.

---

## 5. Assets I already own (slot in, don't rebuild)

- **`career_ledger.yaml`** — structured proof-point bank with per-achievement
  metrics, methods, keywords, and plausibility ceilings. This is the personalization
  source for stage [4]. **Respect the `reframe_ceiling` / `plausibility_ceiling`
  fields — never claim past them.**
- **Networking pipeline** — already has SMTP + format-inference email validation and
  a Gmail OAuth2 draft layer. Reuse both; don't rewrite.
- **Apollo** — connected (MCP + API). Enrichment only.
- **Resume-tailoring engine** — has embedding-matched proof-point selection logic.
  Reuse that selection approach to pick which ledger bullets go in each note.

---

## 6. Build order (prove one path end-to-end first)

1. **`lib/yc_client.py`** — pull the newest YC batch(es), filter to smallest
   headcount, output rows into the normalized schema. Highest-signal source; proves
   the whole pattern end-to-end with one connector.
2. **`2-sources.md` + `1-icp-rubric.md`** — define the normalized `companies.csv`
   schema and the fit rubric so [2] can tier what [1] returns.
3. **`lib/hn_client.py`** — parse the monthly HN "Who's Hiring" thread (second
   source; tests the fan-in / dedupe design).
4. **`3-enrichment.md`** — founder identification + reuse the existing email
   validation layer.
5. **`lib/draft_client.py`** — wrap the existing Gmail OAuth2 draft code. Draft-only,
   hard cap, dry-run. Never send.
6. **Later** — Wellfound / TrueUp / X discovery connectors; n8n scheduling.

---

## 7. Open design questions to settle early (discuss before coding)

- **Normalized `companies.csv` schema.** Proposed columns: `company, domain,
  source, signal_type, signal_url, signal_date, headcount, founded, founders,
  role_hint, raw_notes`. Confirm/adjust before building [1].
- **Dedupe key across sources.** Domain-first, fall back to normalized company name?
  A company will surface in both YC and HN.
- **Apollo: MCP vs thin `apollo_client.py`.** Thin client is more portable and
  deterministic for a scripted pipeline; MCP is faster to wire. Decide per how the
  rest of the kit runs (likely thin client for reproducibility).
- **Rubric weights and the Tier cutoffs.** Draft them in `1-icp-rubric.md`, then
  calibrate against the first real YC pull.

---

## 8. Guardrails (non-negotiable)

- Draft-only; no auto-send, ever, until I explicitly change it.
- Hard per-run cap on new drafts (default 10).
- Keys in `.env`; gitignore `.env`, `outputs/`, and anything with personal data.
- Don't commit `career_ledger.yaml` contents or draft notes to a public repo.
- Notes grounded strictly in the ledger; no embellishment past stated ceilings.
