# Ashby Direct-API Pivot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Replace the broken Apify-actor pull in `lib/sources/ashby_jobs.py` with a free, direct pull of Ashby's public posting API over a maintained slug list, gated by a 7-day recency window and the track title regex.

**Architecture:** New `lib/sources/ashby_slugs.py` supplies ~3,161 Ashby slugs from a maintained OSS list. `AshbyJobsAdapter.fetch()` fans those slugs out over a thread pool, GETs each board's free public API, then keeps `isListed` + recent (`publishedAt ≥ now−hours_old`) + title-matching jobs and normalizes them. Downstream (dedupe/append/Layer-1/2) is unchanged.

**Tech Stack:** Python 3, `requests`, `concurrent.futures`, `python-dotenv`, `pytest`. No Apify, no auth, $0.

**Reference:** `docs/superpowers/specs/2026-07-13-ashby-direct-api-revision.md` (field mapping, CLI, limitations).

## Global Constraints

- `python3` / `pip3` only. Tests: `python3 -m pytest -q`.
- Use `requests`, never `urllib`.
- Source-agnostic Stage 1: adapters only normalize into `HiringSignal`; no enrichment. Ashby-absent fields (`domain`, `headcount`, `founded`, `people`) stay `""`. `company` = the queried slug.
- `source="ashby_jobs"`, `signal_type="job_posting"`.
- Recency default = `hours_old=168` (7 days), honoring `DiscoveryQuery.hours_old`.
- DRY / YAGNI / TDD. Keep the existing `TRACK_DEFAULT_KEYWORD` / `BROAD_SUFFIX` / `build_keyword`.

---

### Task 1: Ashby slug loader

**Files:**
- Create: `lib/sources/ashby_slugs.py`
- Create: `tests/test_ashby_slugs.py`

**Interfaces:**
- Produces: `load_slugs(url: str = SLUGS_URL, timeout: int = 30) -> list[str]` — lowercased, de-duplicated, non-empty slugs; a small bundled fallback list on any failure.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_ashby_slugs.py`:

```python
import lib.sources.ashby_slugs as slugmod
from lib.sources.ashby_slugs import load_slugs, _FALLBACK


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code != 200:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_load_slugs_normalizes_and_dedupes(monkeypatch):
    monkeypatch.setattr(slugmod.requests, "get",
                        lambda url, timeout: _Resp(["Ramp", "ramp", " Linear ", "", "notion"]))
    out = load_slugs()
    assert out == ["ramp", "linear", "notion"]


def test_load_slugs_falls_back_on_error(monkeypatch):
    def boom(url, timeout):
        raise RuntimeError("network down")
    monkeypatch.setattr(slugmod.requests, "get", boom)
    assert load_slugs() == list(_FALLBACK)
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_ashby_slugs.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.sources.ashby_slugs'`.

- [ ] **Step 3: Create the loader**

Create `lib/sources/ashby_slugs.py`:

```python
"""
Ashby company-slug universe. Fetches a maintained OSS list of Ashby board slugs — the
replacement for the (now-dead) per-actor discovery feed — so the direct-API adapter can
pull every Ashby board itself.
"""
import requests

SLUGS_URL = (
    "https://raw.githubusercontent.com/Feashliaa/job-board-aggregator/"
    "main/data/ashby_companies.json"
)
# Small bundled fallback so a source outage never zeroes discovery.
_FALLBACK = ["ramp", "linear", "vanta", "posthog", "notion"]


def load_slugs(url=SLUGS_URL, timeout=30):
    """Return Ashby board slugs (lowercased, unique, non-empty).

    Falls back to a small bundled list on any fetch/parse failure.
    """
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return list(_FALLBACK)
    raw = data if isinstance(data, list) else data.get("companies", [])
    seen, out = set(), []
    for s in raw:
        s = str(s).strip().lower()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out or list(_FALLBACK)
```

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m pytest tests/test_ashby_slugs.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/ashby_slugs.py tests/test_ashby_slugs.py
git commit -m "feat: Ashby slug loader (maintained OSS company universe)"
```

---

### Task 2: Rewrite the adapter for the direct public API

Replace the Apify-actor internals of `lib/sources/ashby_jobs.py` with the direct pull.
Keep `TRACK_DEFAULT_KEYWORD`, `BROAD_SUFFIX`, `build_keyword`, and the `source`/`signal_type`.
Rewrite `tests/test_ashby_jobs.py` for the new shape (the old actor-based tests are removed).

**Files:**
- Rewrite: `lib/sources/ashby_jobs.py`
- Rewrite: `tests/test_ashby_jobs.py`

**Interfaces:**
- Consumes: `lib.sources.ashby_slugs.load_slugs` (Task 1).
- Produces: `AshbyJobsAdapter` (name `ashby_jobs`) with `normalize(rec, slug, captured_date, track_hint="")`, `_fetch_board(slug) -> tuple[str, list]`, `fetch(query)`; module `_published_after(published_at, cutoff) -> bool`; `build_keyword(track, title, broad)` unchanged.

- [ ] **Step 1: Write the failing tests (full new file)**

Overwrite `tests/test_ashby_jobs.py` with:

```python
from datetime import datetime, timedelta, timezone

from lib.contract import compute_dedupe_key
from lib.sources.ashby_jobs import (
    AshbyJobsAdapter, build_keyword, _published_after,
    TRACK_DEFAULT_KEYWORD, BROAD_SUFFIX,
)


def _iso_days_ago(n):
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat()


def _job(**overrides):
    base = {
        "id": "abc123",
        "title": "AI Engineer",
        "location": "San Francisco, CA",
        "isRemote": False,
        "isListed": True,
        "employmentType": "FullTime",
        "department": "Engineering",
        "team": "Applied AI",
        "workplaceType": "Hybrid",
        "secondaryLocations": "Remote - US",
        "publishedAt": _iso_days_ago(1),
        "jobUrl": "https://jobs.ashbyhq.com/ramp/abc123",
        "applyUrl": "https://jobs.ashbyhq.com/ramp/abc123/application",
        "descriptionPlain": "Build AI agents for customers.",
        "compensation": {
            "compensationTierSummary": "$150K – $200K • Offers Equity",
            "scrapeableCompensationSalarySummary": "$150K - $200K",
        },
    }
    base.update(overrides)
    return base


# --- normalize ---

def test_normalize_maps_direct_api_job():
    signal = AshbyJobsAdapter.normalize(_job(), "ramp", "2026-07-13", track_hint="ai_eng")
    assert signal.source == "ashby_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "ramp"                       # slug is the company
    assert signal.title == "AI Engineer"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url == "https://jobs.ashbyhq.com/ramp/abc123"
    assert signal.location == "San Francisco, CA"
    assert signal.is_remote == "false"
    assert signal.job_type == "FullTime"
    assert signal.salary == "$150K – $200K • Offers Equity"
    assert signal.description.startswith("Build AI agents")
    assert signal.domain == "" and signal.headcount == "" and signal.people == ""
    assert "Applied AI" in signal.raw_notes and "ramp" in signal.raw_notes
    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "ramp::ai engineer"


def test_normalize_salary_falls_back_to_scrapeable_summary():
    rec = _job(compensation={"scrapeableCompensationSalarySummary": "$120K - $160K"})
    assert AshbyJobsAdapter.normalize(rec, "ramp", "2026-07-13").salary == "$120K - $160K"


def test_normalize_remote_true_and_apply_url_fallback():
    signal = AshbyJobsAdapter.normalize(_job(isRemote=True, jobUrl=""), "ramp", "2026-07-13")
    assert signal.is_remote == "true"
    assert signal.signal_url.endswith("/application")


# --- recency helper ---

def test_published_after():
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    assert _published_after(_iso_days_ago(1), cutoff) is True
    assert _published_after(_iso_days_ago(30), cutoff) is False
    assert _published_after("", cutoff) is False
    assert _published_after("not-a-date", cutoff) is False


# --- keyword resolution ---

def test_build_keyword_default_and_broad_and_override():
    assert build_keyword("ai_eng", None, broad=False) == TRACK_DEFAULT_KEYWORD["ai_eng"]
    assert build_keyword("gtm_eng", None, broad=True) == (
        TRACK_DEFAULT_KEYWORD["gtm_eng"] + BROAD_SUFFIX["gtm_eng"])
    assert build_keyword("ai_eng", "forward deployed", broad=True) == "forward deployed"


# --- fetch ---

def _adapter(**kw):
    kw.setdefault("keyword", TRACK_DEFAULT_KEYWORD["ai_eng"])
    kw.setdefault("hours_old", 168)
    kw.setdefault("captured_date", "2026-07-13")
    kw.setdefault("track_hint", "ai_eng")
    kw.setdefault("slugs", ["ramp"])
    return AshbyJobsAdapter(**kw)


class _Q:
    limit = 100


def test_fetch_keeps_recent_titled_listed_jobs(monkeypatch):
    adapter = _adapter()
    board = ("ramp", [
        _job(title="AI Engineer"),                              # keep
        _job(title="Senior Chef", id="x2"),                     # cut: title
        _job(title="ML Engineer", id="x3", isListed=False),     # cut: unlisted
        _job(title="Applied AI Engineer", id="x4", publishedAt=_iso_days_ago(40)),  # cut: stale
    ])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    out = adapter.fetch(_Q())
    assert [s.title for s in out] == ["AI Engineer"]
    assert out[0].company == "ramp"
    assert out[0].track_hint == "ai_eng"


def test_fetch_truncates_to_limit(monkeypatch):
    adapter = _adapter(max_results=2)
    board = ("ramp", [_job(title="AI Engineer", id=str(i)) for i in range(5)])
    monkeypatch.setattr(adapter, "_fetch_board", lambda slug: board)
    assert len(adapter.fetch(_Q())) == 2


def test_fetch_board_handles_non_200(monkeypatch):
    import lib.sources.ashby_jobs as mod

    class _R:
        status_code = 404
        def json(self): return {"jobs": [_job()]}
    monkeypatch.setattr(mod.requests, "get", lambda url, timeout: _R())
    adapter = _adapter()
    assert adapter._fetch_board("ghost") == ("ghost", [])
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: FAIL — `ImportError: cannot import name '_published_after'` (old actor-based module).

- [ ] **Step 3: Rewrite the adapter (full file)**

Overwrite `lib/sources/ashby_jobs.py` with:

```python
"""
Ashby all-companies source adapter. Pulls Ashby's free public posting API directly over a
maintained slug list (lib/sources/ashby_slugs), keeps recent + title-matching postings, and
emits role-level HiringSignal records. No auth, no Apify.

CLI:
    python3 -m lib.sources.ashby_jobs --track ai_eng --limit 50
    python3 -m lib.sources.ashby_jobs --track gtm_eng --hours-old 336 --limit 50
    python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 100
    python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
"""
import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery
from lib.discovery import run_discovery
from lib.sources.ashby_slugs import load_slugs

load_dotenv()

POSTING_API = "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"

TRACK_DEFAULT_KEYWORD = {
    "ai_eng": (
        r"\bAI\b|artificial intelligence|\bML\b|machine learning|\bLLM\b|"
        r"gen.?ai|agentic|\bagent\b|applied ai|forward deployed|\bFDE\b"
    ),
    "gtm_eng": (
        r"gtm|go.?to.?market|growth|revops|rev ops|revenue operations|"
        r"sales engineer|solutions engineer|developer relations|devrel|"
        r"developer advocate|lifecycle|demand gen"
    ),
}

BROAD_SUFFIX = {
    "ai_eng": (
        r"|founding engineer|member of technical staff|\bMTS\b|"
        r"solutions engineer|full.?stack|software engineer"
    ),
    "gtm_eng": (
        r"|product manager|\bPM\b|marketing|business development|\bBDR\b|\bSDR\b"
    ),
}


def _str(value):
    return "" if value is None else str(value)


def _date_prefix(value):
    return _str(value)[:10] if value else ""


def _published_after(published_at, cutoff):
    """True if the ISO publishedAt is >= cutoff (tz-aware). Missing/unparseable -> False."""
    if not published_at:
        return False
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt >= cutoff


def build_keyword(track, title, broad):
    """Resolve the title-match regex: --title overrides; else track default (+broad suffix)."""
    if title:
        return title
    base = TRACK_DEFAULT_KEYWORD.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


class AshbyJobsAdapter:
    name = "ashby_jobs"

    def __init__(self, keyword="", hours_old=168, max_results=None, captured_date=None,
                 track_hint="", slugs=None, max_slugs=0, concurrency=16, timeout=20):
        self.pattern = re.compile(keyword, re.I) if keyword else None
        self.hours_old = hours_old
        self.max_results = max_results
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.slugs = slugs           # injectable for tests; else loaded lazily
        self.max_slugs = max_slugs
        self.concurrency = concurrency
        self.timeout = timeout

    @staticmethod
    def normalize(rec, slug, captured_date, track_hint=""):
        comp = rec.get("compensation") or {}
        is_remote_val = rec.get("isRemote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            slug,
            rec.get("department"),
            rec.get("team"),
            rec.get("workplaceType"),
            rec.get("secondaryLocations"),
            rec.get("id"),
        ] if p)
        return HiringSignal(
            source="ashby_jobs",
            signal_type="job_posting",
            company=_str(slug),
            signal_url=_str(rec.get("jobUrl") or rec.get("applyUrl")),
            captured_date=captured_date,
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=_str(rec.get("location")),
            is_remote=is_remote,
            date_posted=_date_prefix(rec.get("publishedAt")),
            job_type=_str(rec.get("employmentType")),
            salary=_str(
                comp.get("compensationTierSummary")
                or comp.get("scrapeableCompensationSalarySummary")
            ),
            description=_str(rec.get("descriptionPlain")),
            raw_notes=raw_notes,
        )

    def _fetch_board(self, slug):
        """Return (slug, jobs_list). Any failure -> (slug, [])."""
        url = POSTING_API.format(slug=slug)
        try:
            r = requests.get(url, timeout=self.timeout)
            if r.status_code != 200:
                return slug, []
            return slug, (r.json().get("jobs") or [])
        except Exception:
            return slug, []

    def fetch(self, query):
        hours_old = getattr(query, "hours_old", self.hours_old)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_old)
        limit = self.max_results or getattr(query, "limit", 100)
        slugs = self.slugs if self.slugs is not None else load_slugs()
        if self.max_slugs:
            slugs = slugs[:self.max_slugs]
        with ThreadPoolExecutor(max_workers=self.concurrency) as ex:
            board_results = list(ex.map(self._fetch_board, slugs))
        out = []
        for slug, jobs in board_results:
            for rec in jobs:
                if not rec.get("isListed", True):
                    continue
                if not _published_after(_str(rec.get("publishedAt")), cutoff):
                    continue
                if self.pattern and not self.pattern.search(_str(rec.get("title"))):
                    continue
                out.append(self.normalize(rec, slug, self.captured_date, self.track_hint))
        return out[:limit]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull Ashby jobs across all companies via the public API -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"],
                    help="Project track; sets the default title regex and track_hint.")
    ap.add_argument("--title", default=None,
                    help="Override regex matched against the job title (overrides the track default).")
    ap.add_argument("--broad", action="store_true",
                    help="Append the wider (noisier) title alternation to the track default.")
    ap.add_argument("--hours-old", type=int, default=168,
                    help="Recency window in hours (default 168 = 7 days).")
    ap.add_argument("--max-slugs", type=int, default=0,
                    help="Cap boards fetched (0 = all ~3,161); use for quick/test runs.")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    keyword = build_keyword(args.track, args.title, args.broad)
    if not keyword:
        ap.error("no keyword: pass --track ai_eng|gtm_eng or --title <regex>.")

    adapter = AshbyJobsAdapter(
        keyword=keyword,
        hours_old=args.hours_old,
        max_results=args.limit,
        track_hint=args.track or "",
        max_slugs=args.max_slugs,
    )
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [],
        locations=[],
        hours_old=args.hours_old,
        limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (ashby_jobs): {len(new)} new signals -> outputs/signals.csv")
```

- [ ] **Step 4: Run the Ashby suite**

Run: `python3 -m pytest tests/test_ashby_jobs.py tests/test_ashby_slugs.py -q`
Expected: PASS (all).

- [ ] **Step 5: Verify the CLI wires up (no network)**

Run: `python3 -m lib.sources.ashby_jobs --help`
Expected: usage listing `--track`, `--title`, `--broad`, `--hours-old`, `--max-slugs`, `--limit`.

- [ ] **Step 6: Run the FULL suite**

Run: `python3 -m pytest -q`
Expected: PASS (the `apify_yc_jobs` / `_apify` / layer1 tests are untouched and stay green).

- [ ] **Step 7: Commit**

```bash
git add lib/sources/ashby_jobs.py tests/test_ashby_jobs.py
git commit -m "feat: Ashby adapter pulls the free public API over a slug list (drops Apify)"
```

---

### Task 3: Documentation

**Files:**
- Modify: `1-sources.md`
- Modify: `HANDOFF.md`

- [ ] **Step 1: Rewrite the Ashby section in `1-sources.md`**

Read the existing "## Ashby all-companies adapter" section and replace its body so it
describes the direct-API mechanism (keep the heading). New body:

```markdown
## Ashby all-companies adapter (`lib/sources/ashby_jobs.py`) — via the public API

Cross-company role source for the ATS funnel. Pulls Ashby's **free public posting API**
(`api.ashbyhq.com/posting-api/job-board/{slug}`) directly over a maintained slug list
(`lib/sources/ashby_slugs.py`, ~3,161 companies from a daily-refreshed OSS source). No auth,
no Apify, $0. Concurrent fetch; per board it keeps `isListed` + recent
(`publishedAt` within `--hours-old`, default 168 = 7 days) + title-regex matches, then emits
`job_posting` signals with `source=ashby_jobs`.

The net is **topic-based, not function-based**: `--track ai_eng`/`gtm_eng` set a default
title regex spanning all departments (best-fit roles are often non-engineering, e.g.
"AI Innovation Associate"). `--broad` widens recall; `--title` overrides. Ashby's API returns
no org name, so `company` is the Ashby **slug** (Stage 3 resolves the real entity); and no
company metadata, so `headcount`/`founded`/`people` are blank.

​```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --limit 50
python3 -m lib.sources.ashby_jobs --track gtm_eng --hours-old 336 --limit 50
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 100
​```
```

(Write clean triple-backtick fences — the ​``` markers above carry a stray leading character
from the plan; use plain ```` ``` ````.)

- [ ] **Step 2: Update `HANDOFF.md`**

Replace the `ashby_jobs.py` bullet in the Stage-1 list with:

```markdown
- `lib/sources/ashby_jobs.py` — Ashby all-companies role source via the **free public posting
  API** over a maintained slug list (`lib/sources/ashby_slugs.py`, ~3,161 companies). Recency
  gate (`--hours-old`, default 7 days) + topic title regex. No Apify/auth/cost. (Pivoted from
  a broken Apify actor — see `docs/superpowers/specs/2026-07-13-ashby-direct-api-revision.md`.)
```

- [ ] **Step 3: Commit**

```bash
git add 1-sources.md HANDOFF.md
git commit -m "docs: Ashby source now uses the free public API over a slug list"
```

---

### Task 4: Live calibration run (human checkpoint — free)

Now free (no Apify). Verifies the real end-to-end pull and locks the regexes from real titles.

- [ ] **Step 1: Quick slice for `ai_eng`**

Run:
```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 150 --limit 60
```
Expected: `[1] DISCOVER (ashby_jobs): N new signals -> outputs/signals.csv`, N ≥ 0, no errors.

- [ ] **Step 2: Inspect the real titles + freshness**

Run:
```bash
python3 -c "import csv; rows=[r for r in csv.DictReader(open('outputs/signals.csv')) if r['source']=='ashby_jobs']; [print(r['date_posted'], '|', r['company'], '|', r['title'], '|', r['is_remote']) for r in rows]"
```
Check: titles are genuinely AI-adjacent; `date_posted` within the last 7 days; `company` is
the slug; `location`/`is_remote`/`salary` populated as mapped.

- [ ] **Step 3: Tune and lock the defaults**

If titles reveal missed variants or noise, edit `TRACK_DEFAULT_KEYWORD` / `BROAD_SUFFIX` in
`lib/sources/ashby_jobs.py`. Re-run for `gtm_eng`
(`--track gtm_eng --broad --max-slugs 150 --limit 60`). The `build_keyword` tests assert
against the constants, so they stay green after tuning: `python3 -m pytest tests/test_ashby_jobs.py -q`.

- [ ] **Step 4: Commit any tuning**

```bash
git add lib/sources/ashby_jobs.py
git commit -m "chore: lock Ashby title regexes from calibration run"
```

---

## Self-Review Notes (author checklist — verified)

- **Spec coverage:** slug loader (T1), direct concurrent fetch + isListed/recency/title filter
  + normalize remap + CLI `--hours-old`/`--max-slugs` (T2), docs (T3), calibration (T4). Recency
  honors `hours_old`; `company`=slug; salary from `compensation` object; Ashby-absent fields blank.
- **Placeholder scan:** none; full code + exact commands in every code step.
- **Type consistency:** `load_slugs` (T1) consumed in T2's `fetch`; `_published_after`,
  `normalize(rec, slug, …)`, `_fetch_board -> (slug, list)` defined and used consistently in T2.
```
