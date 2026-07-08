# Design Spec — Startup Role Sourcing Kit (v2)

**Date:** 2026-06-15
**Status:** Approved design (v2), pre-implementation
**Supersedes:** v1 (YC-centric, company-grain). v2 makes discovery **source-agnostic** (a record contract + adapters), shifts the grain to the **hiring signal / job posting**, adds the **two-layer filter**, makes the kit **agent-agnostic / no-API**, and raises the draft cap to 25.
**Rationale source:** `docs/PROJECT_BRIEF.md` (read once). Standing rules: `CLAUDE.md` (+ `AGENTS.md`).

---

## 1. Purpose

Find promising **hiring signals** for two role tracks — **AI engineer** (generalist / agent-adjacent) and **GTM engineer** (sales / growth-adjacent) — **based in SF or fully remote**, surface the "hidden" ones buried in board noise, and produce one tailored, high-conversion **note to the person in charge** (hiring manager / founder). **Drafts only** — a human reviews and sends.

Two theses, complementary, not competing:
- **Breadth:** matching roles *do* exist in volume across the major boards; they're just drowned by noise and keyword filters. **Precise filtering is the core IP.**
- **Depth:** the earliest companies (two-founder, pre-ATS) aren't on the boards at all — caught by hidden-signal sources (YC, HN).

Both fan into one normalized record.

---

## 2. Decisions locked

| # | Question | Decision |
|---|----------|----------|
| 1 | Discovery architecture | **Source-agnostic:** a `HiringSignal` record contract + a `SourceAdapter` protocol. Any source is an adapter emitting the same shape. |
| 2 | Grain / naming | The **hiring signal** (often a job posting). Discovery output is `outputs/signals.csv`. Downstream is per-track. |
| 3 | Dedupe key | **Source-aware:** job postings → normalized `company` + normalized `title` (collapse the same role across boards); company-level signals (YC) → domain, fallback normalized name. |
| 4 | State / dedupe persistence | **Shared seen-store** `outputs/seen.csv` keyed by `dedupe_key`. Discovery **appends** new rows, never clobbers. |
| 5 | First adapters | **YC role-level jobs via Apify, YC company scout via yc-oss, then HN.** JobSpy later for broad board coverage. |
| 6 | Apollo | **Thin `apollo_client.py`, enrichment-only.** Target = person-in-charge (hiring manager / founder). |
| 7 | Personalization source | Parse `GTM.docx` (a curated distillation, not a raw résumé) → `career_profile.yaml`, **once**. Resume bullets are the **ceiling**. |
| 8 | Agent model | **Agent-agnostic, no LLM API.** Mechanics = deterministic scripts (any coding agent runs them free). Judgment = tool-neutral markdown a **signed-in coding agent** (Codex, Claude Code, …) applies in-session. `AGENTS.md` + `CLAUDE.md` are thin pointers. |
| 9 | Filtering | **Two layers.** Layer 1 = deterministic scripts (JobSpy postings only). Layer 2 = anchor-based classification in `2-filtering.md`. |
| 10 | Scoring | The Layer-2 **`fit_label` IS the scoring** — no separate grading gate (per "keep it loose"). |
| 11 | Reconciliation | **Per person:** if one contact surfaces in both tracks, they get one note in the higher-`fit_label` track. The same company posting two roles can yield two contacts. |
| 12 | Posture | Draft-only, hand-finished, **cap 25 / run.** |

---

## 3. Architecture & runtime model

- **Source-agnostic discovery.** A record contract (`HiringSignal`) + adapter protocol (`SourceAdapter`). Adding a source never touches the core, filter, enrichment, or drafting.
- **Agent-agnostic, no API.** Nothing in the pipeline calls a metered LLM API. Deterministic work → scripts; judgment → tool-neutral markdown applied by whatever signed-in coding agent drives the session. `CLAUDE.md` and `AGENTS.md` both point at the same strategy docs.
- **State is files between stages.** Inspectable, resumable, append-only where it should be. Human-in-the-loop for free.
- **Track is a run parameter.** `--track {ai_eng,gtm_eng}` threads through filtering → enrich. Discovery is track-agnostic (one shared `signals.csv`).
- **Safety in the deterministic layer.** Draft-only, hard cap, dry-run — the code won't send.

---

## 4. The contract (source-agnostic core)

### `lib/contract.py`

```python
@dataclass
class HiringSignal:
    # required — every adapter sets these
    source: str          # "yc" | "hn" | "jobspy"
    signal_type: str     # "yc_batch_listing" | "hn_whoishiring_post" | "job_posting"
    company: str
    signal_url: str
    captured_date: str   # ISO date pulled
    # optional — adapters fill what they have, else ""
    domain: str = ""
    title: str = ""          # role title; "" for company-level signals
    track_hint: str = ""     # "ai_eng" | "gtm_eng" | "" (which search found it)
    location: str = ""
    is_remote: str = ""      # "true" | "false" | ""
    date_posted: str = ""    # real posting date if the source has one
    job_type: str = ""
    salary: str = ""
    description: str = ""     # full posting text / one-liner
    headcount: str = ""
    founded: str = ""
    people: str = ""         # founders / known contacts, ";"-joined
    raw_notes: str = ""
    dedupe_key: str = ""     # computed, source-aware

@dataclass
class DiscoveryQuery:
    tracks: list[str]; locations: list[str]
    remote: bool = True; hours_old: int = 168; limit: int = 100

class SourceAdapter(Protocol):
    name: str
    def fetch(self, query: DiscoveryQuery) -> list[HiringSignal]: ...
```

`contract.py` also owns `compute_dedupe_key(signal)` (source-aware, §2.3), CSV (de)serialization, and the column order (= dataclass field order). Add a field once → every source and stage gets it.

### `lib/discovery.py` (source-agnostic core)

```
run_discovery(adapter, query):
    signals = adapter.fetch(query)            # source-specific
    for s: s.dedupe_key = compute_dedupe_key(s)
    drop s whose key ∈ outputs/seen.csv       # shared seen-store
    append new → outputs/signals.csv          # append, never clobber
    record new keys → outputs/seen.csv
```

---

## 5. Pipeline & data flow

```
[1] DISCOVER  adapter(s) → HiringSignal[] → dedupe vs seen → outputs/signals.csv
[2] FILTER    per --track:
              Layer 1 (lib/filters/, scripts, role-level postings only): reject/demote/boost → sort
              Layer 2 (2-filtering.md anchors, in-session agent): track/location/soft-ceiling + fit_label
              → outputs/<track>/signals-filtered.csv   (rejects → outputs/rejected.csv)
[3] ENRICH    Apollo thin client: person-in-charge + verified email → outputs/<track>/contacts.csv
[R] RECONCILE per person: one contact → higher-fit_label track → outputs/draft-worklist.csv
[4] DRAFT     career_profile.yaml + 4-note-framework.md → outputs/<track>/notes/<company>.md
              [DRAFT ONLY, cap 25 on the reconciled worklist]
```

`<track>` ∈ `{ai_eng, gtm_eng}`. Discovery runs once (shared). Filter→enrich run per track. Reconcile + draft operate across both.

---

## 6. The two-layer filter

### Layer 1 — deterministic scripts (`lib/filters/`, no API, role-level postings only)

Operates on `title` + `description`.
- **Parse** the years *floor* + framing (required vs preferred; default required when a floor is stated in a quals list with no qualifier). `"new grad to 3 years"` → floor 0.
- **REJECT** → `rejected.csv` w/ reason: `floor ≥ 3 AND required`; **or** clean-senior title token (`Senior / Sr / Staff / Principal / Director / Head of / VP / Vice President` — also catches "Senior Manager").
- **DEMOTE** (sink, reviewable): `floor ≥ 3 AND preferred`; **or** `Manager` in title (not already senior-rejected); **or** `Lead` as seniority (Lead/Tech/Engineering Lead) — **but "lead generation"/"lead gen" is protected and never counts as seniority**.
- **BOOST** (front): early-career terms (`new grad(uate)`, `recent grad`, `entry level`, `early career`, `0-1/0-2/1-2 years`, `no experience required`, `university/college grad`, `junior`, `associate`, `students welcome`).
- **NEUTRAL**: everything else; unparseable / no-years → neutral (never reject on ambiguity).
- **Precedence:** reject → boost → demote → neutral. **Sort:** boost → neutral → demote.
- Applies to `signal_type=job_posting` rows such as `apify_yc_jobs` and later JobSpy.
  Company-only YC scout rows bypass Layer 1.

### Layer 2 — anchor classification (`2-filtering.md`, in-session agent, no API)

The agent-facing instruction is the whole prompt (~4 lines): *"For each survivor, compare to the anchors for its track; assign the nearest label `strong`/`possible`/`edge`; **reject** anything a clear notch below EDGE. Judge on the dimensions in each `why:` (stage, seniority, generalist, core-fit, location), not surface wording. **Weight core-function fit to my actual strengths (AI/agent-eng primary, GTM growth-systems secondary) most heavily — strong peripheral signals don't rescue a core mismatch.**"*

- **Gates (cut on fail):** track (cut keyword-dragged non-fits), location (SF Bay or genuinely remote-eligible), soft-ceiling (PhD/clearance/"deep expertise"/senior-in-prose the regex missed).
- **`fit_label`** = `strong` / `possible` / `edge` → this is the loose scoring (no separate gate). Enrich + draft top-down `strong → possible → edge` to the cap.
- **Anchors are the spec.** Per-track labeled exemplars (trimmed JD + `why:` tags). EDGE = the reject boundary. Adding/relabeling an anchor retunes the filter with zero code; it's a living calibration set tuned as drafts are reviewed.
- **Audit, non-verbose:** the agent writes `track, kept, cut_reason, fit_label, matched_anchor, fit_reason` per row.

**Seed anchors** (from real JDs): `ai_eng/STRONG` = loomAI AI Innovation Associate; `gtm_eng/POSSIBLE` = WeKruit Consumer PM (Growth); `gtm_eng/EDGE` = Socure GTM Operations Analyst. Backfill a `gtm_eng/STRONG` and an `ai_eng/EDGE` as real runs come in.

---

## 7. Sources (adapters)

| Adapter | Access | Grain | Status |
|---------|--------|-------|--------|
| `lib/sources/apify_yc_jobs.py` | Maintained Apify Actor `parsebird/yc-jobs-scraper` | job posting | **primary YC source** |
| `lib/sources/yc.py` | `yc-oss/api`, no auth | company | **secondary scout source** |
| `lib/sources/hn.py` | HN Firebase / Algolia API, no auth | posting (free-text) | second |
| `lib/sources/jobspy.py` | `python-jobspy` (live scrape) — **Indeed + Google + ZipRecruiter first** (no proxies); LinkedIn later (ToS-gray, rate-limited, needs proxies) | posting | with the filter |

JobSpy is a live scraper (per-query ~1k/board cap, rate limits) — not a stored index. The filter (§6) is what makes its breadth usable.

YC company listings are deliberately lower confidence than YC job postings. They are
useful as scout signals and company context, but they normally should not become
outreach-ready unless another source confirms role-level demand or the agent finds a
specific resume/artifact hook.

---

## 8. Schemas (outputs)

- **`signals.csv`** — `HiringSignal` rows (§4), accumulating + deduped. Shared.
- **`seen.csv`** — dedupe ledger: `dedupe_key, company, source, first_seen`.
- **`rejected.csv`** — Layer-1 + Layer-2 rejects: signal fields + `reject_reason`.
- **`<track>/signals-filtered.csv`** — survivors + `track, kept, cut_reason, fit_label, matched_anchor, fit_reason`, sorted.
- **`<track>/contacts.csv`** — `first_name, last_name, title, company, domain, dedupe_key, contact_linkedin, email, email_status, fit_label, track`.
- **`draft-worklist.csv`** — reconciled, one row per person (higher-fit track).
- **`career_profile.yaml`** — parsed once from `GTM.docx`: `professional_summaries: {ai_eng, gtm_eng}`, `experience[]`/`builds[]` with per-bullet `claim/metric/methods/keywords`, and `ceilings` = exactly what the resume states.

---

## 9. Note grounding & drafting

- Grounded strictly in `career_profile.yaml`; **resume bullets are the ceiling** — no claim/metric/framing beyond them.
- The note opens with the track's `professional_summary`, then bullets selected via the resume-tailoring engine's embedding match.
- `4-note-framework.md` holds the craft rules. Output: one markdown note per person → a Gmail **draft**.

**Guardrails (non-negotiable):** draft-only, ever, until explicitly changed; hard cap **25** on the reconciled worklist; no LLM API in the pipeline; keys in `.env` only, never printed; `.env`, `outputs/`, `seen.csv`, `rejected.csv`, `career_profile.yaml`, `GTM.docx` gitignored.

---

## 10. Strategy docs & repo layout

**Tool-neutral markdown (judgment):** `1-sources.md` (contract + adapters + seen-store + dedupe + per-source pull) · `2-filtering.md` (tracks; Layer-1 ref; Layer-2 anchors; YC company-level fit criteria) · `3-enrichment.md` (contact ID + email validation) · `4-note-framework.md` (note craft).

**Scripts (mechanics):** `lib/contract.py`, `lib/discovery.py`, `lib/sources/{yc,hn,jobspy}.py`, `lib/filters/` (Layer 1), `lib/apollo_client.py` (enrichment-only refactor), `lib/parse_resume.py` (one-time), `lib/draft_client.py` (draft-only, cap 25).

**Orchestration:** `CLAUDE.md` + `AGENTS.md` — thin pointers to the four strategy docs.

**Repo transform from the old sales kit:** refactor `apollo_client.py` → enrichment-only; rewrite `1-scoring-criteria.md`/`2-apollo-api-docs.md`/`3-copy-frameworks.md` into the new doc set (park Apollo API ref for enrichment); delete `saleshandy_client.py` + `4-saleshandy-api-docs.md`; move `PROJECT_BRIEF.md` → `docs/`.

---

## 11. Build order (prove one path end-to-end first)

1. **Plan 1 — Foundation + YC discovery:** `contract.py`, `discovery.py` (shared seen-store), `lib/sources/yc.py`, `lib/sources/apify_yc_jobs.py`, `1-sources.md`, `2-filtering.md`. Deliverable: deduped `signals.csv` from YC job postings plus optional company scout rows.
2. **Plan 2 — Filtering:** `lib/filtering.py`, `lib/filters/` (Layer 1 for role-level postings), Layer-2 scaffold columns. Mechanics are deterministic; final fit classification remains in-session agent judgment before enrichment.
3. **Plan 3 — Enrichment + drafting:** `apollo_client.py` (enrichment-only), `career_profile.yaml`, `4-note-framework.md`, `draft_client.py`. Completes YC job→draft end-to-end (ai_eng + gtm_eng + per-person reconcile).
4. **Plan 4 — HN adapter:** `lib/sources/hn.py` (fan-in / dedupe across sources).
5. **Plan 5 — JobSpy adapter + broader filter calibration:** `lib/sources/jobspy.py`, Layer-2 anchors populated with real board JDs. This is where the breadth thesis + precise filter go live.

---

## 12. Open items (resolve during implementation, non-blocking)

- **`ai_eng` professional summary** doesn't exist yet — `GTM.docx` ships only the GTM one; author it from the same experience (no new claims).
- **Anchor grid backfill** — add `gtm_eng/STRONG` + `ai_eng/EDGE` from real runs.
- **JobSpy access** — start Indeed/Google/ZipRecruiter; add LinkedIn (proxies) only if needed.
- **AGENTS.md parity** — ensure the strategy docs stay free of Claude-specific assumptions so Codex can orchestrate.
