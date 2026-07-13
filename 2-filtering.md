# 2 — Filtering & Fit (Stage [2])

Two tracks: **`ai_eng`** (AI / agent-adjacent generalist) and **`gtm_eng`** (sales /
growth-adjacent). Run per `--track`. Output: `outputs/<track>/signals-filtered.csv`
with `track, kept, cut_reason, fit_label, matched_anchor, fit_reason`; rejects →
`outputs/rejected.csv`. Enrich + draft top-down `strong → possible → edge` to the cap.

Mechanics:
```bash
python3 -m lib.filtering --track ai_eng
python3 -m lib.filtering --track gtm_eng
```

The script is deterministic only. It writes signal fields plus:
`track, kept, cut_reason, layer1_action, layer1_label, layer1_reason, fit_label,
matched_anchor, fit_reason, evidence_level, outreach_readiness, why_now, why_me,
artifact_angle, missing_evidence, next_action`.

Agent-owned columns start blank where judgment is required. Fill `fit_label`,
`matched_anchor`, `fit_reason`, `why_now`, `why_me`, `artifact_angle`, and
`missing_evidence` by applying this document in-session. Promote
`outreach_readiness` from `agent_review` to `enrich` / `draft_ready` only when the
role is concrete enough to justify resume + artifact outreach.

**Dominant axis (everywhere):** weight **core-function fit to my actual strengths**
(AI/agent-eng primary; GTM growth-systems secondary) most heavily — strong peripheral
signals (stage, visa, remote) don't rescue a core mismatch.

## Layer 1 — deterministic scripts (`lib/filters/`, role-level postings only)

Built after the first role-level source lands. Applies to any `signal_type=job_posting`
row with `title`+`description` — first Apify YC Jobs, now Ashby, later JobSpy. Reject hard ceilings
(`floor ≥ 3 yrs required`, clean-senior titles), demote near-ceilings / `Manager` /
`Lead`-as-seniority (protect "lead generation"), boost early-career terms, sort
boost→neutral→demote. **YC company-listing signals** (`source=yc`,
`signal_type=yc_batch_listing`) have no role text and bypass Layer 1.

> **Ashby rows** carry no structured experience metadata — the experience floor lives in
> the description prose. Layer 1 treats `N+`/`N–M` year mentions as a floor on sight
> (e.g. "7+ years in Revenue Ops"); a bare `N years` counts only near experience context,
> and "N years ago/old" never does (so "founded 3 years ago" is not a false reject).
> Internships are boosted.

## Layer 2 — anchor classification (this doc, in-session agent)

Instruction (the whole prompt): *For each surviving posting, **read its JD (`description`),
not just the title** — the title rarely reveals applied-implementation vs. deep-infra/research.
Compare it to the anchors for its track; assign the nearest label `strong`/`possible`/`edge`;
**reject** anything a clear notch below EDGE. Judge on the dimensions in each `why:` (stage,
seniority, generalist, core-fit, location), not surface wording. Weight core-function fit to my
strengths most heavily.* Then apply gates: **track** (cut keyword-dragged non-fits),
**location** (SF Bay or genuinely remote-eligible), **soft-ceiling** (PhD/clearance/
"deep expertise"/senior-in-prose the regex missed), **specialist** (cut deep-infra / ML-research /
hardware / pure-PM per the NON-FIT boundary below). Record `matched_anchor`+`fit_reason`.

### Track: ai_eng
#### STRONG — loomAI · AI Innovation Associate (contract-to-hire)
> Founder-led AI platform/advisory. "Part builder, experimenter, storyteller." Build
> AI demos, agentic workflows, PoCs (internal+client). Build w/ LLMs/APIs/no-code.
> "Recent grads & early-career encouraged — hire for potential, not pedigree." Remote US.
why: early/founder-led · core = agentic workflows + AI demos (direct match) · generalist ·
explicit early-career, no YOE floor · remote US/OPT  → ceiling of "strong"

#### EDGE (reject boundary) — *backfill from a real run* (an ai_eng role just barely
acceptable: a notch more senior/specialist and it would be rejected).

#### NON-FIT within ai_eng — REJECT (my core is applied AI *implementation*, product/business-facing)
My strength is building product/business-facing AI systems — agentic workflows, LLM apps,
automations, integrations that ship to users, full-stack AI product (the loomAI shape). The
following are NOT my lane; **reject even when the title says "AI"/"engineer"** — the JD, not
the title, tells you which it is:
> - **Deep infra / platform** — GPU/kernels, model serving/inference, observability, distributed
>   systems, data-platform/pipeline internals (e.g. "GPU Fabric Observability", "Ray Data").
> - **ML research / research engineer / model training** — research/eval/training roles
>   (e.g. "Research Engineer", "ML Researcher", "Model Training").
> - **Hardware / embedded / robotics-perception**.
> - **Pure product management** (owns roadmap, doesn't build) — a different skillset from mine.
why: each demands deep-technical or research depth away from my applied-implementation core;
strong peripheral signals (stage, remote, "AI" in the title) don't rescue this core mismatch.

### Track: gtm_eng
#### POSSIBLE — WeKruit · Consumer PM, Growth & Engagement (New Grad)
> Startup; own consumer product idea→launch; activation/retention/lifecycle; A/B,
> Amplitude/Mixpanel/SQL; AI-native features. New Grad; Remote or SF; H-1B/OPT sponsorship.
why: great stage + early-career + remote/SF + visa + AI-native, BUT core = product/PM &
growth-design, only adjacent to my AI/agent-eng strength  → stretch = "possible"

#### EDGE (reject boundary) — Socure · GTM Operations Analyst
> Scaling co, FY26 planning, RevOps glue; pipeline/forecasting/SIP; Clari/Salesforce/
> MEDDPICC/CPQ. 2–5+ yrs GTM/Rev/Sales Ops required. Hubs incl. SF. Agentic-AI tangential.
why: later/scaling · narrow GTM-ops specialist · 2–5+ yr floor · weak AI core; SF hub
keeps it in-bounds  → boundary; anything weaker → reject

> Backfill a `gtm_eng/STRONG` and an `ai_eng/EDGE` as real runs come in.

## YC company-level fit (no JD → no anchors)

YC `yc_batch_listing` signals are companies, not roles. Classify by company profile
(`long_description`, `one_liner`, `all_locations`, `team_size`, `isHiring`, `tags`):
- **track_hint:** AI/agent product → `ai_eng`; growth/sales/GTM product → `gtm_eng`; else cut.
- **fit_label:** `strong` = early (small team, recent batch, `isHiring`) + clear track-fit
  + plausibly needs an early AI/GTM generalist; `possible` = relevant but fuzzier; `edge`
  = bigger or weak track-fit. Below edge → reject.
- **location:** prefer SF Bay (`all_locations`) or plausibly remote-friendly.
- Same dominant axis: would this company plausibly hire someone whose core strength is
  AI/agent-eng (or GTM growth-systems)?
- Default posture: `company_only` evidence normally means `research_more`, not
  `draft_ready`. A YC company listing becomes outreach-ready only if the agent finds a
  specific artifact hook or another source confirms explicit role-level hiring.

## YC job-posting fit (Apify YC Jobs)

Apify YC Jobs rows are real `job_posting` signals with title, full description, location,
experience/visa metadata, founders, and apply URL. Treat them like normal role-level
postings:
- Run Layer 1 once built.
- Then compare survivors to the track anchors above.
- These rows may become `enrich` / `draft_ready` if the role fit is strong enough and
  the note can point to a concrete resume + artifact angle.
