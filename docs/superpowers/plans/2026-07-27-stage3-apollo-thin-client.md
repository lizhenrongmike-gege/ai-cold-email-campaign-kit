# Stage 3 Apollo Thin Client Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the stale TiltIt `lib/apollo_client.py` with a thin direct-HTTP Stage-3 client that resolves one high-quality contact + verified email per Layer-2 survivor, spends one Apollo credit per company, and keeps all Apollo JSON inside Python.

**Architecture:** A thin HTTP layer (injectable `_post`/`_get`, retry/backoff, key-guard) + pure deterministic functions (size×function routing, org disambiguation, people ranking) + a tiny `claude-haiku-4-5` router that turns a JD into Apollo search parameters. Orchestration gates on fit_label, reveals credit-thriftily (dry-run by default), and assembles the existing 24-col `contacts.csv`. Every network/LLM boundary is injected so tests run fully offline.

**Tech Stack:** Python 3.13, `requests`, `anthropic` (Haiku), `python-dotenv`, `openpyxl` (via `lib.exporters`), `pytest`.

## Global Constraints

- **Apollo enrichment-only, never discovery; never send.** No company-sourcing from Apollo.
- **Confirm before every credit spend.** `run_enrich` is **dry-run by default** (free search + pick, no reveal); revealing requires the explicit `reveal=True` / CLI `--reveal`, which prints the credit count first.
- **One reveal per company; reveal only for `fit_label ∈ {strong, possible}`;** cap default **10**.
- **`APOLLO_API_KEY` from `.env` only — never printed, logged, or put in output.**
- **Output == `lib.draft.WORKLIST_COLUMNS` exactly (24 columns, in order).**
- **Skip, never guess:** an ambiguous org match OR an `Unavailable` email → skip the row (never a wrong-org / contactless contact).
- **Prefer `email_status = Verified`;** keep `Likely` only if no Verified; skip `Unavailable`.
- **Router model = `claude-haiku-4-5`** (lowest cost), behind the `lib/llm/` seam, `client=None` injectable.
- **Live Apollo/LLM calls never run in tests** — every boundary injected; `APOLLO_API_KEY` scrubbed in `conftest.py`.
- **Judgment stays in `3-enrichment.md`** (size×function table, read-the-JD rule, credit gate); mechanics in `lib/apollo_client.py`.

---

## File Structure

- `lib/apollo_client.py` — **rewrite.** HTTP core + deterministic pure functions + Apollo primitives + `enrich_row` orchestration + `run_enrich` loop + CLI. Replaces TiltIt discovery code.
- `lib/llm/contact_router.py` — **new.** The Haiku router: JD → `{target_function, target_titles, seniority_hint, confidence}`. Mirrors `lib/llm/normalize.py`.
- `tests/test_apollo_routing.py` — **new.** Pure-function tests (routing, ranking, org resolution).
- `tests/test_apollo_client.py` — **new.** Apollo primitives + `enrich_row` + `run_enrich` (all HTTP injected).
- `tests/test_contact_router.py` — **new.** Router JSON parsing / fallbacks (LLM injected).
- `tests/conftest.py` — **modify.** Add `APOLLO_API_KEY` to the autouse env-scrub.
- `3-enrichment.md` — **modify.** Rewrite the mechanics section for the direct-HTTP client + router; keep the routing judgment.

**Input contract** (a Layer-2 survivor row, dict from `lib.exporters.read_rows`): keys include `company, domain, title, signal_url, track, fit_label, dedupe_key, description, headcount, people, contact_name, contact_linkedin, contact_role, raw_notes, source`.

**Output contract** (`lib.draft.WORKLIST_COLUMNS`, 24 cols, verbatim order):
`company, domain, role_title, apply_url, track, fit_label, dedupe_key, what_they_build, team_size, batch, recent_hook, hook_source_url, latest_funding, last_raised_at, jd_text, first_name, last_name, person_title, is_founder, email, email_status, email_catchall, person_linkedin, apollo_contact_id`.

---

### Task 1: Env guard + HTTP core (strip TiltIt)

**Files:**
- Modify: `tests/conftest.py`
- Create/Rewrite: `lib/apollo_client.py` (this task writes the module top matter only; later tasks append)
- Test: `tests/test_apollo_client.py`

**Interfaces:**
- Produces: `_post(path, payload, *, post=None) -> dict` and `_get(path, params, *, get=None) -> dict` (injectable HTTP, 429 retry/backoff, key-guard via `APOLLO_API_KEY`); module constants `BASE`, `_headers()`.

- [ ] **Step 1: Add APOLLO_API_KEY to the conftest env-scrub**

In `tests/conftest.py`, add one line inside `_no_vertex_creds`:

```python
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)   # Stage-3 Apollo: no live calls in tests
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_apollo_client.py`:

```python
import pytest
import lib.apollo_client as ac


def test_post_injects_and_parses():
    seen = {}
    def fake(path, payload, token):
        seen["path"], seen["payload"], seen["token"] = path, payload, token
        return {"ok": True}
    out = ac._post("/api/v1/x", {"a": 1}, post=fake)
    assert out == {"ok": True}
    assert seen["path"] == "/api/v1/x" and seen["payload"] == {"a": 1}


def test_post_retries_then_raises(monkeypatch):
    monkeypatch.setattr(ac.time, "sleep", lambda *_: None)
    calls = {"n": 0}
    class Boom(Exception):
        pass
    def flaky(path, payload, token):
        calls["n"] += 1
        raise ac.RateLimited()
    with pytest.raises(ac.RateLimited):
        ac._post("/x", {}, post=flaky)
    assert calls["n"] == 3          # 3 attempts then give up


def test_require_key_errors_when_missing(monkeypatch):
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        ac._require_key()
```

- [ ] **Step 3: Run it (fails — module is still the TiltIt version)**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: FAIL (`AttributeError: _post` signature / `RateLimited` missing).

- [ ] **Step 4: Rewrite `lib/apollo_client.py` to the HTTP core**

Replace the **entire** file contents with:

```python
"""Stage 3 Apollo thin client (direct HTTP). Resolves ONE contact + verified email per Layer-2
survivor, 1 credit/company; all Apollo JSON stays in Python. Enrichment-only, never discovery,
never send. Dry-run by default — revealing (1 credit each) requires an explicit opt-in.

Judgment (size x function routing, read-the-JD) lives in 3-enrichment.md. This module is mechanics:
free org/people search + a deterministic pick + one paid reveal + contacts.csv assembly.
"""
import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "https://api.apollo.io"
_RETRY = 3


class RateLimited(Exception):
    """Apollo 429 — retried with backoff before giving up."""


def _require_key():
    key = os.getenv("APOLLO_API_KEY")
    if not key:
        sys.exit("ERROR: APOLLO_API_KEY missing. Add it to .env")
    return key


def _headers():
    # Key read at call time (never logged, never returned to the caller).
    return {"Content-Type": "application/json", "Cache-Control": "no-cache",
            "X-Api-Key": os.getenv("APOLLO_API_KEY", "")}


def _live_post(path, payload, token):
    r = requests.post(f"{BASE}{path}", headers=_headers(), json=payload, timeout=30)
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    return r.json()


def _live_get(path, params, token):
    r = requests.get(f"{BASE}{path}", headers=_headers(), params=params, timeout=30)
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    return r.json()


def _post(path, payload, *, post=None):
    """POST with 429 backoff. `post` injected in tests; live path guards the key."""
    fn = post or _live_post
    token = "" if post else _require_key()
    for attempt in range(_RETRY):
        try:
            return fn(path, payload, token)
        except RateLimited:
            if attempt == _RETRY - 1:
                raise
            time.sleep(2 ** attempt)


def _get(path, params, *, get=None):
    fn = get or _live_get
    token = "" if get else _require_key()
    for attempt in range(_RETRY):
        try:
            return fn(path, params, token)
        except RateLimited:
            if attempt == _RETRY - 1:
                raise
            time.sleep(2 ** attempt)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_client.py tests/conftest.py
git commit -m "feat(stage3): Apollo thin-client HTTP core + env guard (strip TiltIt)"
```

---

### Task 2: Deterministic routing + ranking (pure functions)

**Files:**
- Modify: `lib/apollo_client.py` (append)
- Test: `tests/test_apollo_routing.py`

**Interfaces:**
- Consumes: nothing (pure).
- Produces:
  - `emp_int(value) -> int | None` — parse "58" / "1,001 to 5,000" / "10,000+" / "" → int|None.
  - `route_target(headcount, title) -> "founder" | "function" | "skip"`.
  - `seniorities_for(bucket) -> list[str]`.
  - `function_titles(track) -> list[str]`.
  - `rank_people(people, track, bucket) -> list[dict]` (best first; `people` items have `.get("title")`).

- [ ] **Step 1: Write the failing test**

Create `tests/test_apollo_routing.py`:

```python
from lib.apollo_client import emp_int, route_target, function_titles, rank_people, seniorities_for


def test_emp_int_parses_varied_formats():
    assert emp_int("58") == 58
    assert emp_int("1,001 to 5,000") == 1001
    assert emp_int("10,000+") == 10000
    assert emp_int("") is None and emp_int(None) is None
    assert emp_int(42) == 42


def test_route_target_by_size_and_founding_title():
    assert route_target(8, "Applied AI Engineer") == "founder"          # tiny -> founder
    assert route_target(63, "Growth Marketer") == "function"            # mid -> function head
    assert route_target(420, "Sales Engineer") == "skip"                # too big -> skip
    assert route_target(200, "Founding Engineer") == "founder"          # "Founding" overrides size
    assert route_target(None, "AI Engineer") == "function"              # unknown size -> function


def test_function_titles_track_specific():
    ai = " ".join(function_titles("ai_eng")).lower()
    assert "engineer" in ai and "cto" in ai
    gtm = " ".join(function_titles("gtm_eng")).lower()
    assert "growth" in gtm or "marketing" in gtm
    assert "engineer" not in gtm                       # gtm filter must not pull engineers


def test_rank_people_puts_right_function_on_top():
    people = [
        {"title": "Director of Sales"},
        {"title": "Head of Engineering"},
        {"title": "VP of Customer Success"},
    ]
    assert rank_people(people, "ai_eng", "function")[0]["title"] == "Head of Engineering"
    gtm = [{"title": "Head of Growth"}, {"title": "Staff Engineer"}]
    assert rank_people(gtm, "gtm_eng", "function")[0]["title"] == "Head of Growth"


def test_seniorities_for_buckets():
    assert "founder" in seniorities_for("founder")
    assert "director" in seniorities_for("function")
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_apollo_routing.py -q`
Expected: FAIL (`ImportError: cannot import name 'emp_int'`).

- [ ] **Step 3: Append the implementation to `lib/apollo_client.py`**

```python
import re

_FOUNDER_SENIORITIES = ["owner", "founder", "c_suite"]
_FUNCTION_SENIORITIES = ["c_suite", "vp", "head", "director", "manager"]

# Function -> Apollo person_titles filter (partial-match keywords). ai_eng = engineering leaders;
# gtm_eng = growth/marketing/sales leaders. Proven (2026-07-27 probe) to fix the ai_eng->sales pick.
_TRACK_TITLES = {
    "ai_eng": ["engineering", "engineer", "cto", "technical", "ai", "machine learning", "software"],
    "gtm_eng": ["growth", "marketing", "revenue", "gtm", "sales", "demand", "lifecycle"],
}

# Title-fit scoring per (track, bucket). Positive = fits; negative = wrong function (down-rank).
_RANK_FUNCTION = {
    "ai_eng": [("cto", 100), ("chief tech", 100), ("vp eng", 92), ("head of eng", 90),
               ("head of ai", 88), ("director of eng", 82), ("engineering manager", 76),
               ("head of engineering", 90), ("principal eng", 70), ("staff eng", 60),
               ("engineer", 55), ("sales", -40), ("growth", -30), ("marketing", -30),
               ("customer success", -40)],
    "gtm_eng": [("head of growth", 100), ("vp growth", 98), ("head of gtm", 96),
                ("founding gtm", 94), ("head of marketing", 90), ("vp marketing", 90),
                ("head of revenue", 88), ("cro", 88), ("head of sales", 84), ("vp sales", 82),
                ("growth", 72), ("marketing", 66), ("gtm", 80), ("sales", 60),
                ("engineer", -25)],
}
_RANK_FOUNDER = {
    "ai_eng": [("cto", 100), ("chief tech", 100), ("co-founder", 92), ("cofounder", 92),
               ("founder", 90), ("ceo", 80), ("chief", 76)],
    "gtm_eng": [("ceo", 100), ("founder", 96), ("co-founder", 94), ("cofounder", 94),
                ("chief", 78)],
}


def emp_int(value):
    """First integer in an employee-count value ('1,001 to 5,000' -> 1001); '' / None -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    m = re.search(r"\d[\d,]*", str(value))
    return int(m.group(0).replace(",", "")) if m else None


def route_target(headcount, title):
    """Size x function routing (judgment table in 3-enrichment.md). 'Founding' in the title always
    means the founder; then size buckets; unknown size -> function head (c_suite covers founders)."""
    if "found" in (title or "").lower():
        return "founder"
    emp = emp_int(headcount)
    if emp is None:
        return "function"
    if emp <= 20:
        return "founder"
    if emp <= 100:
        return "function"
    return "skip"


def seniorities_for(bucket):
    return _FOUNDER_SENIORITIES if bucket == "founder" else _FUNCTION_SENIORITIES


def function_titles(track):
    return list(_TRACK_TITLES.get(track, []))


def _score(title, table):
    t = (title or "").lower()
    return max((s for kw, s in table if kw in t), default=0)


def rank_people(people, track, bucket):
    table = (_RANK_FOUNDER if bucket == "founder" else _RANK_FUNCTION).get(track, [])
    return sorted(people, key=lambda p: _score(p.get("title"), table), reverse=True)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_routing.py -q`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_routing.py
git commit -m "feat(stage3): deterministic size x function routing + people ranking"
```

---

### Task 3: Org resolution / disambiguation (pure function)

**Files:**
- Modify: `lib/apollo_client.py` (append)
- Test: `tests/test_apollo_routing.py` (append)

**Interfaces:**
- Consumes: nothing (pure).
- Produces: `resolve_org(row_domain, company, orgs) -> dict | None`. `orgs` are Apollo org dicts (`id, name, primary_domain, estimated_num_employees, linkedin_url`). Returns the chosen org, or `None` when it is ambiguous / no match (caller then SKIPS — never guess).

- [ ] **Step 1: Write the failing test**

Append to `tests/test_apollo_routing.py`:

```python
from lib.apollo_client import resolve_org


def _org(name, dom, emp=None, li=""):
    return {"id": name, "name": name, "primary_domain": dom,
            "estimated_num_employees": emp, "linkedin_url": li}


def test_resolve_prefers_domain_match():
    orgs = [_org("Nooks Investment", ""), _org("Nooks", "nooks.ai", 90, "li")]
    assert resolve_org("nooks.ai", "Nooks", orgs)["primary_domain"] == "nooks.ai"


def test_resolve_slug_stem_when_no_row_domain():
    # no row domain (Ashby): stem 'nooks' matches nooks.ai; investment (no domain) loses
    orgs = [_org("Nooks Investment", ""), _org("Nooks", "nooks.ai", 90, "li")]
    assert resolve_org("", "Nooks", orgs)["primary_domain"] == "nooks.ai"


def test_resolve_ambiguous_stem_returns_none():
    # two real same-stem orgs, no row domain to disambiguate -> SKIP, don't guess
    orgs = [_org("Doss", "doss.com", 40, "li"), _org("Doss", "doss.io", 55, "li")]
    assert resolve_org("", "Doss", orgs) is None


def test_resolve_no_match_returns_none():
    assert resolve_org("", "Nooks", []) is None
    assert resolve_org("", "Nooks", [_org("Wholly Different", "other.com")]) is None
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_apollo_routing.py::test_resolve_prefers_domain_match -q`
Expected: FAIL (`ImportError: resolve_org`).

- [ ] **Step 3: Append the implementation**

```python
def _stem(domain):
    return (domain or "").split(".")[0].strip().lower()


def _slugify(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def resolve_org(row_domain, company, orgs):
    """Pick the org the survivor row refers to. Domain-match is reliable; slug-only (Ashby) uses a
    stem match with a profile-richness tie-break, and returns None when genuinely ambiguous so the
    caller skips rather than emails a wrong company."""
    orgs = [o for o in (orgs or []) if o]
    if not orgs:
        return None
    if row_domain:
        rd = row_domain.strip().lower()
        exact = [o for o in orgs if (o.get("primary_domain") or "").strip().lower() == rd]
        if exact:
            return exact[0]
    # slug-only: keep orgs whose domain stem equals the company slug
    slug = _slugify(company)
    stem_hits = [o for o in orgs if _slugify(_stem(o.get("primary_domain"))) == slug and o.get("primary_domain")]
    if not stem_hits:
        return None
    if len(stem_hits) == 1:
        return stem_hits[0]
    # multiple same-stem real companies: only accept a clear richness winner, else skip
    ranked = sorted(stem_hits, key=lambda o: (emp_int(o.get("estimated_num_employees")) or 0,
                                              bool(o.get("linkedin_url"))), reverse=True)
    top, second = ranked[0], ranked[1]
    top_emp = emp_int(top.get("estimated_num_employees")) or 0
    second_emp = emp_int(second.get("estimated_num_employees")) or 0
    if top_emp >= max(2 * second_emp, second_emp + 10):     # decisively richer -> confident
        return top
    return None                                             # ambiguous -> skip
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_routing.py -q`
Expected: PASS (9 tests total in the file).

- [ ] **Step 5: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_routing.py
git commit -m "feat(stage3): org disambiguation (domain-match; slug-stem; ambiguous->skip)"
```

---

### Task 4: Apollo primitives (HTTP, injected)

**Files:**
- Modify: `lib/apollo_client.py` (append)
- Test: `tests/test_apollo_client.py` (append)

**Interfaces:**
- Consumes: `_post`, `_get` (Task 1).
- Produces:
  - `search_org(name, *, post=None) -> list[dict]`
  - `enrich_org(domain, *, get=None) -> dict` (the `organization` object, or `{}`)
  - `search_people(org_id, seniorities, titles, *, post=None) -> list[dict]`
  - `reveal_by_id(person_id, *, post=None) -> dict` (the `person` object, or `{}`)
  - `reveal_by_name(name, domain, org_name, *, post=None) -> dict`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_apollo_client.py`:

```python
def test_search_org_and_people_build_payloads():
    seen = []
    def fake(path, payload, token):
        seen.append((path, payload))
        return {"organizations": [{"id": "o1", "primary_domain": "x.ai"}],
                "people": [{"id": "p1", "title": "CTO"}]}
    orgs = ac.search_org("Nooks", post=fake)
    assert orgs[0]["id"] == "o1" and "Nooks" in str(seen[0][1])
    people = ac.search_people("o1", ["vp", "head"], ["engineer"], post=fake)
    assert people[0]["title"] == "CTO"
    payload = seen[1][1]
    assert payload["organization_ids"] == ["o1"]
    assert payload["person_seniorities"] == ["vp", "head"]
    assert payload["person_titles"] == ["engineer"]


def test_enrich_org_returns_org_object():
    def fake_get(path, params, token):
        assert params["domain"] == "x.ai"
        return {"organization": {"estimated_num_employees": 42}}
    assert ac.enrich_org("x.ai", get=fake_get)["estimated_num_employees"] == 42
    assert ac.enrich_org("", get=fake_get) == {}          # no domain -> no call


def test_reveal_by_id_and_name():
    def fake(path, payload, token):
        assert path.endswith("/people/match")
        return {"person": {"id": payload.get("id", "byname"), "email": "a@x.ai",
                           "email_status": "verified"}}
    assert ac.reveal_by_id("p1", post=fake)["email"] == "a@x.ai"
    by_name = ac.reveal_by_name("Dana Lee", "x.ai", "Nooks", post=fake)
    assert by_name["email_status"] == "verified"
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: FAIL (`AttributeError: search_org`).

- [ ] **Step 3: Append the implementation**

```python
def search_org(name, *, post=None):
    """FREE org search by name. Returns the org candidate list (never writes companies anywhere —
    this is disambiguation for an already-chosen company, NOT discovery)."""
    data = _post("/api/v1/mixed_companies/search",
                 {"q_organization_name": name, "page": 1, "per_page": 5}, post=post)
    return (data or {}).get("organizations") or []


def enrich_org(domain, *, get=None):
    """FREE org enrich by domain -> the organization object (headcount + funding). '' -> {}."""
    if not domain:
        return {}
    data = _get("/api/v1/organizations/enrich", {"domain": domain}, get=get)
    return (data or {}).get("organization") or {}


def search_people(org_id, seniorities, titles, *, post=None):
    """FREE people search scoped to one org, filtered by seniority + function titles. Emails masked."""
    payload = {"organization_ids": [org_id], "person_seniorities": list(seniorities),
               "page": 1, "per_page": 10}
    if titles:
        payload["person_titles"] = list(titles)
    data = _post("/api/v1/mixed_people/api_search", payload, post=post)
    return (data or {}).get("people") or []


def reveal_by_id(person_id, *, post=None):
    """PAID (1 credit) reveal by Apollo person id. Work email only (no personal). -> person obj."""
    data = _post("/api/v1/people/match",
                 {"id": person_id, "reveal_personal_emails": False}, post=post)
    return (data or {}).get("person") or {}


def reveal_by_name(name, domain, org_name, *, post=None):
    """PAID (1 credit) reveal for an already-named contact (YC founder / LinkedIn recruiter)."""
    payload = {"name": name, "reveal_personal_emails": False}
    if domain:
        payload["domain"] = domain
    if org_name:
        payload["organization_name"] = org_name
    data = _post("/api/v1/people/match", payload, post=post)
    return (data or {}).get("person") or {}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_client.py
git commit -m "feat(stage3): Apollo primitives (org/people search, enrich, reveal) — HTTP injected"
```

---

### Task 5: The tiny Haiku contact router

**Files:**
- Create: `lib/llm/contact_router.py`
- Test: `tests/test_contact_router.py`

**Interfaces:**
- Produces: `route_contact(role_title, track, jd_text, department="", client=None) -> dict` with keys `target_function` (str), `target_titles` (list[str]), `seniority_hint` (str), `confidence` ("high"|"low"). Malformed / empty JD → a safe default: `{"target_function": "", "target_titles": [], "seniority_hint": "", "confidence": "low"}`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_contact_router.py`:

```python
from lib.llm.contact_router import route_contact, _DEFAULT


class _Msg:
    def __init__(self, text):
        self.content = [type("B", (), {"type": "text", "text": text})()]


class _Client:
    def __init__(self, text):
        self._text = text
        self.messages = self
    def create(self, **kw):
        return _Msg(self._text)


def test_route_contact_parses_json():
    text = ('{"target_function": "engineering", "target_titles": ["Head of Engineering"], '
            '"seniority_hint": "head_vp", "confidence": "high"}')
    out = route_contact("Applied AI Engineer", "ai_eng", "Report to the Head of Engineering.",
                        client=_Client(text))
    assert out["target_function"] == "engineering"
    assert out["target_titles"] == ["Head of Engineering"]
    assert out["confidence"] == "high"


def test_route_contact_malformed_returns_low_confidence_default():
    out = route_contact("X", "ai_eng", "some jd", client=_Client("not json"))
    assert out == _DEFAULT


def test_route_contact_empty_jd_skips_call():
    # empty JD -> deterministic default, no client needed
    assert route_contact("X", "ai_eng", "   ") == _DEFAULT
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_contact_router.py -q`
Expected: FAIL (`ModuleNotFoundError: lib.llm.contact_router`).

- [ ] **Step 3: Implement `lib/llm/contact_router.py`**

```python
"""Stage-3 contact router (cheap Haiku). Reads a JD and emits Apollo SEARCH PARAMETERS — which
function/titles/seniority to target. It never calls Apollo and never scrapes; the deterministic
client (lib/apollo_client) plugs its output into the people-search filters. Low confidence -> the
caller falls back to the track's deterministic function default (or skips)."""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5"
_DEFAULT = {"target_function": "", "target_titles": [], "seniority_hint": "", "confidence": "low"}

_SYSTEM = (
    "You are routing a cold job-application email to the RIGHT person at a startup. Given a role and "
    "its JD, decide who should receive it. Return ONLY JSON: "
    '{"target_function": "engineering|growth|marketing|sales|product|founder", '
    '"target_titles": ["exact title the JD names as the reporting line, if any"], '
    '"seniority_hint": "founder|head_vp|manager", "confidence": "high|low"}. '
    "target_titles is [] unless the JD explicitly names who the hire reports to / works under. "
    "Use confidence=low if the role's function is ambiguous. No prose, JSON only.")


def route_contact(role_title, track, jd_text, department="", client=None):
    if not (jd_text or "").strip():
        return dict(_DEFAULT)
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    user = f"ROLE: {role_title}\nTRACK: {track}\nDEPARTMENT: {department}\n\nJD:\n{jd_text}"
    resp = client.messages.create(
        model=MODEL, max_tokens=300,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        return dict(_DEFAULT)
    try:
        data = json.loads(text[i:j + 1])
    except json.JSONDecodeError:
        return dict(_DEFAULT)
    out = dict(_DEFAULT)
    out.update({k: data[k] for k in _DEFAULT if k in data})
    if not isinstance(out["target_titles"], list):
        out["target_titles"] = []
    return out
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_contact_router.py -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add lib/llm/contact_router.py tests/test_contact_router.py
git commit -m "feat(stage3): tiny Haiku contact router (JD -> Apollo search params)"
```

---

### Task 6: `enrich_row` orchestration

**Files:**
- Modify: `lib/apollo_client.py` (append)
- Test: `tests/test_apollo_client.py` (append)

**Interfaces:**
- Consumes: all Task 2–4 functions; a `route_fn(role_title, track, jd_text, department) -> dict` (the router, or a deterministic stub).
- Produces: `enrich_row(row, *, post=None, get=None, route_fn=None, reveal=False) -> dict | None`. Returns a merged dict `{**org_ctx, **person}` with keys the assembler reads (`_person`, `_org`, `_bucket`, `_revealed`), or `None` to skip. `reveal=False` = dry-run (pick, no credit).

- [ ] **Step 1: Write the failing test**

Append to `tests/test_apollo_client.py`:

```python
def _row(**kw):
    base = {"company": "Nooks", "domain": "nooks.ai", "title": "Applied AI Engineer",
            "track": "ai_eng", "fit_label": "strong", "description": "Build agents.",
            "headcount": "", "people": "", "contact_name": "", "contact_role": "",
            "contact_linkedin": "", "raw_notes": "", "source": "ashby_jobs"}
    base.update(kw)
    return base


def test_enrich_named_contact_reveals_directly_no_search():
    calls = []
    def post(path, payload, token):
        calls.append(path)
        return {"person": {"first_name": "Gregor", "last_name": "Z", "email": "g@browseruse.com",
                           "email_status": "verified", "id": "p9", "title": "Founder"}}
    row = _row(company="Browser Use", domain="browser-use.com",
               contact_name="Gregor Zunic", contact_role="founder", people="Gregor Zunic")
    out = ac.enrich_row(row, post=post, reveal=True)
    assert out["_person"]["email"] == "g@browseruse.com"
    assert all("/people/match" in c for c in calls)          # reveal only, ZERO search
    assert out["_person"]["is_founder"] == "yes"


def test_enrich_no_contact_full_path_dry_run(monkeypatch):
    def post(path, payload, token):
        if "mixed_companies" in path:
            return {"organizations": [{"id": "o1", "name": "Nooks", "primary_domain": "nooks.ai",
                                       "estimated_num_employees": 90, "linkedin_url": "li"}]}
        if "mixed_people" in path:
            return {"people": [{"id": "p1", "title": "Head of AI Deployment", "first_name": "Logan"},
                               {"id": "p2", "title": "Director of Sales", "first_name": "Shara"}]}
        raise AssertionError("no reveal in dry-run")
    route = lambda *a, **k: {"target_function": "engineering", "target_titles": [],
                             "seniority_hint": "head_vp", "confidence": "high"}
    out = ac.enrich_row(_row(), post=post, route_fn=route, reveal=False)
    assert out["_person"]["title"] == "Head of AI Deployment"   # function filter + ranking won
    assert out["_revealed"] is False and out["_person"].get("email", "") == ""


def test_enrich_ambiguous_org_returns_none():
    def post(path, payload, token):
        return {"organizations": [{"id": "a", "name": "Doss", "primary_domain": "doss.com",
                                   "estimated_num_employees": 40, "linkedin_url": "li"},
                                  {"id": "b", "name": "Doss", "primary_domain": "doss.io",
                                   "estimated_num_employees": 44, "linkedin_url": "li"}]}
    assert ac.enrich_row(_row(domain=""), post=post, route_fn=ac.route_default) is None


def test_enrich_unavailable_email_returns_none():
    def post(path, payload, token):
        if "mixed_companies" in path:
            return {"organizations": [{"id": "o1", "primary_domain": "nooks.ai",
                                       "estimated_num_employees": 12}]}
        if "mixed_people" in path:
            return {"people": [{"id": "p1", "title": "CEO", "first_name": "A"}]}
        return {"person": {"email": "", "email_status": "Unavailable"}}
    assert ac.enrich_row(_row(), post=post, route_fn=ac.route_default, reveal=True) is None
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: FAIL (`AttributeError: enrich_row`).

- [ ] **Step 3: Append the implementation**

```python
def route_default(role_title="", track="", jd_text="", department=""):
    """Deterministic router fallback (same 4-arg signature as route_contact): function straight from
    the track, no JD-named reporting line."""
    return {"target_function": track, "target_titles": [], "seniority_hint": "", "confidence": "low"}


def _first_person_name(row):
    """The already-attached contact: contact_name, else the first founder in `people`."""
    if (row.get("contact_name") or "").strip():
        return row["contact_name"].strip()
    people = (row.get("people") or "").strip()
    if people:
        return people.split(";")[0].split("(")[0].strip()   # "Name (CEO); Other" -> "Name"
    return ""


def _is_founder_flag(row, bucket, person):
    if (row.get("contact_role") or "").lower() == "founder" or bucket == "founder":
        return "yes"
    return "yes" if "found" in (person.get("title") or "").lower() else ""


def _dept_from_raw_notes(row):
    """Ashby buries 'slug | department | team | ...' in raw_notes; return the department, best-effort."""
    if row.get("source") != "ashby_jobs":
        return ""
    parts = [p.strip() for p in (row.get("raw_notes") or "").split("|")]
    return parts[1] if len(parts) > 1 else ""


def enrich_row(row, *, post=None, get=None, route_fn=None, reveal=False):
    """Resolve ONE contact (+ email if reveal=True) for a survivor row. Returns a dict carrying
    `_person`, `_org`, `_bucket`, `_revealed`, or None to skip (ambiguous org / Unavailable email /
    too big). Named-contact rows reveal directly (0 search). All Apollo JSON stays here."""
    route_fn = route_fn or route_default
    name = _first_person_name(row)

    # --- Named-contact path: the person is already known -> reveal directly ---
    if name:
        bucket = "founder" if (row.get("contact_role") or "").lower() == "founder" else "function"
        person = {}
        if reveal:
            person = reveal_by_name(name, row.get("domain", ""), row.get("company", ""), post=post)
            if not person.get("email") or str(person.get("email_status", "")).lower() == "unavailable":
                return None
        else:
            person = {"first_name": name.split()[0], "last_name": " ".join(name.split()[1:]),
                      "title": "", "linkedin_url": row.get("contact_linkedin", "")}
        person["is_founder"] = _is_founder_flag(row, bucket, person)
        return {"_person": person, "_org": {}, "_bucket": bucket, "_revealed": bool(reveal)}

    # --- No-contact path: resolve org -> route -> search -> rank -> pick -> (reveal) ---
    orgs = search_org(row.get("company", ""), post=post)
    org = resolve_org(row.get("domain", ""), row.get("company", ""), orgs)
    if org is None:
        return None                                          # ambiguous / no match -> skip
    headcount = row.get("headcount") or org.get("estimated_num_employees")
    if emp_int(headcount) is None and org.get("primary_domain"):
        org = {**org, **enrich_org(org["primary_domain"], get=get)}   # free headcount top-up
        headcount = org.get("estimated_num_employees")
    bucket = route_target(headcount, row.get("title", ""))
    if bucket == "skip":
        return None

    hint = route_fn(row.get("title", ""), row.get("track", ""), row.get("description", ""),
                    _dept_from_raw_notes(row))
    titles = hint.get("target_titles") or function_titles(row.get("track", ""))
    people = search_people(org.get("id"), seniorities_for(bucket), titles, post=post)
    if not people:                                           # nothing at that function -> broaden once
        people = search_people(org.get("id"), seniorities_for(bucket), [], post=post)
    ranked = rank_people(people, row.get("track", ""), bucket)
    if not ranked:
        return None
    chosen = ranked[0]

    person = {}
    if reveal:
        person = reveal_by_id(chosen.get("id"), post=post)
        if not person.get("email") or str(person.get("email_status", "")).lower() == "unavailable":
            return None
    else:
        person = {"first_name": chosen.get("first_name", ""), "last_name": chosen.get("last_name", ""),
                  "title": chosen.get("title", ""), "linkedin_url": chosen.get("linkedin_url", "")}
    person.setdefault("title", chosen.get("title", ""))
    person["is_founder"] = _is_founder_flag(row, bucket, person)
    return {"_person": person, "_org": org, "_bucket": bucket, "_revealed": bool(reveal)}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_client.py
git commit -m "feat(stage3): enrich_row orchestration (named-first; no-contact resolve->pick->reveal)"
```

---

### Task 7: `contacts.csv` assembly + `run_enrich` loop + CLI

**Files:**
- Modify: `lib/apollo_client.py` (append)
- Test: `tests/test_apollo_client.py` (append)

**Interfaces:**
- Consumes: `enrich_row`; `lib.draft.WORKLIST_COLUMNS`; `lib.exporters.read_rows` / `write_xlsx`.
- Produces:
  - `to_contact_row(row, result) -> dict` (exactly the 24 `WORKLIST_COLUMNS`).
  - `run_enrich(worklist_path, out_dir, cap=10, *, reveal=False, post=None, get=None, route_fn=None) -> list[dict]`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_apollo_client.py`:

```python
import csv
from pathlib import Path
from lib.draft import WORKLIST_COLUMNS


def test_to_contact_row_matches_worklist_columns():
    row = _row(dedupe_key="nooks::eng", signal_url="https://apply", description="JD text")
    result = {"_person": {"first_name": "Logan", "last_name": "M", "title": "Head of AI",
                          "email": "logan@nooks.ai", "email_status": "verified", "id": "p1",
                          "linkedin_url": "li", "is_founder": ""},
              "_org": {"primary_domain": "nooks.ai", "estimated_num_employees": 90,
                       "latest_funding_stage": "Series A", "latest_funding_round_date": "2025-03-01"},
              "_bucket": "function", "_revealed": True}
    out = ac.to_contact_row(row, result)
    assert list(out.keys()) == WORKLIST_COLUMNS                # exact 24-col contract
    assert out["email"] == "logan@nooks.ai" and out["role_title"] == "Applied AI Engineer"
    assert out["apply_url"] == "https://apply" and out["jd_text"] == "JD text"
    assert out["latest_funding"] == "Series A" and out["team_size"] == 90


def test_run_enrich_gates_fit_and_writes_csv(tmp_path, monkeypatch):
    rows = [_row(company="Nooks", fit_label="strong"),
            _row(company="Edgy", fit_label="edge")]          # edge must be skipped
    monkeypatch.setattr(ac, "read_rows", lambda p: rows)
    def fake_enrich(row, **kw):
        return {"_person": {"first_name": "A", "last_name": "B", "title": "CTO",
                            "email": "", "email_status": "", "id": "p", "linkedin_url": "",
                            "is_founder": ""},
                "_org": {}, "_bucket": "founder", "_revealed": False}
    monkeypatch.setattr(ac, "enrich_row", fake_enrich)
    out = ac.run_enrich("ignored.csv", str(tmp_path), cap=10, reveal=False)
    assert len(out) == 1 and out[0]["company"] == "Nooks"     # edge gated out
    written = list(csv.DictReader(open(Path(tmp_path) / "contacts.csv")))
    assert written[0]["company"] == "Nooks"
    assert list(written[0].keys()) == WORKLIST_COLUMNS


def test_run_enrich_isolates_failing_row(tmp_path, monkeypatch):
    rows = [_row(company="BadCo", fit_label="strong"), _row(company="GoodCo", fit_label="strong")]
    monkeypatch.setattr(ac, "read_rows", lambda p: rows)
    def flaky(row, **kw):
        if row["company"] == "BadCo":
            raise RuntimeError("boom")
        return {"_person": {"first_name": "G", "last_name": "", "title": "CEO", "email": "",
                            "email_status": "", "id": "p", "linkedin_url": "", "is_founder": "yes"},
                "_org": {}, "_bucket": "founder", "_revealed": False}
    monkeypatch.setattr(ac, "enrich_row", flaky)
    out = ac.run_enrich("x.csv", str(tmp_path), reveal=False)
    assert len(out) == 1 and out[0]["company"] == "GoodCo"     # BadCo isolated, batch survived
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: FAIL (`AttributeError: to_contact_row`).

- [ ] **Step 3: Append the implementation (assembly + loop + CLI)**

```python
from lib.exporters import read_rows, write_xlsx


def to_contact_row(row, result):
    """Merge a survivor row + an enrich_row result into exactly WORKLIST_COLUMNS (24)."""
    from lib.draft import WORKLIST_COLUMNS
    p, org = result["_person"], result.get("_org") or {}
    out = {c: "" for c in WORKLIST_COLUMNS}
    out.update({
        "company": row.get("company", ""),
        "domain": row.get("domain", "") or org.get("primary_domain", ""),
        "role_title": row.get("title", ""),
        "apply_url": row.get("signal_url", "") or row.get("apply_url", ""),
        "track": row.get("track", ""),
        "fit_label": row.get("fit_label", ""),
        "dedupe_key": row.get("dedupe_key", ""),
        "team_size": row.get("headcount", "") or org.get("estimated_num_employees", "") or "",
        "jd_text": row.get("description", "") or row.get("jd_text", ""),
        "latest_funding": org.get("latest_funding_stage", ""),
        "last_raised_at": org.get("latest_funding_round_date", ""),
        "first_name": p.get("first_name", ""),
        "last_name": p.get("last_name", ""),
        "person_title": p.get("title", ""),
        "is_founder": p.get("is_founder", ""),
        "email": p.get("email", ""),
        "email_status": p.get("email_status", ""),
        "email_catchall": ("Catch-all" if p.get("email_domain_catchall") else
                           ("Not Catch-all" if p.get("email") else "")),
        "person_linkedin": p.get("linkedin_url", "") or row.get("contact_linkedin", ""),
        "apollo_contact_id": p.get("id", ""),
    })
    return out


def run_enrich(worklist_path, out_dir, cap=10, *, reveal=False, post=None, get=None, route_fn=None):
    """Enrich Layer-2 survivors -> outputs/<...>/contacts.csv. Dry-run by default (free picks, no
    credit); reveal=True spends 1 credit/kept row. Gates fit_label; per-row isolation."""
    from pathlib import Path
    import csv as _csv

    survivors = [r for r in read_rows(worklist_path)
                 if (r.get("fit_label") or "").strip().lower() in ("strong", "possible")][:cap]
    if reveal:
        print(f"[3] REVEAL MODE: up to {len(survivors)} reveals = up to {len(survivors)} Apollo credits.")
    else:
        print(f"[3] DRY RUN (free): picking a contact for {len(survivors)} survivor(s); no credit spent.")

    out_rows = []
    for r in survivors:
        try:
            result = enrich_row(r, post=post, get=get, route_fn=route_fn, reveal=reveal)
        except Exception as e:                               # per-row isolation
            print(f"[3] SKIP {r.get('company','?')}: {type(e).__name__}: {e}")
            continue
        if result is None:
            print(f"[3] SKIP {r.get('company','?')}: no confident contact")
            continue
        crow = to_contact_row(r, result)
        out_rows.append(crow)
        mark = crow["email"] or "(dry-run: no email)"
        print(f"[3] {crow['company']}: {crow['first_name']} {crow['last_name']} "
              f"— {crow['person_title']} — {mark}")

    from lib.draft import WORKLIST_COLUMNS
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    path = Path(out_dir) / "contacts.csv"
    with open(path, "w", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=WORKLIST_COLUMNS)
        w.writeheader()
        w.writerows(out_rows)
    write_xlsx(out_rows, path.with_suffix(".xlsx"), WORKLIST_COLUMNS, sheet="contacts")
    print(f"[3] ENRICH: wrote {len(out_rows)} contact(s) -> {path} "
          f"[{'REVEALED' if reveal else 'DRY RUN — rerun with --reveal to fetch emails'}]")
    return out_rows


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(
        description="Stage 3 ENRICH: Layer-2 survivors -> contacts.csv (Apollo, enrichment-only). "
                    "DRY-RUN by default (free); --reveal spends 1 credit per kept row.")
    ap.add_argument("--worklist", required=True, help="Layer-2 survivor file (.csv/.xlsx)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cap", type=int, default=10)
    ap.add_argument("--reveal", action="store_true",
                    help="SPEND CREDITS: reveal a verified email per kept row (else dry-run).")
    args = ap.parse_args()
    route = None
    try:
        from lib.llm.contact_router import route_contact as route
    except Exception:
        route = None                                         # deterministic default if LLM absent
    run_enrich(args.worklist, args.out_dir, cap=args.cap, reveal=args.reveal, route_fn=route)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_apollo_client.py -q`
Expected: PASS.

- [ ] **Step 5: Run the full suite (no regressions)**

Run: `python3 -m pytest -q`
Expected: PASS (all prior tests + the new Stage-3 tests).

- [ ] **Step 6: Commit**

```bash
git add lib/apollo_client.py tests/test_apollo_client.py
git commit -m "feat(stage3): contacts.csv assembly + run_enrich loop + dry-run/reveal CLI"
```

---

### Task 8: Rewrite `3-enrichment.md` mechanics (keep the judgment)

**Files:**
- Modify: `3-enrichment.md`

**Interfaces:** none (docs). The size×function table, the "read the JD first" rule, and the credit-thrift gate are **judgment** and stay; only the *Access* + *mechanics* prose changes from MCP to the direct-HTTP client.

- [ ] **Step 1: Replace the "Access" section**

Replace the `## Access — Apollo via the MCP connector` section with:

```markdown
## Access — Apollo via the direct-HTTP thin client (`lib/apollo_client.py`)
- Stage 3 runs through **`lib/apollo_client.py`** (direct HTTP, `APOLLO_API_KEY` from `.env`, never
  printed). The old in-session **MCP** path was the prove-it phase; the client is the standing
  mechanism — headless, reproducible, and Apollo's JSON never enters the agent's context.
- **Paid API plan required** (the free plan returns `API_INACCESSIBLE` on the direct API).
- Run it **dry (free) first** to review WHO it picks, then `--reveal` to spend credits:
  - `python3 -m lib.apollo_client --worklist outputs/<src>/roles-<date>.xlsx --out-dir outputs/<src> --cap 10`
  - add `--reveal` only once the picks look right (1 credit per kept row).
```

- [ ] **Step 2: Add a "How the client picks" subsection after the routing table**

After the size×function table, insert:

```markdown
## How the client executes this (mechanics)
1. **Named contact present** (YC founder / LinkedIn recruiter / first `people` founder) → that person
   IS the target; reveal by name + domain. No search.
2. **No contact** → resolve the org (domain-match; slug-stem for Ashby; **ambiguous → skip**),
   free-enrich headcount, route by the table above, and filter the free people-search by the role's
   **function** (from `track`; a tiny Haiku router reads the JD to catch a named reporting line or a
   straddle-title). Rank by function-fit, pick one, reveal once.
3. **Skip, never guess:** an ambiguous org or an `Unavailable` email drops the row for manual handling
   — a wrong contact is a dead email.
```

- [ ] **Step 3: Verify the judgment survived**

Run: `grep -n "Founder / CEO\|function's hiring owner\|One reveal per company" 3-enrichment.md`
Expected: the routing table + credit gate lines still present.

- [ ] **Step 4: Commit**

```bash
git add 3-enrichment.md
git commit -m "docs(stage3): 3-enrichment mechanics -> direct-HTTP client (keep routing judgment)"
```

---

## Self-Review

**1. Spec coverage:**
- §1 person+email-only, carry context → Tasks 6–7 (`enrich_row`/`to_contact_row` leave `what_they_build`/`recent_hook` empty). ✓
- §2 evidence (function filter, domain-match, enrich headcount) → Tasks 2/3/6. ✓
- §3 pipeline (named-first, resolve→enrich→route→function→rank→reveal, credit gate) → Tasks 2–7. ✓
- §4 Haiku router (JD→params, low-confidence fallback) → Task 5 + wired in Task 6. ✓
- §5 24-col output → Task 7 (`to_contact_row`, asserted against `WORKLIST_COLUMNS`). ✓
- §6 rewrite client / new router / update doc → Tasks 1,5,8. ✓
- §7 guardrails (enrichment-only, confirm-before-spend=dry-run default, no-print key, skip-on-doubt) → Tasks 1,6,7. ✓
- §8 tests (pure fns, injected HTTP, mocked LLM, offline) → every task. ✓

**2. Placeholder scan:** No TBD/TODO; every code step has complete code. ✓

**3. Type consistency:** `enrich_row` returns the `_person/_org/_bucket/_revealed` dict consumed by `to_contact_row`; `route_fn` signature `(role_title, track, jd_text, department)` matches `route_contact` and `route_default`; output asserted `== WORKLIST_COLUMNS` (24). ✓

**Note for executor:** implementation should start on a dedicated branch (current tree has unrelated uncommitted Stage-4 work; keep these commits isolated to the files each task names).
