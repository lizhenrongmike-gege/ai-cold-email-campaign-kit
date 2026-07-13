# Ashby ATS Source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Ashby as a role-level Stage-1 discovery source that title-searches across all Ashby companies via a maintained Apify actor, emitting normalized `HiringSignal` rows that flow through the existing filter unchanged.

**Architecture:** Purely additive. Extract the shared Apify HTTP call into `lib/sources/_apify.py`, add a new `AshbyJobsAdapter` in `lib/sources/ashby_jobs.py` (a structural twin of `apify_yc_jobs.py`), and make two small `lib/filters/layer1.py` edits so Ashby rows filter correctly. No changes to `contract.py`, `discovery.py`, or `filtering.py`.

**Tech Stack:** Python 3 (`python3`/`pip3` only), `requests`, `python-dotenv`, `pytest`. Apify actor `deadlyaccurate~ashby-jobs-scraper` (pay-per-event, free-plan-compatible).

## Global Constraints

- **`python3` / `pip3` only** — there is no `python`/`pip` on this machine.
- **Use `requests`, never stdlib `urllib`** — `urllib` SSL cert-verify fails in this env.
- **Source-agnostic Stage 1** — adapters only normalize into `HiringSignal`; no lookups, no enrichment, no source-specific fields leak downstream.
- **No secrets in output/logs/chat** — `APIFY_API_TOKEN` loads from `.env` only; never print it or place it in a URL.
- **DRY / YAGNI / TDD** — test-first; the two Apify adapters share one HTTP helper.
- **Draft-only, discovery-only** — this source never sends and never enriches.
- **Run tests with:** `python3 -m pytest -q`.

---

### Task 1: Extract shared Apify helper and repoint the YC adapter

Refactor only — behavior is identical afterward. `apify_yc_jobs.py` currently owns the
`run-sync-get-dataset-items` HTTP call; move it to `lib/sources/_apify.py` so the new Ashby
adapter can reuse it. Because `requests.post` moves modules, the existing
`test_run_actor_*` monkeypatch target must move with it.

**Files:**
- Create: `lib/sources/_apify.py`
- Create: `tests/test_apify_helper.py`
- Modify: `lib/sources/apify_yc_jobs.py` (remove inline HTTP, delegate to helper)
- Modify: `tests/test_apify_yc_jobs.py` (repoint one monkeypatch)

**Interfaces:**
- Produces: `lib.sources._apify.run_actor(actor_id: str, run_input: dict, token: str) -> list[dict]` — POSTs to the Apify run-sync endpoint, raises `RuntimeError` on missing token or HTTP error, returns dataset items.

- [ ] **Step 1: Write the failing helper test**

Create `tests/test_apify_helper.py`:

```python
import pytest

from lib.sources._apify import run_actor


def test_run_actor_posts_to_actor_endpoint_with_bearer_token(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"ok": 1}]

    def fake_post(url, params, headers, json, timeout):
        calls.append({"url": url, "params": params, "headers": headers,
                      "json": json, "timeout": timeout})
        return Response()

    monkeypatch.setattr("lib.sources._apify.requests.post", fake_post)

    rows = run_actor("acme~actor", {"maxResults": 1}, "secret-token")

    assert rows == [{"ok": 1}]
    assert calls[0]["url"] == (
        "https://api.apify.com/v2/acts/acme~actor/run-sync-get-dataset-items"
    )
    assert calls[0]["params"] == {"clean": "true"}
    assert calls[0]["headers"] == {"Authorization": "Bearer secret-token"}
    assert "secret-token" not in calls[0]["url"]
    assert "secret-token" not in str(calls[0]["params"])


def test_run_actor_raises_when_token_missing():
    with pytest.raises(RuntimeError):
        run_actor("acme~actor", {}, "")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python3 -m pytest tests/test_apify_helper.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.sources._apify'`.

- [ ] **Step 3: Create the helper**

Create `lib/sources/_apify.py`:

```python
"""
Shared Apify runner. Both Apify-backed source adapters (apify_yc_jobs, ashby_jobs)
POST to the same run-sync endpoint; only actor_id and run_input differ.
"""
import requests

APIFY_BASE = "https://api.apify.com/v2"


def run_actor(actor_id, run_input, token):
    """Run an Apify actor synchronously and return its dataset items.

    Raises RuntimeError on a missing token or a failed run. The token is sent
    only in the Authorization header, never in the URL or query string.
    """
    if not token:
        raise RuntimeError("APIFY_API_TOKEN missing. Add it to .env.")
    url = f"{APIFY_BASE}/acts/{actor_id}/run-sync-get-dataset-items"
    r = requests.post(
        url,
        params={"clean": "true"},
        headers={"Authorization": f"Bearer {token}"},
        json=run_input,
        timeout=180,
    )
    try:
        r.raise_for_status()
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else "unknown"
        detail = e.response.text[:300] if e.response is not None else str(e)
        raise RuntimeError(f"Apify actor run failed: HTTP {status}: {detail}") from None
    data = r.json()
    if isinstance(data, list):
        return data
    return data.get("items", [])
```

- [ ] **Step 4: Run the helper test to verify it passes**

Run: `python3 -m pytest tests/test_apify_helper.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Repoint `apify_yc_jobs.py` to the helper**

In `lib/sources/apify_yc_jobs.py`:

Replace the top imports block:
```python
import requests
from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery
```
with:
```python
from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery
from lib.sources._apify import run_actor
```

Delete the module constant `APIFY_BASE = "https://api.apify.com/v2"` (it now lives in `_apify.py`; keep `APIFY_ACTOR_ID = "parsebird~yc-jobs-scraper"`).

Replace the entire `_run_actor` method:
```python
    def _run_actor(self, run_input):
        if not self.token:
            raise RuntimeError("APIFY_API_TOKEN missing. Add it to .env.")
        url = f"{APIFY_BASE}/acts/{self.actor_id}/run-sync-get-dataset-items"
        r = requests.post(
            url,
            params={"clean": "true"},
            headers={"Authorization": f"Bearer {self.token}"},
            json=run_input,
            timeout=180,
        )
        try:
            r.raise_for_status()
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "unknown"
            detail = e.response.text[:300] if e.response is not None else str(e)
            raise RuntimeError(f"Apify actor run failed: HTTP {status}: {detail}") from None
        data = r.json()
        if isinstance(data, list):
            return data
        return data.get("items", [])
```
with the one-line delegator:
```python
    def _run_actor(self, run_input):
        return run_actor(self.actor_id, run_input, self.token)
```

- [ ] **Step 6: Repoint the YC adapter's HTTP test**

In `tests/test_apify_yc_jobs.py`, inside `test_run_actor_uses_apify_actor_id_and_keeps_token_out_of_url`, change the monkeypatch target from the YC module to the shared helper:

```python
    monkeypatch.setattr("lib.sources._apify.requests.post", fake_post)
```
(The URL assertion `.../acts/parsebird~yc-jobs-scraper/run-sync-get-dataset-items` stays unchanged — actor id is still passed through.)

- [ ] **Step 7: Run the full suite to verify nothing regressed**

Run: `python3 -m pytest -q`
Expected: PASS (all tests, including the whole `test_apify_yc_jobs.py`).

- [ ] **Step 8: Commit**

```bash
git add lib/sources/_apify.py lib/sources/apify_yc_jobs.py tests/test_apify_helper.py tests/test_apify_yc_jobs.py
git commit -m "refactor: extract shared Apify run_actor helper (lib/sources/_apify.py)"
```

---

### Task 2: Ashby adapter — `normalize()` and module scaffold

Build the Ashby adapter's pure normalization first (no network). `normalize()` maps one
actor record to a `HiringSignal`; Ashby-absent fields (`domain`, `headcount`, `founded`,
`people`) stay `""`.

**Files:**
- Create: `lib/sources/ashby_jobs.py`
- Create: `tests/test_ashby_jobs.py`

**Interfaces:**
- Produces: `AshbyJobsAdapter.normalize(rec: dict, captured_date: str, track_hint: str = "") -> HiringSignal` with `source="ashby_jobs"`, `signal_type="job_posting"`.
- Produces: module constants `TRACK_DEFAULT_KEYWORD: dict[str, str]`, `BROAD_SUFFIX: dict[str, str]` (consumed by Task 3).

- [ ] **Step 1: Write the failing normalize tests**

Create `tests/test_ashby_jobs.py`:

```python
from lib.contract import compute_dedupe_key
from lib.sources.ashby_jobs import AshbyJobsAdapter


def _job(**overrides):
    base = {
        "company": "Sierra",
        "companySlug": "sierra",
        "jobId": "abc123",
        "title": "AI Innovation Associate",
        "department": "Go-To-Market",
        "team": "Applied AI",
        "employmentType": "FullTime",
        "location": "San Francisco, CA",
        "secondaryLocations": "Remote - US",
        "isRemote": False,
        "workplaceType": "Hybrid",
        "publishedAt": "2026-06-30T12:00:00Z",
        "jobUrl": "https://jobs.ashbyhq.com/sierra/abc123",
        "applyUrl": "https://jobs.ashbyhq.com/sierra/abc123/application",
        "compensationTierSummary": "$140K – $180K",
        "country": "United States",
        "region": "California",
        "city": "San Francisco",
        "description": "Build AI demos and agentic workflows for customers.",
    }
    base.update(overrides)
    return base


def test_normalize_maps_ashby_job_to_hiring_signal():
    signal = AshbyJobsAdapter.normalize(_job(), "2026-07-12", track_hint="ai_eng")

    assert signal.source == "ashby_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "Sierra"
    assert signal.title == "AI Innovation Associate"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url == "https://jobs.ashbyhq.com/sierra/abc123"
    assert signal.location == "San Francisco, CA"
    assert signal.is_remote == "false"
    assert signal.date_posted == "2026-06-30"
    assert signal.job_type == "FullTime"
    assert signal.salary == "$140K – $180K"
    assert signal.description.startswith("Build AI demos")
    # Ashby supplies no company metadata:
    assert signal.domain == ""
    assert signal.headcount == ""
    assert signal.founded == ""
    assert signal.people == ""
    # raw_notes carries the Ashby-specific context:
    assert "sierra" in signal.raw_notes
    assert "Applied AI" in signal.raw_notes

    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "sierra::ai innovation associate"


def test_normalize_marks_remote_true_and_falls_back_to_apply_url():
    signal = AshbyJobsAdapter.normalize(
        _job(isRemote=True, jobUrl="", location=""), "2026-07-12"
    )

    assert signal.is_remote == "true"
    # jobUrl empty -> use applyUrl
    assert signal.signal_url.endswith("/application")
    # location empty -> composed from city/region/country
    assert signal.location == "San Francisco, California, United States"


def test_normalize_blank_remote_when_field_absent():
    signal = AshbyJobsAdapter.normalize(_job(isRemote=None), "2026-07-12")
    assert signal.is_remote == ""
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'lib.sources.ashby_jobs'`.

- [ ] **Step 3: Create the adapter module with `normalize()`**

Create `lib/sources/ashby_jobs.py`:

```python
"""
Ashby all-companies source adapter. Runs a maintained Apify actor that auto-discovers
every company using Ashby and title-searches across them, emitting role-level
HiringSignal records. Structural twin of lib/sources/apify_yc_jobs.py.

CLI:
    python3 -m lib.sources.ashby_jobs --track ai_eng --location "san francisco|remote" --limit 50
    python3 -m lib.sources.ashby_jobs --track gtm_eng --remote --limit 50
    python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 100
    python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
"""
import argparse
import os
from datetime import date

from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery
from lib.discovery import run_discovery
from lib.sources._apify import run_actor

load_dotenv()

APIFY_ACTOR_ID = "deadlyaccurate~ashby-jobs-scraper"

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


def build_keyword(track, title, broad):
    """Resolve the actor keywordFilter regex.

    --title overrides everything. Otherwise use the track default, optionally
    appended with the broader (noisier) alternation when broad=True.
    """
    if title:
        return title
    base = TRACK_DEFAULT_KEYWORD.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


class AshbyJobsAdapter:
    name = "ashby_jobs"

    def __init__(self, keyword="", location="", remote_only=False, max_companies=0,
                 max_results=None, captured_date=None, track_hint="", token=None,
                 actor_id=APIFY_ACTOR_ID):
        self.keyword = keyword
        self.location = location
        self.remote_only = remote_only
        self.max_companies = max_companies
        self.max_results = max_results
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.token = token or os.getenv("APIFY_API_TOKEN", "")
        self.actor_id = actor_id

    @staticmethod
    def normalize(rec, captured_date, track_hint=""):
        location = _str(rec.get("location")) or ", ".join(
            p for p in [rec.get("city"), rec.get("region"), rec.get("country")] if p
        )
        is_remote_val = rec.get("isRemote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            rec.get("companySlug"),
            rec.get("department"),
            rec.get("team"),
            rec.get("workplaceType"),
            rec.get("secondaryLocations"),
            rec.get("jobId"),
        ] if p)
        return HiringSignal(
            source="ashby_jobs",
            signal_type="job_posting",
            company=_str(rec.get("company")),
            signal_url=_str(rec.get("jobUrl") or rec.get("applyUrl")),
            captured_date=captured_date,
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=location,
            is_remote=is_remote,
            date_posted=_date_prefix(rec.get("publishedAt")),
            job_type=_str(rec.get("employmentType")),
            salary=_str(rec.get("compensationTierSummary")),
            description=_str(rec.get("description")),
            raw_notes=raw_notes,
        )

    def _run_actor(self, run_input):
        return run_actor(self.actor_id, run_input, self.token)

    def fetch(self, query):
        limit = self.max_results or getattr(query, "limit", 100)
        run_input = {
            "mode": "search",
            "keywordFilter": self.keyword,
            "includeDescriptions": True,
            "includeCompensation": True,
            "outputFormat": "unified",
        }
        if self.location:
            run_input["locationFilter"] = self.location
        if self.remote_only:
            run_input["remoteOnly"] = True
        if self.max_companies:
            run_input["maxCompanies"] = self.max_companies
        rows = self._run_actor(run_input)
        return [
            self.normalize(r, self.captured_date, self.track_hint)
            for r in rows[:limit]
        ]
```

(The `fetch`/CLI behavior is exercised in Task 3; this step just needs `normalize` green.)

- [ ] **Step 4: Run to verify normalize tests pass**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add lib/sources/ashby_jobs.py tests/test_ashby_jobs.py
git commit -m "feat: Ashby source adapter normalize() + keyword scaffolding"
```

---

### Task 3: Ashby adapter — `fetch()`, keyword logic, and CLI

Cover the run-input construction, the `build_keyword` resolution, and the `__main__` CLI.

**Files:**
- Modify: `lib/sources/ashby_jobs.py` (append the `if __name__ == "__main__"` block)
- Modify: `tests/test_ashby_jobs.py` (add fetch + keyword tests)

**Interfaces:**
- Consumes: `AshbyJobsAdapter.fetch`, `build_keyword`, `TRACK_DEFAULT_KEYWORD`, `BROAD_SUFFIX` from Task 2.

- [ ] **Step 1: Write the failing fetch + keyword tests**

Append to `tests/test_ashby_jobs.py`:

```python
from lib.sources.ashby_jobs import build_keyword, TRACK_DEFAULT_KEYWORD, BROAD_SUFFIX


def test_build_keyword_uses_track_default():
    assert build_keyword("ai_eng", None, broad=False) == TRACK_DEFAULT_KEYWORD["ai_eng"]


def test_build_keyword_appends_broad_suffix():
    expected = TRACK_DEFAULT_KEYWORD["gtm_eng"] + BROAD_SUFFIX["gtm_eng"]
    assert build_keyword("gtm_eng", None, broad=True) == expected


def test_build_keyword_title_overrides_everything():
    assert build_keyword("ai_eng", "forward deployed", broad=True) == "forward deployed"


def test_fetch_builds_search_run_input(monkeypatch):
    adapter = AshbyJobsAdapter(
        keyword=r"\bAI\b|agentic",
        location="san francisco|remote",
        remote_only=True,
        max_companies=50,
        max_results=1,
        captured_date="2026-07-12",
        track_hint="ai_eng",
        token="token-for-test",
    )
    calls = []

    def fake_run_actor(run_input):
        calls.append(run_input)
        return [_job(), _job(company="OtherCo", title="Founding Engineer")]

    monkeypatch.setattr(adapter, "_run_actor", fake_run_actor)

    class Query:
        limit = 50

    out = adapter.fetch(Query())

    assert calls == [{
        "mode": "search",
        "keywordFilter": r"\bAI\b|agentic",
        "includeDescriptions": True,
        "includeCompensation": True,
        "outputFormat": "unified",
        "locationFilter": "san francisco|remote",
        "remoteOnly": True,
        "maxCompanies": 50,
    }]
    assert len(out) == 1  # capped by max_results
    assert out[0].company == "Sierra"
    assert out[0].track_hint == "ai_eng"
    assert out[0].captured_date == "2026-07-12"


def test_fetch_omits_optional_filters_when_unset(monkeypatch):
    adapter = AshbyJobsAdapter(
        keyword="gtm",
        max_results=5,
        captured_date="2026-07-12",
        token="token-for-test",
    )
    calls = []
    monkeypatch.setattr(adapter, "_run_actor", lambda run_input: calls.append(run_input) or [])

    class Query:
        limit = 50

    adapter.fetch(Query())

    assert "locationFilter" not in calls[0]
    assert "remoteOnly" not in calls[0]
    assert "maxCompanies" not in calls[0]
```

- [ ] **Step 2: Run to verify the new tests fail**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: FAIL — `test_fetch_omits_optional_filters_when_unset` and friends fail only if logic is wrong; the `build_keyword`/`fetch` code already exists from Task 2, so these should actually PASS. If any fail, fix `ashby_jobs.py` before continuing. (This step confirms the Task-2 code satisfies the fetch contract.)

Note: if all pass here, that is expected — Task 2 wrote `fetch`/`build_keyword`; Task 3 adds their tests plus the CLI below.

- [ ] **Step 3: Add the CLI block**

Append to the end of `lib/sources/ashby_jobs.py`:

```python
if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Search Ashby jobs across all companies via Apify -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"],
                    help="Project track; sets the default title keyword regex and track_hint. "
                         "Omit if you pass --title.")
    ap.add_argument("--title", default=None,
                    help="Override regex for the actor keywordFilter (matched on job title). "
                         "Overrides the track default.")
    ap.add_argument("--broad", action="store_true",
                    help="Append the wider (noisier) title alternation to the track default.")
    ap.add_argument("--location", default="",
                    help="Regex for the actor locationFilter, e.g. 'san francisco|remote'.")
    ap.add_argument("--remote", action="store_true",
                    help="Only return jobs explicitly marked remote (remoteOnly=true).")
    ap.add_argument("--max-companies", type=int, default=0,
                    help="Cap companies scraped (0 = all).")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    keyword = build_keyword(args.track, args.title, args.broad)
    if not keyword:
        ap.error("no keyword: pass --track ai_eng|gtm_eng or --title <regex>.")

    adapter = AshbyJobsAdapter(
        keyword=keyword,
        location=args.location,
        remote_only=args.remote,
        max_companies=args.max_companies,
        max_results=args.limit,
        track_hint=args.track or "",
    )
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [],
        locations=[args.location] if args.location else [],
        limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (ashby_jobs): {len(new)} new signals -> outputs/signals.csv")
```

- [ ] **Step 4: Run the Ashby suite to verify it passes**

Run: `python3 -m pytest tests/test_ashby_jobs.py -q`
Expected: PASS (all Ashby tests).

- [ ] **Step 5: Verify the CLI wires up (argparse only, no network)**

Run: `python3 -m lib.sources.ashby_jobs --help`
Expected: usage text listing `--track`, `--title`, `--broad`, `--location`, `--remote`, `--max-companies`, `--limit`. (Do **not** run a real pull yet — that is Task 6.)

- [ ] **Step 6: Commit**

```bash
git add lib/sources/ashby_jobs.py tests/test_ashby_jobs.py
git commit -m "feat: Ashby adapter fetch() + keyword resolution + CLI"
```

---

### Task 4: Layer 1 — internship boost and prose year-floor guard

Two edits to `lib/filters/layer1.py` so Ashby's description-only postings filter correctly:
(1) boost internships; (2) only treat a `N years` mention as an experience floor when it
sits near experience context — so "founded 3 years ago" no longer forces a false reject.
The guard applies **only to the free-text/description path**, not the trusted `raw_notes`
metadata path (which must keep rejecting `6+ years` as before).

**Files:**
- Modify: `lib/filters/layer1.py`
- Modify: `tests/test_layer1_filter.py`

**Interfaces:**
- Consumes/Produces: `classify_layer1(signal) -> Layer1Decision` (unchanged signature).

- [ ] **Step 1: Write the failing Layer-1 tests**

Append to `tests/test_layer1_filter.py`:

```python
def test_boosts_internship_title():
    decision = classify_layer1(_posting(
        "Software Engineering Internship",
        "Join us for the summer and build product features.",
    ))

    assert decision.action == "boost"
    assert decision.label == "early_career"


def test_does_not_reject_non_experience_year_mentions():
    decision = classify_layer1(_posting(
        "AI Engineer",
        "We were founded 3 years ago and now serve millions of users.",
    ))

    assert decision.action != "reject"


def test_still_rejects_years_of_experience_in_prose():
    decision = classify_layer1(_posting(
        "AI Engineer",
        "You have 4 years of experience shipping production systems.",
    ))

    assert decision.action == "reject"
    assert decision.label == "required_years_floor"
```

- [ ] **Step 2: Run to verify they fail**

Run: `python3 -m pytest tests/test_layer1_filter.py -q`
Expected: FAIL — `test_boosts_internship_title` (internship not yet boosted) and
`test_does_not_reject_non_experience_year_mentions` (currently rejects on the bare "3 years").
`test_still_rejects_years_of_experience_in_prose` should already PASS.

- [ ] **Step 3: Edit `lib/filters/layer1.py`**

Add `intern(ship)?` to the early-career alternation. Change:
```python
EARLY_CAREER_RE = re.compile(
    r"\b(new grads?|new graduate|recent grads?|entry[- ]level|early career|"
    r"0\s*[-–]\s*[12]\s*years?|1\s*[-–]\s*2\s*years?|"
    r"no experience required|university grad|college grad|junior|associate|students welcome)\b",
    re.I,
)
```
to:
```python
EARLY_CAREER_RE = re.compile(
    r"\b(new grads?|new graduate|recent grads?|entry[- ]level|early career|"
    r"intern(ship)?|"
    r"0\s*[-–]\s*[12]\s*years?|1\s*[-–]\s*2\s*years?|"
    r"no experience required|university grad|college grad|junior|associate|students welcome)\b",
    re.I,
)
```

Add an experience-context pattern just below `PREFERRED_RE`:
```python
EXPERIENCE_CONTEXT_RE = re.compile(r"experience|require|minimum|background|qualif", re.I)
```

Replace `_first_year_floor` with a context-aware, all-matches version:
```python
def _first_year_floor(text, require_context=False):
    if NEW_GRAD_RANGE_RE.search(text):
        return None
    for match in YEARS_RE.finditer(text):
        window = text[max(0, match.start() - 60): match.end() + 60]
        if require_context and not EXPERIENCE_CONTEXT_RE.search(window):
            continue
        floor = int(match.group("floor"))
        preferred = bool(PREFERRED_RE.search(window))
        return floor, match.group(0), preferred
    return None
```

In `classify_layer1`, change the body-text fallback (currently
`years = _source_metadata_year_floor(raw_notes) or _first_year_floor(text)`) to require
context on the free-text path:
```python
    years = _source_metadata_year_floor(raw_notes) or _first_year_floor(text, require_context=True)
```
(Leave `_source_metadata_year_floor` unchanged — it calls `_first_year_floor(part)` with
`require_context=False`, so structured `6+ years` metadata still rejects as before.)

- [ ] **Step 4: Run the full suite to verify green**

Run: `python3 -m pytest -q`
Expected: PASS — the three new tests plus all pre-existing `test_layer1_filter.py` cases
(especially `test_rejects_required_year_floor_from_source_metadata` and
`test_source_metadata_year_floor_takes_precedence_over_body_noise`, which exercise the
untouched metadata path).

- [ ] **Step 5: Commit**

```bash
git add lib/filters/layer1.py tests/test_layer1_filter.py
git commit -m "feat: Layer 1 internship boost + experience-context year-floor guard"
```

---

### Task 5: Documentation

Record the new source in the judgment docs so future sessions treat Ashby rows correctly.

**Files:**
- Modify: `1-sources.md`
- Modify: `2-filtering.md`
- Modify: `HANDOFF.md`

- [ ] **Step 1: Add the Ashby section to `1-sources.md`**

Under the YC adapter sections, before "## Later adapters", insert:

```markdown
## Ashby all-companies adapter (`lib/sources/ashby_jobs.py`) — via Apify

Cross-company role source for the ATS funnel. Runs the maintained Apify actor
`deadlyaccurate/ashby-jobs-scraper` in `mode="search"`, which auto-discovers every
company using Ashby and title-filters across them, returning role-level data (title,
description, location, remote flag, employment type, compensation, apply URL). Emits
`job_posting` signals with `source=ashby_jobs`. Free-plan compatible (pay-per-event,
~$0.05 per full scrape). Requires `APIFY_API_TOKEN` in `.env`.

The net is **topic-based, not function-based**: `--track ai_eng`/`gtm_eng` set a default
title regex spanning all departments (the best-fit roles are often non-engineering, e.g.
"AI Innovation Associate"). `--broad` widens recall; `--title` overrides. There is no
`departmentFilter` — it would exclude generalist roles. Ashby returns no company metadata,
so `headcount`/`founded`/`people` are blank (recovered in Stage 3 only if decisive).

​```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --location "san francisco|remote" --limit 50
python3 -m lib.sources.ashby_jobs --track gtm_eng --remote --limit 50
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 100
​```
```

Then update the "## Later adapters" list so Greenhouse and Lever appear as future ATS
sources alongside HN/JobSpy:

```markdown
- **Greenhouse / Lever** (`lib/sources/greenhouse.py`, `lib/sources/lever.py`) — same ATS
  funnel as Ashby. Greenhouse skews enterprise (use targeted board tokens, not broad
  aggregation); Lever is mid. Deferred until Ashby is proven.
```

- [ ] **Step 2: Note the new source in `2-filtering.md`**

In the "## Layer 1" section, change the sentence that lists role-level sources so it reads
"first Apify YC Jobs, now Ashby, later JobSpy", and add a short note under Layer 1:

```markdown
> **Ashby rows** carry no structured experience metadata — the experience floor lives in
> the description prose. Layer 1 only treats a `N years` mention as a floor when it sits
> near experience context (so "founded 3 years ago" is not a false reject). Internships
> are boosted.
```

- [ ] **Step 3: Update `HANDOFF.md` current-state note**

In the Stage-1 bullet list, add:

```markdown
- `lib/sources/ashby_jobs.py` — Ashby all-companies role source via Apify actor
  `deadlyaccurate/ashby-jobs-scraper`; topic-based title search across every Ashby company;
  emits `job_posting` rows. Shares the Apify HTTP call with `apify_yc_jobs` via
  `lib/sources/_apify.py`.
```

- [ ] **Step 4: Commit**

```bash
git add 1-sources.md 2-filtering.md HANDOFF.md
git commit -m "docs: document Ashby all-companies source + Layer 1 changes"
```

---

### Task 6: Live calibration run (human checkpoint — no unit test)

Lock the default title regexes against real Ashby data. Requires a valid
`APIFY_API_TOKEN` in `.env` and network. This is an operational checkpoint, not code —
run it, inspect, then tune constants if needed.

**Files:**
- Possibly modify: `lib/sources/ashby_jobs.py` (`TRACK_DEFAULT_KEYWORD` after inspection)

- [ ] **Step 1: Broad calibration pull for `ai_eng`**

Run:
```bash
python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-companies 40 --limit 60
```
Expected: `[1] DISCOVER (ashby_jobs): N new signals -> outputs/signals.csv` with N > 0.

- [ ] **Step 2: Inspect the real titles returned**

Run:
```bash
python3 -c "import csv; rows=[r for r in csv.DictReader(open('outputs/signals.csv')) if r['source']=='ashby_jobs']; [print(r['title'], '|', r['location'], '|', r['is_remote']) for r in rows]"
```
Check: (a) are the returned titles genuinely AI-adjacent, or is the net too broad/narrow?
(b) did `is_remote`/`location`/`date_posted` populate as the mapping assumed? (c) confirm
`keywordFilter` behaved case-insensitively (mixed-case titles matched a lowercase regex).

- [ ] **Step 3: Tune and lock the defaults**

If titles reveal missed variants or noise, edit `TRACK_DEFAULT_KEYWORD` / `BROAD_SUFFIX`
in `lib/sources/ashby_jobs.py` accordingly. Re-run Step 1 for `gtm_eng`
(`--track gtm_eng --broad --max-companies 40 --limit 60`) and repeat. The
`build_keyword` tests assert against the module constants, so they stay green after tuning
— confirm with `python3 -m pytest tests/test_ashby_jobs.py -q`.

- [ ] **Step 4: Commit any tuning**

```bash
git add lib/sources/ashby_jobs.py
git commit -m "chore: lock Ashby title regexes from calibration run"
```

---

## Self-Review Notes (author checklist — verified)

- **Spec coverage:** actor/mode/keywordFilter (T2–T3), field mapping (T2), shared helper
  (T1), topic-based two-tier keywords + no departmentFilter (T2–T3), calibration (T6),
  intern boost + prose year-floor guard (T4), dedupe via existing core (unchanged), docs
  (T5), no Stage-1 enrichment (adapter has no lookups). All covered.
- **Placeholder scan:** no TBD/TODO; every code step shows full code and exact commands.
- **Type consistency:** `run_actor(actor_id, run_input, token)` used identically in T1
  and T2; `build_keyword(track, title, broad)` defined in T2 and consumed in T3;
  `classify_layer1` signature unchanged in T4.
```
