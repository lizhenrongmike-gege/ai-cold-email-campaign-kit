# 3 — Enrichment (Stage [3])

For each Layer-2 survivor we intend to draft, resolve the **right person to contact** + a
**verified email**, and assemble a free **company-context** block. Output:
`outputs/contacts.csv` — the exact schema Stage 4 consumes. **Apollo is enrichment, never
discovery**: the companies are already chosen upstream; Apollo only finds the *person* + *email*.
Nothing sends. Read this before running Stage 3 (agent or human).

## Access — Apollo via the direct-HTTP thin client (`lib/apollo_client.py`)
- Stage 3 runs through **`lib/apollo_client.py`** (direct HTTP, `APOLLO_API_KEY` from `.env`, never
  printed). The old in-session **MCP** path was the prove-it phase; the client is the standing
  mechanism — headless, reproducible, and Apollo's JSON never enters the agent's context.
- **Paid API plan required** (the free plan returns `API_INACCESSIBLE` on the direct API).
- Run it **dry (free) first** to review WHO it picks, then `--reveal` to spend credits:
  - `python3 -m lib.apollo_client --worklist outputs/<src>/roles-<date>.xlsx --out-dir outputs/<src> --cap 10`
  - add `--reveal` only once the picks look right (1 credit per kept row).

## Who to contact — size × function routing (the core judgment)

**0. If the row already carries a point of contact, USE IT — don't research from zero.** Rows now
arrive from sourcing with the contact attached: LinkedIn rows carry the recruiter/job-poster
(`contact_role=recruiter`) and YC rows carry the founder (`contact_role=founder`), each with
`contact_name` + `contact_linkedin`. **When those are present, that person IS your target:** map
`contact_name`→`first_name`/`last_name`, `contact_linkedin`→`person_linkedin`, set `is_founder`
from `contact_role`, and **skip steps 1–2 entirely**. Go straight to the Apollo **email reveal**
for that named person (match on their name + LinkedIn at the company). Only fall back to the
size×function routing below when **no** contact is attached.

The founder is the right target only for the *smallest* companies. Past that, target the **hiring
owner of the role's function**, not the CEO. Decide in this order:

1. **Read the JD first — it is the strongest signal.** JDs often name the reporting line ("report
   to the Head of Engineering", "work directly with the founders", "partner with our VP of Growth").
   That named person/role *is* the target. The JD is already in the candidate/roles files.
2. **Route by size × function:**

   | Company size | Target person |
   |---|---|
   | ≤ ~15–20, or role title contains "Founding" | **Founder / CEO** (technical co-founder / **CTO** for an eng role) |
   | ~20–100 | The **function's hiring owner** — `ai_eng` → Head of Eng / VP Eng / CTO / Eng Manager; `gtm_eng` → Head of Growth / VP GTM / Head of Marketing; a **technical recruiter / talent lead** if they run recruiting |
   | 100+ | Functional director (+ a recruiter gatekeeper) — rare; Layer 2 usually rejects these |

   - **Function comes from the track:** `ai_eng` → engineering dept; `gtm_eng` → growth / marketing / sales dept.
3. **When unsure, prefer the direct function head over the founder**, and a hiring-manager title over an IC.

## How the client executes this (mechanics)
1. **Named contact present** (YC founder / LinkedIn recruiter / first `people` founder) → that person
   IS the target; reveal by name + domain. No search.
2. **No contact** → resolve the org (domain-match; slug-stem for Ashby; **ambiguous → skip**),
   free-enrich headcount, route by the table above, and filter the free people-search by the role's
   **function** (from `track`; a tiny Haiku router reads the JD to catch a named reporting line or a
   straddle-title). Rank by function-fit, pick one, reveal once.
3. **Skip, never guess:** an ambiguous org or an `Unavailable` email drops the row for manual handling
   — a wrong contact is a dead email.

## Finding + revealing them (Apollo mechanics)
1. **Search (free):** `apollo_mixed_people_api_search` scoped to the company
   (`q_organization_domains_list` = the domain, or `organization` name + `q_keywords`), filtered by
   `person_seniorities` and/or `person_titles` matching the routing (e.g. eng role at a ~50-person
   co → seniorities `[c_suite, vp, head, director, manager]`). Last names return masked — expected;
   the reveal unmasks. `has_email: true` means a reveal will yield an email.
2. **Pick ONE.** Rank results by fit to the routing rule (function head > CEO unless tiny;
   hiring-manager title > IC). One target per company.
3. **Reveal (1 credit):** `apollo_people_match` on that person's Apollo `id`
   (`reveal_personal_emails: true` only if a personal email is acceptable). **Say the tool's
   mandatory 1-credit confirmation and get the user's OK before revealing.** Prefer
   `email_status = Verified`; keep `Likely` only if no Verified exists; skip `Unavailable`.

## When to reveal — credit-thrift gate
- Reveal **only** for roles we will actually draft (`fit_label` = strong/possible). **Never** for
  edge or rejected rows.
- **One reveal per company.** Total reveals ≈ drafts; bounded by the draft cap.
- **Coverage fallback:** Apollo covers small-but-established startups but **misses the very tiniest**
  (< ~5 people). No person / no verified email → **skip or hand off for a manual web-app reveal**;
  never draft a contactless row.

## Company context (free — no credit, no crawl)
Build the note's hook material from what we already have: the **JD `description`** (from the
candidate/roles files), company data (team_size, batch, funding from the Apollo org), and — only if
thin — **1–2 targeted web fetches** (homepage + latest post), never a full crawl. Fill:
`what_they_build, recent_hook, hook_source_url, team_size, batch, latest_funding, last_raised_at`.

## Output — `outputs/contacts.csv` (== Stage-4 worklist contract)
Exactly the 23 columns Stage 4 loads (`lib/draft.py:WORKLIST_COLUMNS`):
- *signal:* `company, domain, role_title, apply_url, track, fit_label, dedupe_key`
- *company context:* `what_they_build, team_size, batch, recent_hook, hook_source_url, latest_funding, last_raised_at`
- *person (Apollo):* `first_name, last_name, person_title, is_founder, email, email_status, email_catchall, person_linkedin, apollo_contact_id`

`person_title` and `is_founder` flow into the Stage-4 brief so the note is framed for *this* contact
(founder vs function-head vs recruiter). See `4-note-framework.md`.

## Guardrails
Enrichment-only (never Apollo discovery), never send, one verified email per drafted role, confirm
before every credit spend, `career_profile.yaml` stays the ceiling downstream.
