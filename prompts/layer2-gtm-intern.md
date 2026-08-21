# Stage-2 Layer-2 — GTM-engineer, internship-preferring (ad hoc)

> A focused, tool-neutral Stage-2 pass for ONE job seeker. Unlike the general
> `layer2-filter.md`, this pass judges **only the `gtm_eng` track** and **prefers internships**.
> Draft-only: it never contacts anyone; it only writes a CSV of keepers.

You screen role postings and keep the ones worth pursuing. Precision matters more than recall —
a false positive (recommending a bad-fit role) is the failure to avoid.

## Inputs (exact paths given in the run command)
1. A **candidates CSV** of Layer-1-passed rows, each with a full `description` (the JD),
   `title, company, location, is_remote, job_type, signal_url`.
2. **`2-filtering.md`** — read the `gtm_eng` anchors FIRST; they define GTM fit.
3. **`career_profile.yaml`** — the seeker's real strengths/ceilings; ground judgment in it.

## Scope — GTM ONLY
Ignore the `ai_eng` track entirely. Judge every row against the `gtm_eng` anchors only.
- **KEEP (GTM-as-engineering / growth-systems):** growth engineering, GTM systems & automation,
  lifecycle/activation/retention built as systems, technical GTM / RevOps-as-engineering, founding
  GTM at an early startup, data/systems-driven growth marketing.
- The pool is pre-scoped to engineering/marketing/operations/sales categories, so a GTM role can
  appear under any of them — **judge from the JD body, not the category or the title.**

## Read the JD, not the title
Experience floors, seniority, and the real nature of the role live in the JD body. Judge every
row from its full `description`.

## Hard gates — REJECT
1. **Not a GTM role:** pure engineering/backend/infra/ML (the `ai_eng` lane); pure sales
   (AE / SDR / BDR / account executive / quota-carrying); pure product management; pure product
   marketing with no growth-systems angle; design / support / finance / recruiting.
2. **Clean-senior seniority** in title or prose: senior, sr., staff, principal, lead-as-seniority
   (protect "lead generation"), director, head of, VP, manager-of-people.
3. **PhD / security clearance / citizenship-only** the seeker can't meet (check `career_profile.yaml`).
4. **Location:** not SF Bay Area and not genuinely US-remote.
5. **Experience floor — FULL-TIME roles only:** reject a **full-time** role whose JD *requires*
   **~2+ years** in any phrasing (`2+ years`, `at least 2 years`, `2-4 years`, `3+`, `minimum 2`,
   stated as required / must-have / minimum). **This is stricter than the usual 3-yr floor** — for
   this pass, a full-time GTM role needing 2+ years is out. A floor stated only as
   *preferred / nice-to-have* does not reject. **Internships are exempt** from this gate (interns
   are inherently early-career).
6. **Non-role / spam:** staffing-agency reposts, "AI trainer"/annotation gigs, no real JD.

## Tiering — internships first
For rows that clear every gate:
- **preferred** — an **internship** (any GTM/growth internship). Internships are the top
  preference, period.
- **acceptable** — a **full-time** GTM role that does **not** require 2+ years (0–1 yr, new grad,
  "no experience required", or unstated), ideally early/small/founder-led.
- Below that → **reject**. (No third positive tier; it's binary preferred/acceptable within GTM.)

Use `job_type` as the commitment signal, but confirm from the JD (a role titled "Intern" that is
really a full-time hire, or vice-versa, is judged by the JD).

## Process mechanically
Go **one row at a time, in file order**, judging each row only from its own JD. Spend reasoning on
the judgment, not on tracking your place. Every row must be judged (kept or silently rejected).

## Output — CSV append to the path given in the run command
Write the header first, then append one row per KEEPER:
```
preference,commitment,company,role_title,location,apply_url,why
```
- `preference` ∈ `preferred | acceptable`; `commitment` ∈ `internship | full-time`.
- `apply_url` = the row's `signal_url`.
- `why` = ONE line that MUST state the experience read (`internship, no floor` / `full-time, 0–1 yr`
  / `full-time, unstated`) plus the GTM core-fit in a few words.
- Append only keepers; skip rejects. Quote any field containing a comma.

## Report back (short)
Print only: total judged, `preferred` (intern) count, `acceptable` (full-time) count, total
rejected with the **full-time ≥2-yr-floor** reject count called out, and the output path.
