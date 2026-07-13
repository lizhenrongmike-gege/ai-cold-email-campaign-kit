# find-roles — role finder (Stage 1+2, no outreach)

Locate ICP-fit roles to apply to directly. Runs the deterministic part, then an agent
Layer-2 fit pass. No Stage 3/4.

## Run

```bash
python3 -m lib.find_roles --hours-old 168 --location both      # both profiles, last 7 days
python3 -m lib.find_roles --hours-old 24 --location remote     # daily, remote-only
python3 -m lib.find_roles --track ai_eng                       # narrow to one profile
```

Writes `outputs/candidates.csv` — role postings that passed recency + location + Layer 1,
ranked boost→neutral→demote, freshest first, both tracks (track not yet assigned).

Flags: `--sources` (comma list; default all enabled), `--hours-old` (recency window, default
168 = 7 days), `--location` (`both`/`remote`/`sf`), `--track` (optional narrow), `--limit`
(freshest N per source), `--broad` (wider title net).

## Layer 2 (agent, in-session)

Read `outputs/candidates.csv`. For each row, **read the full JD (`description`), not just the
title** — the title rarely reveals applied-implementation vs. deep-infra/research. Compare the
role to the `2-filtering.md` anchors for BOTH tracks and:
- assign the **best-fit track** (`ai_eng`/`gtm_eng`) and `fit_label` (`strong`/`possible`/`edge`),
  weighting core-function fit to the user's strengths most heavily;
- **reject** anything a clear notch below EDGE, and apply the `2-filtering.md` gates —
  track mismatch, location, soft-ceiling (PhD/clearance/senior-in-prose), and **specialist**:
  cut deep-infra / ML-research / hardware / pure-PM per the ai_eng NON-FIT boundary (the JD, not
  the title, decides — "AI Integrations" can be either applied or deep-infra);
- write a one-line `why`.

## Output

Write `outputs/roles-<YYYY-MM-DD>.md`, one combined list ranked strong→possible→edge:

```
## strong
- [ai_eng] Applied AI Engineer — ramp — Remote (US) — <apply-url>
      why: agentic-workflows core match; early-career; remote
## possible
- [gtm_eng] Growth Engineer — vanta — San Francisco — <apply-url>
      why: growth-systems adjacent to core strength
## edge
- ...
```

`<apply-url>` = the row's `signal_url`; `company` = the source's identifier (Ashby = slug).
