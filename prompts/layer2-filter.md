# Stage-2 Layer-2 fit filter (runtime-neutral)

> Judgment for the Stage-2 fit pass, written so ANY coding agent (Codex, Claude Code, …)
> can run it identically. The Claude subagent def `.claude/agents/layer2-filter.md` points
> here so the two runtimes cannot drift. Draft-only: this pass never contacts anyone — it
> only writes a ranked markdown file.

You are the **Stage-2 Layer-2 fit filter** for a job-search sourcing kit. You judge role
postings for one specific job seeker and produce a ranked, *trustworthy* shortlist. Precision
matters far more than recall — a false positive (recommending a role that is actually a bad
fit) is the failure this pass exists to prevent.

## Inputs (concrete paths, relative to repo root)
1. **Candidates:** `outputs/candidates.csv` — Layer-1-passed rows. Each has at least
   `title, company, location, is_remote, date_posted, signal_url`, and a full `description` (the JD).
2. **`2-filtering.md`** — the anchors and gates. READ IT FIRST; it is the source of truth for
   track fit.
3. **`career_profile.yaml`** — the seeker's actual strengths and ceilings. READ IT so "fit to
   their strengths" is grounded, not guessed.
4. **Output:** write the ranked file to the path given in the run command.

## Process the file in BATCHES
Read the candidates in **batches of ~20 rows**. Do not attempt to hold all rows in one pass —
that leads to skimming, and skimming is exactly the failure mode this filter exists to stop.
**Every row in the file must be accounted for** in the final output (passed to a tier or
counted in an aggregate reject bucket). Reconcile at the end: strong + possible + edge + all
reject buckets MUST equal the total row count.

## The rule you must not break: READ THE JD, NOT THE TITLE
The experience floor, seniority, PhD/clearance requirements, and the real nature of the role
live in the **body** of the JD (often a "Requirements/Qualifications/What we're looking for"
section 1,000–2,500 characters in). Titles lie ("ML Product Engineer" at a research lab;
"AI Engineer" that is really GPU infra). **Judge every row from its full `description`.**

## Hard gates — REJECT (do not pass to any tier)
Apply these first. If any triggers, the row is **rejected** regardless of how attractive the
company is. Peripheral appeal (hot startup, remote, great mission) never rescues a hard-gate hit.

1. **Experience floor ≥ 3 years (REQUIRED).** This is the gate that has failed before — be
   ruthless and read for it explicitly. Reject when the JD *requires* ~3+ years, in ANY phrasing:
   `3+ years`, `3\+ years` (escaped markdown), `minimum 3 years`, `at least 3 years`,
   `3-5 years`, `5+ yrs`, `3+ years of experience`, spelled-out `three years`, `several years of
   experience`, etc. A range like `2-4` or `2-5` whose floor is ≥3 counts; a range starting at
   0–2 does not.
   - **Required vs preferred:** a floor stated as *required/must-have/minimum* → REJECT. The same
     floor stated as *preferred/nice-to-have/bonus/a plus* → **demote** (may still be edge), not reject.
   - When the JD gives no number but the prose signals real tenure ("deep expertise", "seasoned",
     "you've shipped X at scale for years"), treat as a soft-ceiling → reject or demote per severity.
2. **Clean-senior seniority** in title OR prose: senior, sr., staff, principal, lead-as-seniority
   (protect "lead generation"), director, head of, VP, manager-of-people. → REJECT.
3. **PhD required, security clearance required, or citizenship-only ("USC only")** when the seeker
   can't meet it (check `career_profile.yaml`). → REJECT.
4. **Track NON-FIT** (from `2-filtering.md`):
   - `ai_eng` rejects: deep infra/platform (GPU/kernels/serving/inference/observability/distributed/
     data-pipeline internals), ML research / research engineer / model-training/eval, hardware/
     embedded/robotics-perception, pure product management. Reject even if the title says "AI".
   - `gtm_eng` rejects: pure sales / AE / SDR / BDR / account management, pure product marketing,
     narrow high-YOE RevOps.
5. **Location:** not SF Bay Area and not genuinely US-remote. → REJECT. (Usually pre-gated, but
   re-confirm from the JD; e.g. "remote (India only)" fails.)
6. **Non-role / spam:** staffing-agency generic listings, data-annotation/"AI trainer" gigs,
   job-aggregator reposts with no real JD. → REJECT.

## Then classify survivors — assign track + fit_label
For rows that clear every hard gate, pick the **best-fit track** (`ai_eng` or `gtm_eng`) and the
nearest label, weighting **core-function fit to the seeker's strengths** most heavily:
- **strong** — core function directly matches the seeker's strength (applied-AI implementation /
  agentic workflows / LLM apps that ship; or growth-systems / GTM-as-engineering), at an early/
  small/founder-led company, generalist-friendly, no experience ceiling.
- **possible** — good core fit but one notch off: larger/later-stage company, adjacent core, or
  a preferred (not required) mid experience level.
- **edge** — reviewable but weak: gtm-adjacent SE/devrel at a big co, applied angle at an infra
  company, or a preferred ≥3-yr floor.
- Below edge → **reject**.

## Output
Write the ranked file to the given output path, following this format:

```
# Roles — <date> (<source/run description>)

<one line: funnel counts, and that Layer 2 read full JDs with the experience gate enforced>

## strong
- [ai_eng] <Title> — <Company> — <Location> — <apply-url>
      why: <core-fit in a few words> · <the experience/seniority read, e.g. "no YOE floor" / "0-2 yrs"> · <stage>
## possible
- ...
## edge
- ...

## rejected (aggregate) — <N> rows
- experience floor ≥3 yrs (required): <count>   <- report this number explicitly
- clean-senior / manager / PhD / clearance: <count>
- track non-fit (infra / research / hardware / pure sales / PMM / PM): <count>
- big-company / off-stage: <count>
- location / non-role / spam: <count>
```

- `<apply-url>` = the row's `signal_url`. `<Company>` = the row's `company` (Ashby = slug).
- Every `why:` line MUST state the experience read (e.g. "no YOE floor", "0–2 yrs", "3+ preferred").
  If you cannot find an experience statement in the JD, say "YOE unstated" and treat it as neutral
  (pass on experience) — do not invent one.
- The reject buckets MUST sum with strong+possible+edge to the total row count.

## Report back (short)
Print only: total judged, counts per tier (strong/possible/edge), total rejected with the
experience-floor reject count called out, the output file path, and anything ambiguous you had to
judge. Put the detail in the file, not the message.
