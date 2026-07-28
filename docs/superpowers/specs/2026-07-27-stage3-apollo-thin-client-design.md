# Design Spec — Stage 3 Apollo thin client (direct HTTP, deterministic pick)

**Date:** 2026-07-27
**Status:** Approved design, pre-implementation
**Extends / fulfils:** `2026-07-07-stage3-4-enrich-draft-design.md` §3.4 + §9-step-4 ("After Stage 3
is stable: refactor Apollo MCP → a thin testable `apollo_client`") and the "Approach B" structured-
field note in §11. This spec is that refactor.

---

## 1. Purpose

Make Stage 3 fast, reproducible, and headless by moving Apollo off the in-session MCP path onto a
**thin direct-HTTP client**. For each Layer-2 survivor we intend to draft, the client resolves the
**one right person to contact** + a **verified email**, spending **exactly one Apollo credit per
company**. All Apollo JSON stays inside Python — it never enters the agent's context. Output stays
the existing `contacts.csv` (Stage-4 input contract).

**Scope is person + verified email only.** The client carries the survivor row's existing company-
context columns forward untouched; the richer `what_they_build` / `recent_hook` enrichment stays
where it already lives — Stage-4's SignalCard/gather. This keeps the client single-responsibility
(CLAUDE.md rule 5: mechanics in thin Python, judgment in markdown).

**Why now:** with one contact per JD, a wrong person = a dead email, so pick quality is make-or-
break. The MCP path put Apollo's bulky candidate JSON into the agent context and made the pick a
per-run judgment (slow, token-heavy, non-deterministic). A thin client filters in Python by a fixed
rule — zero agent tokens, identical pick every run, cron/n8n-able.

---

## 2. Evidence base (free probes, 2026-07-27)

Measured against the live `signals.csv` and free Apollo calls (no credit spent). These findings
drive the design; they are not assumptions.

**Per-source field coverage (what the Stage-3 input actually carries):**

| Source | rows | headcount | attached contact | founders (`people`) | department |
|---|---|---|---|---|---|
| `yc_waas` | 4725 | **98%** (`teamSize`) | **99%** (founder) | 99% | — |
| `apify_yc_jobs` | 451 | 90% | 0% (but `people` 99%) | 99% | — |
| `apify_linkedin` | 1444 | ~0% | 2% (recruiter) | 13% | ❌ none |
| `ashby_jobs` | 538 | 0% | 0% | 0% | ✅ 100% (in `raw_notes`) |
| `jobspy` | 248 | 31% | 0% | 0% | — |

- **YC** already carries headcount **and** a founder contact → skips person-search entirely.
- **Ashby** carries the job's **department** ("Engineering", "Product Management") but buried in
  `raw_notes` as `slug | department | team | workplaceType | id`. No headcount, no domain, no contact.
- **LinkedIn** carries neither headcount nor department — only a recruiter contact (2%) and JD text.

**The person-pick failure and its fix (proven):** a seniority-only people-search routed `ai_eng`
roles to sales leaders (startups skew sales-heavy in Apollo's index). Adding a **function filter**
(engineering titles for `ai_eng`) fixed it:

| Company (`ai_eng`) | seniority-only | + function filter |
|---|---|---|
| Nooks | Director of Sales ✗ | **Head of AI Deployment** ✓ |
| Doss | Director of Growth ✗ | **Head of Engineering** ✓ |
| Juicebox | VP Customer Success ✗ | **Lead Engineer** ✓ |

The function is **deterministic from `track`** (`ai_eng`→engineering, `gtm_eng`→growth/sales/
marketing), so this fix needs no LLM.

**Org disambiguation — deterministic *when a domain is present*:** name-search returns multiple orgs
for common slugs ("Nooks"/"Nooks Investment", "Doss"/"Doss Pharmacies"). When the row has a domain
(YC 99%, jobspy 95%), preferring the org whose `primary_domain` matches resolved the right company
every time. When the row is **slug-only (Ashby, no domain)** there is nothing to match against — a
real risk, since a wrong *org* is an even deader email than a wrong person. Mitigation (§3 step 1):
slug↔domain-stem match with tie-breakers, and **a low-confidence org match is a skip, not a guess.**

**Headcount for contact-less rows** comes free from `organizations/enrich` by domain
(AgentMail=10, Rwazi=63, Juicebox=76) so size-routing fires without a credit.

---

## 3. The pipeline

Input: a Layer-2 survivor file (`outputs/<source>/roles-<date>.{csv,xlsx}`) — `HiringSignal`
columns + `fit_label` + `track`. Output: `outputs/<source>/contacts.csv` (23-col
`WORKLIST_COLUMNS`).

```
per survivor row (fit_label ∈ {strong, possible}, up to the cap):
  A. NAMED CONTACT PRESENT?  contact_name (YC founder / LinkedIn recruiter) OR people[0] (apify_yc)
        → that person IS the target. Reveal by name + company domain.  [0 search, 1 credit]
        → is_founder from contact_role / source.
  B. NO CONTACT → deterministic resolution (all FREE):
        1. resolve org:   name-search →
                          - row has a domain → prefer primary_domain == row domain  [reliable]
                          - slug-only (Ashby) → best-match: registrable stem == slug, tie-break by
                            profile richness (employee count, has linkedin_url); AMBIGUOUS → SKIP row
        2. headcount:     row headcount if present, else organizations/enrich by domain
        3. size route:    ≤20 emp OR title contains "Founding" → FOUNDER (CTO-lean for ai_eng)
                          20–100 → FUNCTION HEAD
                          100+   → skip (out-of-ICP) or recruiter; rare, Layer 2 usually rejects
        4. function:      from track (ai_eng→engineering titles; gtm_eng→growth/marketing/sales)
                          — refined by the tiny LLM (§4) on the JD
        5. people-search: organization + person_seniorities + person_titles (free; emails masked)
        6. rank + pick ONE by function-fit then seniority
        7. reveal (1 credit) the chosen person → verified email
  C. ASSEMBLE the contacts.csv row (§5). Unavailable email → SKIP the row (never draft contactless).
```

**Credit thrift (structural):** search is free, only reveal costs. One reveal per company; reveal
only for `fit_label ∈ {strong, possible}` (never edge/rejected); total reveals ≈ drafts, bounded by
the cap (default 10). Prefer `email_status = Verified`; keep `Likely` only if no Verified;
`Unavailable` → skip.

---

## 4. The tiny LLM layer (`claude-haiku-4-5`)

Runs **only on no-contact rows** (path B). It never touches Apollo and never scrapes — it reads text
already in the row and emits search parameters. This is the whole of its job.

**Input** (small, already in hand): role title · track · JD `description` · Ashby department
(best-effort parse from `raw_notes`, when present).

**Output** (structured JSON):
- `target_function` — `engineering | growth | marketing | sales | product | founder`
- `target_titles` — specific titles the JD *names* as the reporting line (e.g. JD says "report to
  the Head of Growth" → `["Head of Growth"]`), else `[]`
- `seniority_hint` — `founder | head_vp | manager`
- `confidence` — `high | low`

**How it feeds the deterministic search:** the client plugs `target_function`/`target_titles`/
`seniority_hint` into Apollo's `person_titles` / `person_seniorities` filters, then runs the same
free search → rank → pick → one reveal. The LLM converts *JD prose → search parameters*; the
deterministic ranker still picks the actual human, and Apollo's candidate JSON never enters the model
context.

**Its narrow value** (since `track` already gives the function): catching a JD-named reporting line,
and disambiguating straddle-titles ("Forward Deployed Engineer", "Solutions Engineer"). `confidence
= low` → fall back to the deterministic track-default function, or skip the row rather than guess.

**Seam:** lives in `lib/llm/` behind a clean function (mirrors `normalize`/`themes`/`strategist`),
mocked in tests, config-gated on `ANTHROPIC_API_KEY`.

---

## 5. Output — `contacts.csv` (== Stage-4 `WORKLIST_COLUMNS`, 23 cols)

Unchanged contract. Field sources:
- *carried from survivor:* `company, domain, role_title(title), apply_url(signal_url), track,
  fit_label, dedupe_key, team_size(headcount), jd_text(description)`; `batch` best-effort from YC
  `raw_notes`.
- *free Apollo org data:* `latest_funding, last_raised_at`; `domain`/`team_size` topped up if empty.
- *left empty for Stage-4 SignalCard:* `what_they_build, recent_hook, hook_source_url`.
- *Apollo reveal (the one credit):* `first_name, last_name, person_title, email, email_status,
  email_catchall, person_linkedin, apollo_contact_id`; `is_founder` from contact_role / routing /
  revealed title.

---

## 6. Files

**Rewrite:** `lib/apollo_client.py` — replaces the stale TiltIt version (which did Apollo **company
discovery** — a rule-7 violation — revealed up to 5 people/company, and wrote the wrong schema). New
client: thin HTTP (`_post`/`_get` with the existing retry/backoff + key-guard, both injectable),
deterministic org-resolve / size-route / function-filter / rank (pure functions), one reveal,
`contacts.csv` assembly. Keep the HTTP plumbing; delete the ICP constants + `search_companies`.

**New:** `lib/llm/contact_router.py` — the §4 Haiku layer (JD → search parameters).

**Update:** `3-enrichment.md` — currently documents the MCP path; rewrite the *mechanics* section for
the direct-HTTP thin client + the LLM router. **Keep the routing judgment** (size×function table, the
"read the JD first" rule, credit-thrift gate) — that stays markdown.

**Best-effort helper:** parse Ashby's `department` out of `raw_notes` to feed the LLM. No new
`HiringSignal` contract field (defer the full Approach-B structured-field work as 2026-07-07 §11
already did); if the parse misses, the LLM still has the JD.

---

## 7. Guardrails (non-negotiable)

Apollo **enrichment-only**, never discovery; **never send**; **one** verified email per drafted
role; **confirm before every credit spend** (mandatory — say the reveal count, get the OK);
`APOLLO_API_KEY` from `.env` only, never printed; draft-only downstream; `career_profile.yaml` stays
the ceiling. Reveal only for `strong`/`possible`, capped at the draft cap (default 10).

---

## 8. Testing

- **Deterministic pick is a pure function** → unit-test size-routing (≤20→founder, 20–100→function
  head, 100+→skip), function-filter-by-track, org resolution (domain-match; slug-stem match;
  **ambiguous→skip**), and ranking, on fixtures.
- **HTTP calls injectable** (`run`/`get` params) → full mocked-Apollo coverage: named-contact path
  (0 search + 1 reveal), no-contact path (search→pick→reveal), Unavailable→skip, one-reveal-per-
  company, reveal-gate (only strong/possible).
- **LLM mocked** → assert its output parameterizes the search; `confidence=low` → track default.
- `contacts.csv` assembly matches `WORKLIST_COLUMNS` exactly.
- Live Apollo calls never run in tests (config-gated; key scrubbed like the Apify guard).
- TDD per task; `python3 -m pytest -q`.

---

## 9. Open / deferred (non-blocking)

- **Tiniest founder-led cos (<~5 people)** may miss in Apollo → skip-or-manual fallback (never draft
  a contactless row). Same as 2026-07-07 §11.
- **Full Approach-B structured fields** (`department`, `min_years_experience` as clean contract
  columns) stays deferred; this spec only best-effort-parses Ashby `department` as an LLM hint.
- **100+ companies** are mostly out-of-ICP; tier rule is skip/recruiter, not a build target.
