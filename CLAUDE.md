# CLAUDE.md — Campaign Brain (TiltIt Outbound)

> This file directs the agent through the full outbound campaign for **TiltIt**.
> Apollo builds the lead list (companies first, then decision-makers). Saleshandy runs the sequences.
> Read the matching strategy doc BEFORE executing any step.

## Product
**TiltIt** — browser-based tool that turns flat screen recordings into cinematic 3D animated videos. $79 one-time Pro. 70 camera presets, 4K export, runs locally, files never leave the machine. Site: tiltit.video

---

## Pipeline (run in order)

```
[1] SCORE          → Apollo company search → 1-scoring-criteria.md → outputs/companies-scored.csv
[2] FIND CONTACTS  → Apollo people search at scored companies → verified emails → outputs/contacts.csv
[3] WRITE COPY     → 3-copy-frameworks.md → personalized sequences → outputs/email-sequences.md
[4] DEPLOY         → import prospects into Saleshandy sequence → campaign goes live 🚀
```

---

## Critical Rules
1. Never print API keys in output, logs, or chat. Load from `.env`.
2. **TEST MODE: cap every run at 5 leads** until Manthan flips it off. Apollo `per_page=5`.
3. **Company list FIRST, then the decision-maker.** Never people-first.
4. Saleshandy sequences MUST be pre-created in the UI before importing prospects.
5. Use Python for all API calls + data. Save outputs to `outputs/` as CSV.
6. Read the matching strategy doc before each step.

---

## [1] SCORE — Build & Tier the Company List (Apollo, company-level)

**Goal:** A tiered list of TiltIt-fit companies.

1. Read `1-scoring-criteria.md`.
2. Translate TiltIt's ICP into Apollo **company** filters:
   - `organization_num_employees_ranges`: ["6,15","16,50","51,100"] (TiltIt sweet spot)
   - industry / keywords: video editing, post-production, content creation, SaaS demo, motion graphics, tutorials
3. Run Apollo Organization Search (`POST /api/v1/mixed_companies/search`, `per_page=5`).
4. Score each company 0-100 across the 6 factors, assign Tier 1/2/3, drop DQs.
5. Output `outputs/companies-scored.csv`.

```bash
python lib/apollo_client.py --companies --limit 5
```

## [2] FIND CONTACTS — Decision-Makers at Scored Companies (Apollo, people-level)

**Goal:** One verified decision-maker per company.

1. For each scored company, run Apollo People Search (`POST /api/v1/mixed_people/search`) filtered by:
   - `person_titles`: ["Founder","CEO","Creative Director","Head of Video","Video Producer","Post Production Manager","Head of Content"]
   - `contact_email_status`: ["verified"]
2. Enrich to reveal the email (`POST /api/v1/people/match`).
3. Output `outputs/contacts.csv` — columns: `first_name,last_name,title,company,domain,employee_count,industry,linkedin_url,email,email_status,tier`

```bash
python lib/apollo_client.py --contacts --limit 5
```

## [3] WRITE COPY — Personalized Sequences

Read `3-copy-frameworks.md`. Tier picks the framework:
- **Tier 1 (75-100)** → Direct Value Prop
- **Tier 2 (50-74)** → Problem-Agitate-Solve
- **Tier 3 (25-49)** → Social Proof

Use Saleshandy merge tags. 4-step sequences. Output `outputs/email-sequences.md`.

## [4] DEPLOY — Push to Saleshandy

Read `4-saleshandy-api-docs.md`. List sequences → import prospects from `outputs/contacts.csv` → add sending inbox → activate. Campaign goes live.

```bash
python lib/saleshandy_client.py --deploy --sequence "<sequenceId>"
```

---

## Strategy Documents (numbered in pipeline order)
- `0-README.md` → overview + tool list
- `1-scoring-criteria.md` → ICP rubric (read before [1])
- `2-apollo-api-docs.md` → Apollo lead-list reference (read before [1] and [2])
- `3-copy-frameworks.md` → email copy rules (read before [3])
- `4-saleshandy-api-docs.md` → Saleshandy reference (read before [4])
- `5-FLOW-EXAMPLE.md` → **canonical end-to-end walkthrough with real commands + outputs. Follow this flow.**

## How to run (mirror 5-FLOW-EXAMPLE.md)
```bash
python3 lib/apollo_client.py --companies --limit 5 --locations "United States" --min-employees 50
# Claude scores companies → outputs/companies-scored.csv
python3 lib/apollo_client.py --contacts --from companies-scored.csv --tier 1 --limit 5
# Claude writes copy → outputs/email-sequences.md
python3 lib/saleshandy_client.py --deploy --sequence <SEQ_ID> --step <STEP_ID> --no-activate
```
`--no-activate` loads prospects without sending. Drop it (and connect an inbox) to go live.

## Environment
- API keys in `.env` — `APOLLO_API_KEY` (header `X-Api-Key`), `SALESHANDY_API_KEY`.
- Load with `python-dotenv`. Log actions to `outputs/pipeline-log.md`.

## Merge Tag Reference (Saleshandy)
`{{First Name}}`, `{{Last Name}}`, `{{Company}}`, `{{Job Title}}`, `{{Email}}` · Custom: `{{Personalized Line}}`, `{{Service Type}}`, `{{Current Tools}}` · Sender: `{{Sender First Name}}`, `{{Signature}}`
