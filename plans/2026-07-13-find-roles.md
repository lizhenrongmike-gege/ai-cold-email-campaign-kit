# find-roles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Build `find-roles` — a command that sweeps all enabled discovery sources, applies deterministic gates (recency, location, Layer 1), and writes a ranked candidate set that the agent finishes with a Layer-2 fit pass into one combined list of ICP-fit roles. No Stage 3/4.

**Architecture:** New shared filters (`recency`, `location`) + a source `registry` + a `find_roles` orchestrator, all operating on the normalized `HiringSignal`, so the tool is multi-source by construction and every gate is source-agnostic. Reuses `run_discovery`, `classify_layer1`, and the `2-filtering.md` anchors.

**Tech Stack:** Python 3, `requests`, `concurrent.futures`, `pytest`. No new deps.

**Reference:** `docs/superpowers/specs/2026-07-13-find-roles-design.md`.

## Global Constraints

- `python3` only; tests via `python3 -m pytest -q`. Use `requests`, never `urllib`.
- Source-agnostic: gates read only normalized `HiringSignal` fields (`date_posted`, `location`, `is_remote`, `title`, `description`). No per-source logic in the orchestrator.
- Both profiles by default; `track` is an output tag, not a required input.
- Layer 2 (fit) stays an agent-in-session pass — not code. The orchestrator stops at Layer 1 and writes `candidates.csv`.
- DRY / YAGNI / TDD. Reuse `classify_layer1` and `SORT_RANK`; do not reimplement Layer 1.

---

### Task 1: Shared recency helper

Factor the Ashby adapter's date logic into a reusable filter both the adapter and the orchestrator call.

**Files:**
- Create: `lib/filters/recency.py`
- Create: `tests/test_recency.py`
- Modify: `lib/sources/ashby_jobs.py` (use the shared helper)
- Modify: `tests/test_ashby_jobs.py` (drop the moved helper import/test)

**Interfaces:**
- Produces: `published_after(published_at, cutoff) -> bool`; `within_hours(published_at, hours_old, now=None) -> bool`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_recency.py`:

```python
from datetime import datetime, timedelta, timezone

from lib.filters.recency import published_after, within_hours


def _iso_days_ago(n):
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat()


def test_published_after():
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    assert published_after(_iso_days_ago(1), cutoff) is True
    assert published_after(_iso_days_ago(30), cutoff) is False
    assert published_after("", cutoff) is False
    assert published_after("not-a-date", cutoff) is False


def test_published_after_handles_date_only_and_naive():
    cutoff = datetime.now(timezone.utc) - timedelta(days=3650)
    assert published_after("2026-07-07", cutoff) is True  # date-only -> midnight UTC


def test_within_hours():
    now = datetime(2026, 7, 13, tzinfo=timezone.utc)
    assert within_hours("2026-07-13", 24, now=now) is True
    assert within_hours("2026-07-11", 24, now=now) is False
    assert within_hours("", 24, now=now) is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_recency.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.filters.recency'`.

- [ ] **Step 3: Create the helper**

Create `lib/filters/recency.py`:

```python
"""
Recency helpers shared by source adapters (fetch-time filtering) and the find-roles
orchestrator (uniform post-discovery gate). Works on ISO datetimes or date-only strings.
"""
from datetime import datetime, timedelta, timezone


def published_after(published_at, cutoff):
    """True if the ISO date/datetime string is >= cutoff (tz-aware).

    Missing or unparseable input returns False. Naive datetimes are assumed UTC.
    """
    if not published_at:
        return False
    try:
        dt = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
    except ValueError:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt >= cutoff


def within_hours(published_at, hours_old, now=None):
    """True if published_at falls within the last `hours_old` hours from `now` (UTC)."""
    now = now or datetime.now(timezone.utc)
    return published_after(published_at, now - timedelta(hours=hours_old))
```

- [ ] **Step 4: Repoint the Ashby adapter**

In `lib/sources/ashby_jobs.py`:
- Add to imports: `from lib.filters.recency import published_after`
- Delete the local `def _published_after(...)` function (lines defining it).
- In `fetch()`, change `if not _published_after(_str(rec.get("publishedAt")), cutoff):` to `if not published_after(_str(rec.get("publishedAt")), cutoff):`.
- Leave the `datetime`/`timedelta`/`timezone` imports (fetch still builds `cutoff`).

- [ ] **Step 5: Update the Ashby test**

In `tests/test_ashby_jobs.py`:
- Remove `_published_after` from the `from lib.sources.ashby_jobs import (...)` line.
- Delete the `def test_published_after():` test (now covered by `tests/test_recency.py`).

- [ ] **Step 6: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS (recency tests added; ashby/slug/layer1/apify tests still green).

- [ ] **Step 7: Commit**

```bash
git add lib/filters/recency.py tests/test_recency.py lib/sources/ashby_jobs.py tests/test_ashby_jobs.py
git commit -m "refactor: shared recency helper (lib/filters/recency.py); Ashby uses it"
```

---

### Task 2: Location filter

**Files:**
- Create: `lib/filters/location.py`
- Create: `tests/test_location_filter.py`

**Interfaces:**
- Produces: `matches_location(signal, mode="both") -> bool` — `mode` in `{both, remote, sf}`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_location_filter.py`:

```python
from lib.contract import HiringSignal
from lib.filters.location import matches_location


def _sig(location="", is_remote=""):
    return HiringSignal(
        source="ashby_jobs", signal_type="job_posting", company="acme",
        signal_url="u", captured_date="2026-07-13",
        location=location, is_remote=is_remote,
    )


def test_remote_mode():
    assert matches_location(_sig(is_remote="true"), "remote") is True
    assert matches_location(_sig(location="San Francisco", is_remote="false"), "remote") is False


def test_sf_mode():
    assert matches_location(_sig(location="San Francisco, CA"), "sf") is True
    assert matches_location(_sig(location="Bay Area"), "sf") is True
    assert matches_location(_sig(location="Berlin", is_remote="true"), "sf") is False


def test_both_mode():
    assert matches_location(_sig(is_remote="true", location="Berlin"), "both") is True   # remote
    assert matches_location(_sig(location="San Francisco"), "both") is True              # sf
    assert matches_location(_sig(location="London", is_remote="false"), "both") is False
    assert matches_location(_sig(location="", is_remote=""), "both") is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_location_filter.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.filters.location'`.

- [ ] **Step 3: Create the filter**

Create `lib/filters/location.py`:

```python
"""
Deterministic, source-agnostic location gate for the role finder. Coarse by design;
Layer 2 refines fuzzy cases (e.g. non-US remote).
"""
import re

_SF_RE = re.compile(r"san francisco|\bsf\b|bay area|palo alto|south bay|mountain view", re.I)


def _is_remote(signal):
    return (signal.is_remote or "").strip().lower() == "true"


def _is_sf(signal):
    return bool(_SF_RE.search(signal.location or ""))


def matches_location(signal, mode="both"):
    """True if the signal passes the location gate for `mode` (both|remote|sf)."""
    if mode == "remote":
        return _is_remote(signal)
    if mode == "sf":
        return _is_sf(signal)
    return _is_remote(signal) or _is_sf(signal)  # both
```

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m pytest tests/test_location_filter.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add lib/filters/location.py tests/test_location_filter.py
git commit -m "feat: deterministic location gate (both/remote/sf)"
```

---

### Task 3: Ashby adapter — multi-track keyword + newest-first fetch

Two additions so the adapter serves a both-track sweep and stops truncating alphabetically.

**Files:**
- Modify: `lib/sources/ashby_jobs.py`
- Modify: `tests/test_ashby_jobs.py`

**Interfaces:**
- Produces: `union_keyword(tracks, broad=False) -> str` — OR-joins the track default regexes (all tracks if `tracks` is empty), each with its broad suffix when `broad`.
- Behavior: `fetch()` returns matches sorted by `date_posted` descending (newest first) before applying `limit`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_ashby_jobs.py`:

```python
from lib.sources.ashby_jobs import union_keyword


def test_union_keyword_joins_both_tracks_by_default():
    both = union_keyword([], broad=False)
    assert TRACK_DEFAULT_KEYWORD["ai_eng"] in both
    assert TRACK_DEFAULT_KEYWORD["gtm_eng"] in both
    assert both == TRACK_DEFAULT_KEYWORD["ai_eng"] + "|" + TRACK_DEFAULT_KEYWORD["gtm_eng"]


def test_union_keyword_single_track_with_broad():
    assert union_keyword(["ai_eng"], broad=True) == (
        TRACK_DEFAULT_KEYWORD["ai_eng"] + BROAD_SUFFIX["ai_eng"])


def test_fetch_sorts_newest_first(monkeypatch):
    adapter = _adapter(max_results=10)
    board = ("ramp", [
        _job(title="AI Engineer", id="old", publishedAt=_iso_days_ago(5)),
        _job(title="AI Engineer", id="new", publishedAt=_iso_days_ago(1)),
        _job(title="AI Engineer", id="mid", publishedAt=_iso_days_ago(3)),
    ])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    out = adapter.fetch(_Q())
    assert [s.date_posted for s in out] == sorted(
        [s.date_posted for s in out], reverse=True)
    assert out[0].raw_notes  # smoke: normalized
```

- [ ] **Step 2: Run to verify the new tests fail**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: FAIL — `ImportError: cannot import name 'union_keyword'` (and the sort test would fail once import is fixed).

- [ ] **Step 3: Add `union_keyword` and the sort**

In `lib/sources/ashby_jobs.py`, add after `build_keyword`:

```python
def union_keyword(tracks, broad=False):
    """OR-join the default title regex across tracks (all tracks if empty)."""
    tracks = tracks or list(TRACK_DEFAULT_KEYWORD)
    parts = []
    for t in tracks:
        base = TRACK_DEFAULT_KEYWORD.get(t, "")
        if broad:
            base += BROAD_SUFFIX.get(t, "")
        if base:
            parts.append(base)
    return "|".join(parts)
```

In `fetch()`, replace the final `return out[:limit]` with:

```python
        out.sort(key=lambda s: s.date_posted, reverse=True)  # freshest first, not alphabetical
        return out[:limit]
```

- [ ] **Step 4: Run the Ashby suite**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/sources/ashby_jobs.py tests/test_ashby_jobs.py
git commit -m "feat: Ashby union_keyword (both-track) + newest-first fetch ordering"
```

---

### Task 4: Source registry

**Files:**
- Create: `lib/sources/registry.py`
- Create: `tests/test_registry.py`

**Interfaces:**
- Consumes: `AshbyJobsAdapter`, `union_keyword` (Task 3); `DiscoveryQuery`.
- Produces: `ENABLED_SOURCES: list[str]`; `build_adapters(query, sources=None, broad=False) -> list` (adapter instances); raises `ValueError` on unknown source.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_registry.py`:

```python
import pytest

from lib.contract import DiscoveryQuery
from lib.sources.registry import build_adapters, ENABLED_SOURCES


def _q(tracks):
    return DiscoveryQuery(tracks=tracks, locations=[], hours_old=168, limit=50)


def test_build_adapters_defaults_to_enabled_sources():
    adapters = build_adapters(_q(["ai_eng", "gtm_eng"]))
    assert [a.name for a in adapters] == ENABLED_SOURCES


def test_ashby_adapter_gets_both_track_union_keyword():
    from lib.sources.ashby_jobs import union_keyword
    adapters = build_adapters(_q(["ai_eng", "gtm_eng"]), sources=["ashby_jobs"])
    # the adapter compiled the union regex; check via a known both-track token pair
    pat = adapters[0].pattern
    assert pat.search("Growth Engineer") and pat.search("Applied AI Engineer")


def test_unknown_source_raises():
    with pytest.raises(ValueError):
        build_adapters(_q(["ai_eng"]), sources=["linkedin"])
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_registry.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.sources.registry'`.

- [ ] **Step 3: Create the registry**

Create `lib/sources/registry.py`:

```python
"""
Source registry for the multi-source sweep. Adding a source is: write its adapter, then
add one entry to _FACTORIES. The orchestrator and gates never change.
"""
from lib.sources.ashby_jobs import AshbyJobsAdapter, union_keyword


def _ashby_factory(query, broad=False):
    return AshbyJobsAdapter(
        keyword=union_keyword(getattr(query, "tracks", []) or [], broad),
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        track_hint="",  # both-track sweep; Layer 2 assigns the track
    )


_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    # add future sources here: "jobspy": _jobspy_factory, "linkedin": _linkedin_factory, ...
}

ENABLED_SOURCES = ["ashby_jobs"]


def build_adapters(query, sources=None, broad=False):
    """Return configured adapter instances for the requested sources (default: enabled)."""
    names = sources or ENABLED_SOURCES
    unknown = [n for n in names if n not in _FACTORIES]
    if unknown:
        raise ValueError(f"unknown source(s): {unknown}; known: {sorted(_FACTORIES)}")
    return [_FACTORIES[n](query, broad) for n in names]
```

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m pytest tests/test_registry.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/registry.py tests/test_registry.py
git commit -m "feat: source registry for the multi-source sweep"
```

---

### Task 5: find_roles orchestrator + CLI

**Files:**
- Create: `lib/find_roles.py`
- Create: `tests/test_find_roles.py`

**Interfaces:**
- Consumes: `build_adapters` (Task 4), `within_hours` (Task 1), `matches_location` (Task 2), `run_discovery`, `classify_layer1`, `SORT_RANK`, `load_signals`, `HiringSignal`, `DiscoveryQuery`, `COLUMNS`, `to_row`.
- Produces: `CANDIDATE_COLUMNS`; `sweep(query, sources, broad, discover=run_discovery)`; `gather_candidates(signals, hours_old, location_mode, now=None) -> list[dict]`; `write_candidates(rows, out_dir) -> Path`; `run_find_roles(...)`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_find_roles.py`:

```python
from datetime import datetime, timedelta, timezone

from lib.contract import HiringSignal, DiscoveryQuery
from lib.find_roles import gather_candidates, sweep, CANDIDATE_COLUMNS


NOW = datetime(2026, 7, 13, tzinfo=timezone.utc)


def _sig(title, days_ago=1, location="Remote", is_remote="true", desc="Build things."):
    d = (NOW - timedelta(days=days_ago)).date().isoformat()
    return HiringSignal(
        source="ashby_jobs", signal_type="job_posting", company="acme",
        signal_url="u", captured_date="2026-07-13", title=title,
        description=desc, location=location, is_remote=is_remote, date_posted=d,
    )


def test_gather_drops_stale_and_undated():
    sigs = [_sig("AI Engineer", days_ago=1), _sig("AI Engineer", days_ago=30),
            _sig("AI Engineer", days_ago=1)]
    sigs[2].date_posted = ""  # undated
    rows = gather_candidates(sigs, hours_old=168, location_mode="both", now=NOW)
    assert len(rows) == 1


def test_gather_culls_by_location():
    sigs = [_sig("AI Engineer", location="Berlin", is_remote="false")]
    assert gather_candidates(sigs, 168, "both", now=NOW) == []


def test_gather_applies_layer1_reject_and_ranks_boost_first():
    sigs = [
        _sig("Senior Software Engineer"),                 # Layer 1 reject (senior)
        _sig("Software Engineer"),                        # neutral
        _sig("AI Engineering Intern"),                    # boost (intern)
    ]
    rows = gather_candidates(sigs, 168, "both", now=NOW)
    titles = [r["title"] for r in rows]
    assert "Senior Software Engineer" not in titles
    assert titles[0] == "AI Engineering Intern"           # boost sorts first
    assert set(CANDIDATE_COLUMNS) >= {"layer1_action", "layer1_label", "title", "signal_url"}


def test_sweep_runs_each_adapter_via_injected_discover():
    calls = []

    def fake_discover(adapter, query, captured_date):
        calls.append(adapter.name)
        return []

    q = DiscoveryQuery(tracks=["ai_eng", "gtm_eng"], locations=[], hours_old=168, limit=50)
    sweep(q, sources=["ashby_jobs"], broad=False, discover=fake_discover)
    assert calls == ["ashby_jobs"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_find_roles.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.find_roles'`.

- [ ] **Step 3: Create the orchestrator**

Create `lib/find_roles.py`:

```python
"""
find-roles — Stage 1+2 multi-source role finder. Sweeps enabled sources, applies the
deterministic gates (recency, location, Layer 1), and writes outputs/candidates.csv for the
agent to finish with a Layer-2 fit pass (see find-roles.md). No Stage 3/4.
"""
import argparse
import csv
from datetime import date
from pathlib import Path

from lib.contract import COLUMNS, DiscoveryQuery, to_row
from lib.discovery import run_discovery
from lib.filtering import SORT_RANK, load_signals
from lib.filters.layer1 import classify_layer1
from lib.filters.location import matches_location
from lib.filters.recency import within_hours
from lib.sources.registry import build_adapters

OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"
CANDIDATE_COLUMNS = COLUMNS + ["layer1_action", "layer1_label"]


def sweep(query, sources=None, broad=False, discover=run_discovery):
    """Run each enabled source adapter; each appends its new signals to signals.csv."""
    captured = date.today().isoformat()
    for adapter in build_adapters(query, sources, broad):
        discover(adapter, query, captured)


def gather_candidates(signals, hours_old, location_mode, now=None):
    """Apply recency + location + Layer 1 gates to role postings; return ranked rows."""
    rows = []
    for s in signals:
        if s.signal_type != "job_posting":
            continue
        if not within_hours(s.date_posted, hours_old, now=now):
            continue
        if not matches_location(s, location_mode):
            continue
        decision = classify_layer1(s)
        if decision.action == "reject":
            continue
        row = {c: "" for c in CANDIDATE_COLUMNS}
        row.update(to_row(s))
        row["layer1_action"] = decision.action
        row["layer1_label"] = decision.label
        rows.append(row)
    rows.sort(key=lambda r: r.get("date_posted", ""), reverse=True)          # freshest first
    rows.sort(key=lambda r: SORT_RANK.get(r["layer1_action"], 9))            # boost→neutral→demote
    return rows


def write_candidates(rows, out_dir=OUT):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "candidates.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CANDIDATE_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path


def run_find_roles(sources=None, hours_old=168, location_mode="both", tracks=None,
                   limit=200, broad=False, signals_path=SIGNALS, out_dir=OUT,
                   discover=run_discovery):
    tracks = tracks or ["ai_eng", "gtm_eng"]
    query = DiscoveryQuery(tracks=tracks, locations=[], hours_old=hours_old, limit=limit)
    sweep(query, sources, broad, discover=discover)
    signals = load_signals(signals_path)
    rows = gather_candidates(signals, hours_old, location_mode)
    return write_candidates(rows, out_dir), len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="find-roles: sweep sources + gate -> outputs/candidates.csv (then agent Layer 2)"
    )
    ap.add_argument("--sources", default="", help="Comma list of sources; empty = all enabled.")
    ap.add_argument("--hours-old", type=int, default=168, help="Recency window (default 168 = 7d).")
    ap.add_argument("--location", choices=["both", "remote", "sf"], default="both")
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"], default=None,
                    help="Optional: narrow to one profile. Default sweeps both.")
    ap.add_argument("--limit", type=int, default=200, help="Freshest N candidates per source.")
    ap.add_argument("--broad", action="store_true", help="Widen the title net (more recall).")
    args = ap.parse_args()

    sources = [s.strip() for s in args.sources.split(",") if s.strip()] or None
    tracks = [args.track] if args.track else ["ai_eng", "gtm_eng"]
    path, n = run_find_roles(
        sources=sources, hours_old=args.hours_old, location_mode=args.location,
        tracks=tracks, limit=args.limit, broad=args.broad,
    )
    print(f"[find-roles] {n} candidates -> {path}")
    print("Next: agent applies Layer 2 per find-roles.md -> outputs/roles-<date>.md")
```

- [ ] **Step 4: Run the find_roles tests**

Run: `python3 -m pytest tests/test_find_roles.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Verify CLI help (no network)**

Run: `python3 -m lib.find_roles --help`
Expected: usage listing `--sources`, `--hours-old`, `--location`, `--track`, `--limit`, `--broad`.

- [ ] **Step 6: Run the FULL suite**

Run: `python3 -m pytest -q`
Expected: PASS (all).

- [ ] **Step 7: Commit**

```bash
git add lib/find_roles.py tests/test_find_roles.py
git commit -m "feat: find-roles orchestrator (sweep + recency/location/Layer1 gates -> candidates.csv)"
```

---

### Task 6: Layer-2 procedure doc

Document the agent's Layer-2 pass + output format so the tool is reproducible by any session.

**Files:**
- Create: `find-roles.md`

- [ ] **Step 1: Write the doc**

Create `find-roles.md`:

```markdown
# find-roles — role finder (Stage 1+2, no outreach)

Locate ICP-fit roles to apply to directly. Runs the deterministic part, then an agent
Layer-2 fit pass. No Stage 3/4.

## Run

​```bash
python3 -m lib.find_roles --hours-old 168 --location both      # both profiles, last 7 days
python3 -m lib.find_roles --hours-old 24 --location remote     # daily, remote-only
python3 -m lib.find_roles --track ai_eng                       # narrow to one profile
​```
Writes `outputs/candidates.csv` — role postings that passed recency + location + Layer 1,
ranked boost→neutral→demote, freshest first, both tracks (track not yet assigned).

## Layer 2 (agent, in-session)

Read `outputs/candidates.csv`. For each row, compare the role (title + description) to the
`2-filtering.md` anchors for BOTH tracks and:
- assign the **best-fit track** (`ai_eng`/`gtm_eng`) and `fit_label` (`strong`/`possible`/`edge`),
  weighting core-function fit to the user's strengths most heavily;
- **reject** anything a clear notch below EDGE, and apply the `2-filtering.md` gates
  (track mismatch, location, soft-ceiling PhD/clearance/senior-in-prose the regex missed);
- write a one-line `why`.

## Output

Write `outputs/roles-<YYYY-MM-DD>.md`, one combined list ranked strong→possible→edge:

​```
## strong
- [ai_eng] Applied AI Engineer — ramp — Remote (US) — <apply-url>
      why: agentic-workflows core match; early-career; remote
## possible
- [gtm_eng] Growth Engineer — vanta — San Francisco — <apply-url>
      why: growth-systems adjacent to core strength
## edge
- ...
​```
(`<apply-url>` = the row's `signal_url`; `company` = the source's identifier, e.g. Ashby slug.)
```

(Write clean triple-backtick fences — the ​``` markers above carry a stray leading character.)

- [ ] **Step 2: Commit**

```bash
git add find-roles.md
git commit -m "docs: find-roles Layer-2 procedure + output format"
```

---

### Task 7: Live run + Layer-2 pass (agent checkpoint — free)

End-to-end on real data: produce the first ranked role list from what's already in `signals.csv`.

- [ ] **Step 1: Run the finder (7-day, both tracks, both locations)**

Run:
```bash
python3 -m lib.find_roles --hours-old 168 --location both --limit 200
```
Expected: `[find-roles] N candidates -> outputs/candidates.csv`, N > 0 (the ~56 Ashby rows minus location/Layer-1 cuts, plus anything newly swept).

- [ ] **Step 2: Agent Layer-2 pass**

Read `outputs/candidates.csv`; apply `find-roles.md` Layer 2 against `2-filtering.md`; write `outputs/roles-<today>.md` (ranked strong→possible→edge, both tracks, apply URLs).

- [ ] **Step 3: Present the list to the user**

Show the ranked list and confirm it reads as apply-ready. No commit needed (outputs/ is gitignored run state).

---

## Self-Review Notes (author checklist — verified)

- **Spec coverage:** multi-source sweep + registry (T4), recency gate (T1), location gate (T2), both-track keyword + newest-first (T3), orchestrator + CLI + candidates.csv (T5), Layer-2 procedure + output format (T6), live run (T7). Config = flags with defaults (T5); saved-defaults file dropped as YAGNI for MVP (noted). Extensibility demonstrated via registry `_FACTORIES`.
- **Placeholder scan:** none; every code step has full code + exact commands.
- **Type consistency:** `within_hours`/`published_after` (T1) used in T5; `matches_location(signal, mode)` (T2) used in T5; `union_keyword` (T3) used by registry (T4); `build_adapters(query, sources, broad)` (T4) used by `sweep` (T5); `CANDIDATE_COLUMNS`, `gather_candidates`, `sweep` consistent across T5 and its tests.
```
