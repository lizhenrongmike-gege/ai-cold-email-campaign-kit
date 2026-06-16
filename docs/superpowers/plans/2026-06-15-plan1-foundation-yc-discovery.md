# Plan 1 — Foundation + YC Discovery (spec v2, yc-oss source)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the source-agnostic discovery foundation and prove it with the YC adapter: a `HiringSignal` contract, a discovery core with a shared append-only seen-store, and a YC adapter that reads the maintained **`yc-oss/api`** static JSON (no key, no scraping) into a deduped `outputs/signals.csv` — plus the two strategy docs that let the agent classify it.

**Architecture:** `lib/contract.py` defines the record + adapter protocol (no source specifics leak past it). `lib/discovery.py` runs any adapter, dedupes against `outputs/seen.csv`, and **appends** to `signals.csv`. `lib/sources/yc.py` is the first adapter — it consumes `yc-oss/api` (static JSON on GitHub Pages, no auth). All fit judgment lives in markdown (`2-filtering.md`), applied by a signed-in coding agent — no LLM API. Pure functions are unit-tested; the one network call is smoke-verified.

**Tech Stack:** Python 3, `requests`, `python-dotenv`, `pytest`. YC data via `yc-oss/api`. CSV file state.

**Scope:** Plan 1 of 4 (see `docs/superpowers/specs/2026-06-15-startup-role-sourcing-design.md` §11). Enrichment+drafting (Plan 2), HN (Plan 3), JobSpy + the two-layer filter incl. Layer 1 scripts (Plan 4) are NOT built here. YC signals bypass Layer 1 (Layer 1 reads job descriptions; YC has none).

**Commit convention:** Commits happen with the user's go-ahead (per `CLAUDE.md`); the commit steps below execute once authorized. Say "stage only" to skip them. Work happens on branch `startup-role-sourcing-foundation` (already created).

---

## File Structure

**Created:** `lib/__init__.py`, `lib/sources/__init__.py`, `tests/__init__.py` (empty); `tests/conftest.py`; `tests/fixtures/yc_sample.json`; `lib/contract.py`; `lib/discovery.py`; `lib/sources/yc.py`; `tests/test_contract.py`, `tests/test_discovery.py`, `tests/test_yc.py`; `1-sources.md`; `2-filtering.md`.

**Renamed / moved / deleted:** `mv PROJECT_BRIEF.md docs/PROJECT_BRIEF.md`; `git mv 1-scoring-criteria.md 1-sources.md`; `git mv 2-apollo-api-docs.md apollo-api-reference.md`; `git rm lib/saleshandy_client.py 4-saleshandy-api-docs.md`; modify `.gitignore`, `requirements.txt`.

**Left for later plans:** `lib/apollo_client.py`, `3-copy-frameworks.md`, `README.md`, `GTM.docx`.

---

## Task 1: Repo cleanup & scaffolding

- [ ] **Step 1: Move/rename/delete**

```bash
cd /Users/lizhenrong/ai-cold-email-campaign-kit
mv PROJECT_BRIEF.md docs/PROJECT_BRIEF.md
git rm lib/saleshandy_client.py 4-saleshandy-api-docs.md
git mv 1-scoring-criteria.md 1-sources.md
git mv 2-apollo-api-docs.md apollo-api-reference.md
```

- [ ] **Step 2: Packages + test scaffolding**

Create empty `lib/__init__.py`, `lib/sources/__init__.py`, `tests/__init__.py`. Create `tests/conftest.py`:

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
```

```bash
mkdir -p lib/sources tests/fixtures
```

- [ ] **Step 3: Replace `.gitignore`**

```gitignore
.env
outputs/**
!outputs/.gitkeep
GTM.docx
career_profile.yaml
__pycache__/
*.pyc
.DS_Store
.pytest_cache/
```

- [ ] **Step 4: Replace `requirements.txt` + install**

```text
requests>=2.31
python-dotenv>=1.0
pytest>=8.0
```

`pip install -r requirements.txt` → installs cleanly.

- [ ] **Step 5: Verify + commit**

`python -m pytest -q` → `no tests ran` (exit 5 OK).

```bash
git add -A && git commit -m "chore: scaffold source-agnostic sourcing kit (v2)"
```

---

## Task 2: Capture a yc-oss fixture (no key)

Replaces the old Algolia spike. `yc-oss/api` is static JSON on GitHub Pages — no auth, no key, updated daily.

- [ ] **Step 1: Fetch a batch file + inspect**

```bash
curl -s https://yc-oss.github.io/api/batches/summer-2025.json -o /tmp/yc.json
python3 -c "import json; d=json.load(open('/tmp/yc.json')); print(len(d), 'companies'); print(sorted(d[0].keys()))"
```

Expected: a JSON **array** of company objects; keys include `name, slug, website, batch, team_size, all_locations, one_liner, long_description, isHiring, status, url, tags, industries`. (`founders`/`jobs` are NOT in the batch file — deferred to the per-company `api` URL in a later plan.)

- [ ] **Step 2: Save a 3-company fixture**

Save the first 3 array elements to `tests/fixtures/yc_sample.json` (a JSON list). Keep them real; trim nothing structurally.

- [ ] **Step 3: Commit**

```bash
git add tests/fixtures/yc_sample.json && git commit -m "test: capture yc-oss batch fixture"
```

---

## Task 3: `lib/contract.py` — the source-agnostic record (TDD)

**Files:** Create `lib/contract.py`; Test `tests/test_contract.py`.

- [ ] **Step 1: Write the failing tests**

```python
from lib.contract import (
    HiringSignal, COLUMNS, compute_dedupe_key, registrable_domain,
    normalize_text, to_row, from_row,
)


def _posting(**kw):
    base = dict(source="jobspy", signal_type="job_posting", company="Acme, Inc.",
                signal_url="u", captured_date="2026-06-16", title="AI Engineer")
    base.update(kw)
    return HiringSignal(**base)


def test_columns_match_dataclass_fields():
    assert COLUMNS[:5] == ["source", "signal_type", "company", "signal_url", "captured_date"]
    assert "dedupe_key" in COLUMNS and "description" in COLUMNS


def test_registrable_domain_strips_scheme_www_path():
    assert registrable_domain("http://www.Foo.com/x") == "foo.com"
    assert registrable_domain("") == ""


def test_dedupe_key_job_posting_uses_company_and_title():
    assert compute_dedupe_key(_posting()) == "acme::ai engineer"


def test_dedupe_key_company_level_prefers_domain_then_name():
    yc = HiringSignal(source="yc", signal_type="yc_batch_listing", company="Acme, Inc.",
                      signal_url="u", captured_date="2026-06-16", domain="acme.ai")
    assert compute_dedupe_key(yc) == "acme.ai"
    yc.domain = ""
    assert compute_dedupe_key(yc) == "acme"


def test_to_row_from_row_roundtrip():
    s = _posting(description="x")
    s.dedupe_key = compute_dedupe_key(s)
    row = to_row(s)
    assert list(row.keys()) == COLUMNS
    assert from_row(row) == s
```

- [ ] **Step 2: Run → fail** — `python -m pytest tests/test_contract.py -q` → `ModuleNotFoundError: lib.contract`.

- [ ] **Step 3: Implement**

```python
"""
Source-agnostic discovery contract. Every adapter emits HiringSignal records; the
core pipeline (dedupe, filter, enrich, draft) only ever touches this shape. No
source-specific fields leak past here.
"""
import re
from dataclasses import dataclass, asdict, fields
from typing import Protocol
from urllib.parse import urlparse

_SUFFIXES = {"inc", "llc", "ltd", "co", "corp", "incorporated", "company"}


@dataclass
class HiringSignal:
    # required — every adapter sets these
    source: str
    signal_type: str
    company: str
    signal_url: str
    captured_date: str
    # optional — adapters fill what they have, else ""
    domain: str = ""
    title: str = ""
    track_hint: str = ""
    location: str = ""
    is_remote: str = ""
    date_posted: str = ""
    job_type: str = ""
    salary: str = ""
    description: str = ""
    headcount: str = ""
    founded: str = ""
    people: str = ""
    raw_notes: str = ""
    dedupe_key: str = ""


COLUMNS = [f.name for f in fields(HiringSignal)]


@dataclass
class DiscoveryQuery:
    tracks: list
    locations: list
    remote: bool = True
    hours_old: int = 168
    limit: int = 100


class SourceAdapter(Protocol):
    name: str
    def fetch(self, query: "DiscoveryQuery") -> list: ...


def registrable_domain(url):
    if not url:
        return ""
    s = url.strip().lower()
    if "//" not in s:
        s = "//" + s
    host = (urlparse(s).netloc or "").split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def normalize_text(value):
    cleaned = re.sub(r"[^a-z0-9 ]", " ", (value or "").lower())
    return " ".join(t for t in cleaned.split() if t not in _SUFFIXES)


def compute_dedupe_key(signal):
    """Source-aware (spec §2.3)."""
    if signal.signal_type == "job_posting":
        return f"{normalize_text(signal.company)}::{normalize_text(signal.title)}"
    return signal.domain or normalize_text(signal.company)


def to_row(signal):
    return asdict(signal)


def from_row(row):
    return HiringSignal(**{k: row.get(k, "") for k in COLUMNS})
```

- [ ] **Step 4: Run → pass** — `python -m pytest tests/test_contract.py -q` → 5 passed.

- [ ] **Step 5: Commit**

```bash
git add lib/contract.py tests/test_contract.py && git commit -m "feat: HiringSignal contract + source-aware dedupe"
```

---

## Task 4: `lib/discovery.py` — core with shared seen-store (TDD)

Implements the V2 must-fix: append, never clobber; dedupe against `outputs/seen.csv`.

**Files:** Create `lib/discovery.py`; Test `tests/test_discovery.py`.

- [ ] **Step 1: Write the failing tests**

```python
import csv
from lib.contract import HiringSignal, compute_dedupe_key
from lib import discovery


def _sig(company, source="yc", stype="yc_batch_listing", domain=""):
    s = HiringSignal(source=source, signal_type=stype, company=company,
                     signal_url="u", captured_date="2026-06-16", domain=domain)
    s.dedupe_key = compute_dedupe_key(s)
    return s


def test_filter_new_drops_seen_and_intra_batch_dupes():
    a, b, a2 = _sig("Acme", domain="acme.ai"), _sig("Beta", domain="beta.io"), _sig("Acme", domain="acme.ai")
    new = discovery.filter_new([a, b, a2], seen_keys={"beta.io"})
    assert [s.company for s in new] == ["Acme"]


def test_append_signals_appends_without_clobbering(tmp_path):
    p = tmp_path / "signals.csv"
    discovery.append_signals([_sig("Acme", domain="acme.ai")], path=p)
    discovery.append_signals([_sig("Beta", domain="beta.io")], path=p)
    with open(p) as f:
        rows = list(csv.DictReader(f))
    assert [r["company"] for r in rows] == ["Acme", "Beta"]


def test_run_discovery_writes_only_new(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "OUT", tmp_path)
    monkeypatch.setattr(discovery, "SIGNALS", tmp_path / "signals.csv")
    monkeypatch.setattr(discovery, "SEEN", tmp_path / "seen.csv")

    class FakeAdapter:
        name = "fake"
        def __init__(self, sigs): self._sigs = sigs
        def fetch(self, query): return list(self._sigs)

    first = discovery.run_discovery(FakeAdapter([_sig("Acme", domain="acme.ai")]), None, "2026-06-16")
    second = discovery.run_discovery(FakeAdapter([_sig("Acme", domain="acme.ai"),
                                                  _sig("Beta", domain="beta.io")]), None, "2026-06-17")
    assert [s.company for s in first] == ["Acme"]
    assert [s.company for s in second] == ["Beta"]
```

- [ ] **Step 2: Run → fail** — `ModuleNotFoundError: lib.discovery`.

- [ ] **Step 3: Implement**

```python
"""
Source-agnostic discovery core. Runs any SourceAdapter, dedupes against the shared
seen-store, and appends new signals (never clobbers).
"""
import csv
from pathlib import Path

from lib.contract import COLUMNS, compute_dedupe_key, to_row

OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"
SEEN = OUT / "seen.csv"
SEEN_COLUMNS = ["dedupe_key", "company", "source", "first_seen"]


def load_seen(path=None):
    path = Path(path or SEEN)
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        return {r["dedupe_key"] for r in csv.DictReader(f)}


def filter_new(signals, seen_keys):
    new, batch = [], set()
    for s in signals:
        k = s.dedupe_key
        if k and k not in seen_keys and k not in batch:
            new.append(s)
            batch.add(k)
    return new


def append_signals(signals, path=None):
    path = Path(path or SIGNALS)
    path.parent.mkdir(exist_ok=True)
    exists = path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if not exists:
            w.writeheader()
        for s in signals:
            w.writerow(to_row(s))
    return path


def record_seen(signals, captured_date, path=None):
    path = Path(path or SEEN)
    path.parent.mkdir(exist_ok=True)
    exists = path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SEEN_COLUMNS)
        if not exists:
            w.writeheader()
        for s in signals:
            w.writerow({"dedupe_key": s.dedupe_key, "company": s.company,
                        "source": s.source, "first_seen": captured_date})


def run_discovery(adapter, query, captured_date):
    signals = adapter.fetch(query)
    for s in signals:
        s.dedupe_key = compute_dedupe_key(s)
    new = filter_new(signals, load_seen())
    append_signals(new)
    record_seen(new, captured_date)
    return new
```

- [ ] **Step 4: Run → pass** — 3 passed.

- [ ] **Step 5: Commit**

```bash
git add lib/discovery.py tests/test_discovery.py && git commit -m "feat: discovery core with append-only shared seen-store"
```

---

## Task 5: `lib/sources/yc.py` — YC adapter via yc-oss (TDD + smoke)

**Files:** Create `lib/sources/yc.py`; Test `tests/test_yc.py`.

- [ ] **Step 1: Write the failing tests**

```python
import json
from pathlib import Path
from lib.contract import compute_dedupe_key
from lib.sources.yc import YCAdapter

_FIX = Path(__file__).parent / "fixtures" / "yc_sample.json"


def test_normalize_maps_yc_oss_fields():
    rec = {"name": "Stormy", "slug": "stormy", "website": "https://stormy.ai",
           "batch": "Summer 2025", "team_size": 5, "all_locations": "San Francisco, CA, USA",
           "one_liner": "AI social marketing", "long_description": "Stormy builds ...",
           "isHiring": True, "url": "https://www.ycombinator.com/companies/stormy",
           "tags": ["AI", "Marketing"]}
    s = YCAdapter.normalize(rec, "2026-06-16")
    assert s.source == "yc" and s.signal_type == "yc_batch_listing"
    assert s.company == "Stormy" and s.domain == "stormy.ai"
    assert s.location == "San Francisco, CA, USA" and s.headcount == "5"
    assert s.signal_url == "https://www.ycombinator.com/companies/stormy"
    assert "Summer 2025" in s.raw_notes and "hiring" in s.raw_notes
    assert s.description.startswith("Stormy builds")


def test_fetch_filters_by_team_size_and_hiring(monkeypatch):
    recs = [{"name": "Small", "website": "small.ai", "team_size": 5, "isHiring": True, "slug": "small"},
            {"name": "Big", "website": "big.ai", "team_size": 80, "isHiring": True, "slug": "big"},
            {"name": "Quiet", "website": "quiet.ai", "team_size": 4, "isHiring": False, "slug": "quiet"}]
    adapter = YCAdapter("summer-2025", max_team_size=15, hiring_only=True)
    monkeypatch.setattr(adapter, "_fetch_raw", lambda: recs)

    class Q: limit = 50
    out = adapter.fetch(Q())
    assert [s.company for s in out] == ["Small"]  # Big too large; Quiet not hiring


def test_normalize_over_fixture_yields_yc_signals():
    recs = json.loads(_FIX.read_text())
    sigs = [YCAdapter.normalize(r, "2026-06-16") for r in recs]
    assert sigs and all(s.signal_type == "yc_batch_listing" for s in sigs)
    for s in sigs:
        s.dedupe_key = compute_dedupe_key(s)
        assert s.dedupe_key
```

- [ ] **Step 2: Run → fail** — `ModuleNotFoundError: lib.sources.yc`.

- [ ] **Step 3: Implement**

```python
"""
YC source adapter. Reads YC company data from the maintained yc-oss/api static JSON
(no auth/key, updated daily), filters to small and (optionally) actively-hiring
companies, and emits HiringSignal records (signal_type="yc_batch_listing").
Discovery only.

CLI:
    python -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 50
    python -m lib.sources.yc --batch summer-2025 --hiring-only --max-team-size 15
"""
import argparse
from datetime import date

import requests

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery

YC_OSS_BATCH_URL = "https://yc-oss.github.io/api/batches/{batch}.json"


class YCAdapter:
    name = "yc"

    def __init__(self, batch, max_team_size=15, hiring_only=False, captured_date=None):
        self.batch = batch
        self.max_team_size = max_team_size
        self.hiring_only = hiring_only
        self.captured_date = captured_date or date.today().isoformat()

    @staticmethod
    def normalize(rec, captured_date):
        slug = rec.get("slug", "")
        tags = rec.get("tags") if isinstance(rec.get("tags"), list) else []
        return HiringSignal(
            source="yc",
            signal_type="yc_batch_listing",
            company=rec.get("name", ""),
            signal_url=rec.get("url")
            or (f"https://www.ycombinator.com/companies/{slug}" if slug else ""),
            captured_date=captured_date,
            domain=registrable_domain(rec.get("website", "")),
            location=rec.get("all_locations", ""),
            headcount=str(rec.get("team_size", "")),
            description=rec.get("long_description", "") or rec.get("one_liner", ""),
            raw_notes=" | ".join(p for p in [
                rec.get("batch", ""),
                rec.get("one_liner", ""),
                "hiring" if rec.get("isHiring") else "",
                "|".join(tags[:6]),
            ] if p),
        )

    def _fetch_raw(self):
        r = requests.get(YC_OSS_BATCH_URL.format(batch=self.batch), timeout=30)
        r.raise_for_status()
        return r.json()

    def fetch(self, query):
        out = []
        for rec in self._fetch_raw():
            ts = rec.get("team_size") or 0
            if self.max_team_size and isinstance(ts, int) and ts > self.max_team_size:
                continue
            if self.hiring_only and not rec.get("isHiring"):
                continue
            out.append(self.normalize(rec, self.captured_date))
            if len(out) >= query.limit:
                break
        return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Pull YC companies from yc-oss/api → signals.csv")
    ap.add_argument("--batch", required=True, help="batch slug, e.g. summer-2025")
    ap.add_argument("--max-team-size", type=int, default=15)
    ap.add_argument("--hiring-only", action="store_true")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    adapter = YCAdapter(args.batch, args.max_team_size, args.hiring_only)
    query = DiscoveryQuery(tracks=[], locations=[], limit=args.limit)
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (yc): {len(new)} new signals -> outputs/signals.csv")
```

- [ ] **Step 4: Run → pass** — `python -m pytest tests/test_yc.py -q` → 3 passed.

- [ ] **Step 5: Live smoke run** (no key needed)

`python -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 10`
Expected: `[1] DISCOVER (yc): N new signals -> outputs/signals.csv` (N ≥ 1). Open `outputs/signals.csv`: 19-column header, `domain`/`dedupe_key` populated, `headcount` ≤ 15, `location` present. Re-run → `0 new signals` (seen-store works).

> A 404 means the batch slug is wrong — check available slugs at `https://yc-oss.github.io/api/` (e.g. `winter-2026`, `spring-2026`).

- [ ] **Step 6: Commit**

```bash
git add lib/sources/yc.py tests/test_yc.py && git commit -m "feat: YC adapter via yc-oss → HiringSignal through discovery core"
```

---

## Task 6: Write `1-sources.md`

**Files:** Modify `1-sources.md` (full rewrite of the file renamed in Task 1).

- [ ] **Step 1: Write the document**

````markdown
# 1 — Sources (Discovery / Stage [1])

Discovery is **source-agnostic**: every source is an adapter emitting `HiringSignal`
records into one append-only `outputs/signals.csv`. The core never knows which source
a row came from. **Use maintained data sources, not hand-rolled scrapers** — adapters
only do thin normalization into the contract.

## The contract (`lib/contract.py`)

`HiringSignal` — required: `source, signal_type, company, signal_url, captured_date`;
optional (filled when known): `domain, title, track_hint, location, is_remote,
date_posted, job_type, salary, description, headcount, founded, people, raw_notes,
dedupe_key`. Adding a field here updates every source and stage at once.

A source is a class with `name` + `fetch(query: DiscoveryQuery) -> list[HiringSignal]`.
Source-specific knobs live on the adapter instance; `DiscoveryQuery` carries only the
common params (`tracks, locations, remote, hours_old, limit`).

## Seen-store + dedupe (`lib/discovery.py`)

`run_discovery` computes each `dedupe_key`, drops any already in `outputs/seen.csv`,
**appends** the rest to `signals.csv`, and records their keys. Re-running is safe and
idempotent — each run surfaces only what's new.

`dedupe_key` is **source-aware**: job postings → normalized `company` + normalized
`title`; company-level signals (YC) → `domain`, fallback normalized company name.

## YC adapter (`lib/sources/yc.py`) — via `yc-oss/api`

Reads `yc-oss/api`, a maintained static-JSON mirror of YC's directory on GitHub Pages:
**no auth, no key, no rate limits, updated daily.** Emits `yc_batch_listing` signals
(company-level; `title` empty — YC has no role text, but `long_description` and
`all_locations` are populated, and `isHiring` flags real intent).

```bash
python -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 50
python -m lib.sources.yc --batch summer-2025 --hiring-only --max-team-size 15
```

- **Pick the batch slug yourself** (judgment) — check the current newest at
  `https://yc-oss.github.io/api/` (e.g. `winter-2026`, `spring-2026`). The thin client
  never guesses it.
- **`--hiring-only`** filters to `isHiring=true` — stronger hiring intent than a bare
  batch listing.
- **`--max-team-size`** (default 15) filters client-side to small teams.
- Endpoints: `…/batches/<slug>.json`, `…/companies/hiring.json`, `…/companies/all.json`.
  Founders/open-jobs are not in the batch file (a per-company `api` URL has more) —
  deferred.

## Later adapters

- **HN** (`lib/sources/hn.py`, Plan 3) — official HN API → `hn_whoishiring_post` signals with real `title`/`description`/`role_hint`.
- **JobSpy** (`lib/sources/jobspy.py`, Plan 4) — `python-jobspy` library → `job_posting` signals across boards (Indeed/Google/ZipRecruiter first). Where the two-layer filter (`2-filtering.md`) earns its keep.
````

- [ ] **Step 2: Verify + commit**

`python -c "t=open('1-sources.md').read(); assert 'HiringSignal' in t and 'yc-oss' in t and 'dedupe_key' in t; print('ok')"` → `ok`. Confirm the field list matches `lib.contract.COLUMNS`.

```bash
git add 1-sources.md && git commit -m "docs: 1-sources.md — contract, seen-store, dedupe, yc-oss pull"
```

---

## Task 7: Write `2-filtering.md`

The judgment doc, applied by a signed-in coding agent (no API). For Plan 1 it carries the **YC company-level fit criteria** plus the **Layer-2 anchor mechanism** + seed anchors. Layer 1 (scripts, JobSpy-only) is a forward reference.

**Files:** Create `2-filtering.md`.

- [ ] **Step 1: Write the document**

````markdown
# 2 — Filtering & Fit (Stage [2])

Two tracks: **`ai_eng`** (AI / agent-adjacent generalist) and **`gtm_eng`** (sales /
growth-adjacent). Run per `--track`. Output: `outputs/<track>/signals-filtered.csv`
with `track, kept, cut_reason, fit_label, matched_anchor, fit_reason`; rejects →
`outputs/rejected.csv`. Enrich + draft top-down `strong → possible → edge` to the cap.

**Dominant axis (everywhere):** weight **core-function fit to my actual strengths**
(AI/agent-eng primary; GTM growth-systems secondary) most heavily — strong peripheral
signals (stage, visa, remote) don't rescue a core mismatch.

## Layer 1 — deterministic scripts (`lib/filters/`, JobSpy postings only)

Built in Plan 4. On a posting's `title`+`description`: reject hard ceilings
(`floor ≥ 3 yrs required`, clean-senior titles), demote near-ceilings / `Manager` /
`Lead`-as-seniority (protect "lead generation"), boost early-career terms, sort
boost→neutral→demote. **YC signals have no `description` and bypass Layer 1.**

## Layer 2 — anchor classification (this doc, in-session agent)

Instruction (the whole prompt): *For each surviving posting, compare it to the anchors
for its track; assign the nearest label `strong`/`possible`/`edge`; **reject** anything
a clear notch below EDGE. Judge on the dimensions in each `why:` (stage, seniority,
generalist, core-fit, location), not surface wording. Weight core-function fit to my
strengths most heavily.* Then apply gates: **track** (cut keyword-dragged non-fits),
**location** (SF Bay or genuinely remote-eligible), **soft-ceiling** (PhD/clearance/
"deep expertise"/senior-in-prose the regex missed). Record `matched_anchor`+`fit_reason`.

### Track: ai_eng
#### STRONG — loomAI · AI Innovation Associate (contract-to-hire)
> Founder-led AI platform/advisory. "Part builder, experimenter, storyteller." Build
> AI demos, agentic workflows, PoCs (internal+client). Build w/ LLMs/APIs/no-code.
> "Recent grads & early-career encouraged — hire for potential, not pedigree." Remote US.
why: early/founder-led · core = agentic workflows + AI demos (direct match) · generalist ·
explicit early-career, no YOE floor · remote US/OPT  → ceiling of "strong"

#### EDGE (reject boundary) — *backfill from a real run* (an ai_eng role just barely
acceptable: a notch more senior/specialist and it would be rejected).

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
````

- [ ] **Step 2: Verify + commit**

`python -c "t=open('2-filtering.md').read(); assert 'STRONG' in t and 'EDGE' in t and 'loomAI' in t and 'Socure' in t and 'core-function fit' in t; print('ok')"` → `ok`.

```bash
git add 2-filtering.md && git commit -m "docs: 2-filtering.md — tracks, Layer-2 anchors, YC fit criteria"
```

---

## Task 8: End-to-end verification (no key)

- [ ] **Step 1: Full suite** — `python -m pytest -q` → 11 pass (5 contract + 3 discovery + 3 yc).
- [ ] **Step 2: Real discovery** — `python -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 25` → `signals.csv` with deduped rows, 19 columns, `headcount` ≤ 15, `location` populated.
- [ ] **Step 3: Idempotency** — re-run the exact command → `0 new signals`.
- [ ] **Step 4: Classifiable** — apply `2-filtering.md`'s YC company-level criteria to 2–3 rows: assign `track_hint` + `fit_label` from `description`/`location`/`headcount`/`raw_notes`. Confirm the data supports it.
- [ ] **Step 5: Repo hygiene** — `git status` clean; `git check-ignore outputs/signals.csv outputs/seen.csv GTM.docx` echoes all three.

---

## Done criteria

- `python -m pytest -q` green (11 tests).
- `python -m lib.sources.yc --batch <slug> ...` pulls a YC batch from `yc-oss/api` (no key) into a deduped, append-only `outputs/signals.csv`; re-runs surface only new companies.
- `1-sources.md` + `2-filtering.md` in place; sales-kit files gone; brief at `docs/`; Apollo ref parked; resume + profile gitignored.

**Next — Plan 2 (Enrichment + Drafting):** `apollo_client.py` → enrichment-only, parse `GTM.docx` → `career_profile.yaml` (incl. the `ai_eng` summary), `3-enrichment.md`, `4-note-framework.md`, `draft_client.py` — completing YC→draft end-to-end with per-person reconciliation and the cap-25 draft-only guardrail.
