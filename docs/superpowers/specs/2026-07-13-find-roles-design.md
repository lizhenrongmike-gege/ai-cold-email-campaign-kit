# Design — `find-roles`: a Stage 1+2 multi-source role finder

> A standalone tool that sweeps all enabled discovery sources, applies the deterministic
> gates + Layer 1, then an agent Layer-2 fit pass, and outputs ONE combined ranked list of
> ICP-fit roles to apply to directly. **Stops at Stage 2 — no enrichment (Stage 3), no
> drafting (Stage 4).** Builds on the existing source-agnostic pipeline.

## 1. Goal & framing

Use the pipeline purely to *locate roles*, not to write outreach. After a run the user gets
a scannable, ranked list of roles that fit either of their profiles, with apply URLs — ready
to apply to. Designed for repeated (eventually daily) use.

Key reframes settled in brainstorming:
- **Both profiles by default.** Search `ai_eng` AND `gtm_eng` in one sweep; track becomes an
  *output tag* on each role, not a required input. `--track` optionally narrows.
- **Agent-in-the-loop precision.** Layer 1 (seniority/YOE) is deterministic code; **Layer 2
  (ICP fit vs `2-filtering.md` anchors) stays agent judgment in-session** — the project rule
  is "no LLM API in the pipeline; judgment in markdown." The tool automates everything up to
  Layer 2, then the agent produces the ranked list. A hands-off daily schedule is a follow-on.
- **Multi-source by construction.** The tool sweeps a *registry* of enabled source adapters,
  not one hard-coded source. Adding a source later (LinkedIn, JobSpy, HN) = write one adapter
  + one registry entry; the tool, gates, Layer 1/2, and output never change.

## 2. Non-goals

Stage 3 (Apollo enrichment), Stage 4 (drafting/sending), a GUI, and any per-source filter
logic in the orchestrator. Company-only scout signals without a `date_posted` (e.g. YC batch
listings) are out of scope for this tool — it targets dated role postings.

## 3. Architecture (small, isolated units)

```
find-roles [--sources ...] [--hours-old N] [--location both|remote|sf] [--track T] [--limit N] [--broad]
   │
   ▼  (1) SWEEP: for each enabled source in the registry → run_discovery(adapter, query)
   │        each adapter normalizes into HiringSignal; run_discovery dedupes → signals.csv
   ▼  (2) GATE (deterministic, source-agnostic, on normalized fields):
   │        recency (date_posted ≥ now−hours_old) · location (mode) · Layer 1 (seniority/YOE/intern)
   │        → outputs/candidates.csv   (survivors, both tracks, ranked boost→neutral→demote)
   ▼  (3) LAYER 2 (agent, in-session): classify each candidate vs 2-filtering.md anchors
            → best-fit track + fit_label + one-line why; reject clear non-fits
   → outputs/roles-<YYYY-MM-DD>.md   ONE list ranked strong→possible→edge
```

**New components:**
- `lib/sources/registry.py` — `ENABLED_SOURCES` + `build_adapters(query, sources)` returning
  configured adapter instances. The single place a new source is registered.
- `lib/filters/location.py` — `matches_location(signal, mode) -> bool` (deterministic).
- `lib/find_roles.py` — the orchestrator: build `DiscoveryQuery` from flags, sweep sources,
  apply recency+location gates + Layer 1, write `outputs/candidates.csv`, print a summary and
  the Layer-2 next-step. Pure/deterministic and testable.
- `find-roles.md` — the agent procedure for the Layer-2 pass + the `roles-<date>.md` output
  format (what the agent does after the orchestrator runs).
- `find-roles.defaults` (optional, small key=value file) — saved defaults so a bare run works;
  any flag overrides.

**Reused unchanged:** `lib/contract.py`, `lib/discovery.py` (`run_discovery`), `lib/filters/layer1.py`,
`lib/sources/*` adapters, `2-filtering.md` anchors.

## 4. Source registry & extensibility (the LinkedIn-later question)

`registry.py` maps a source name → a factory that builds its adapter from the common query
knobs plus any source-specific config:

```python
ENABLED_SOURCES = ["ashby_jobs"]           # add "jobspy", "linkedin", ... here later

def build_adapters(query, sources=None):
    names = sources or ENABLED_SOURCES
    return [ _FACTORIES[n](query) for n in names ]
```

The orchestrator iterates `build_adapters(query, args.sources)` and calls
`run_discovery(adapter, query, captured_date)` on each. Because every adapter emits the same
`HiringSignal` and the gates/Layer 1/Layer 2 read only normalized fields, **adding a source is
exactly: (a) write `lib/sources/<name>.py` implementing `fetch(query) → list[HiringSignal]`,
(b) add it to `_FACTORIES`.** No changes anywhere else. A source's own fetch complexity
(e.g. LinkedIn auth/anti-bot — likely via `python-jobspy`) is isolated inside its adapter.

`--sources ashby,yc` selects a subset for a run; default = `ENABLED_SOURCES`.

## 5. Gates (deterministic, source-agnostic)

Applied in the orchestrator on the normalized signals, so they hold for any source:

- **Recency:** keep `date_posted` within `hours_old` (default 168 = 7 days; user will set 24
  for daily). Rows without a parseable `date_posted` are dropped (role-finder wants dated
  postings). Reuses the same parse rule as the Ashby adapter's `_published_after`; factor it
  into `lib/filters/` so both call one implementation (DRY). Source-side recency (Ashby) stays
  as a fetch-volume optimization; this gate is the authoritative, uniform one.
- **Location** (`lib/filters/location.py`): `both` (default — `is_remote` true, OR `location`
  matches `san francisco|sf|bay area`, OR US-remote), `remote` (`is_remote` true only), `sf`
  (SF/Bay match only). Coarse text match; Layer 2 refines fuzzy cases (e.g. non-US remote).
- **Layer 1** (`classify_layer1`): existing seniority/required-YOE rejects, early-career/intern
  boost. `reject` rows go out; the rest are ranked boost→neutral→demote.

## 6. Layer 2 — the agent fit pass (`find-roles.md`)

After the orchestrator writes `candidates.csv`, the agent, for each candidate, compares the
role to the `2-filtering.md` anchors for BOTH tracks, assigns the **best-fit track** and
`fit_label` (`strong`/`possible`/`edge`), writes a one-line `why`, and **rejects anything a
clear notch below edge** (applying the track/location/soft-ceiling gates in `2-filtering.md`).
Weighting: core-function fit to the user's strengths dominates. Output is one list across both
tracks, ranked `strong → possible → edge`.

## 7. Output

`outputs/roles-<YYYY-MM-DD>.md` — human-scannable, ranked, one line per role:

```
## strong
- [ai_eng] Applied AI Engineer — ramp — Remote (US) — https://jobs.ashbyhq.com/ramp/... 
      why: agentic-workflows core match, early-career, remote
## possible
- [gtm_eng] Growth Engineer — vanta — San Francisco — <url>
      why: growth-systems adjacent; ...
```

`outputs/candidates.csv` (the Layer-1 survivors behind it) is kept for traceability. Apply URL
is `signal_url`; `company` is the source's identifier (Ashby = slug).

## 8. Config (the "panel")

CLI flags + an optional saved-defaults file (`find-roles.defaults`, simple `key: value`), so a
bare `find-roles` uses defaults and any flag overrides. Flags: `--sources`, `--hours-old`,
`--location`, `--track`, `--limit`, `--broad`. Ships defaulting to `hours_old=168`,
`location=both`, `sources=ENABLED_SOURCES`, no track filter. No GUI.

## 9. Daily use / scheduling

MVP: run in a Claude session — orchestrator does the deterministic part, the agent does Layer 2
and writes the list. Follow-on (not this build): a scheduled Claude Code routine that runs the
whole thing daily. Idempotency: the recency window naturally scopes each run to fresh roles;
`run_discovery` dedupe prevents duplicate rows accumulating in `signals.csv`.

## 10. Testing

- `tests/test_location_filter.py` — `matches_location` across modes (remote true/false, SF text,
  foreign remote, empty).
- `tests/test_find_roles.py` — orchestrator with a stub source + stub `signals.csv`: recency
  gate drops stale/undated, location gate culls, Layer 1 applied, `candidates.csv` written and
  ranked; `--sources`/`--track`/`--hours-old` honored. Mock discovery (no network).
- `tests/test_registry.py` — `build_adapters` returns the right adapters for a `--sources` list;
  unknown source errors clearly.
- Recency-parse shared helper keeps existing `test_ashby_jobs.py` green.

## 11. Limitations (accepted)

- Location gate is coarse (free-text); Layer 2 does final location judgment.
- Layer 2 is a manual agent pass (by design) — the tool is not fully hands-off until the
  scheduled-routine follow-on.
- Recency drops undated signals, so company-only scout rows (YC listings) don't appear here.
- A new source's own scraping cost/complexity lives in its adapter (isolated, but real).
