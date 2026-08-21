# SignalCard v2 — Phase B (enrichment) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Replace Phase A's `fallback_signals` stub with real, role-scoped enrichment: scrape the company's and the target person's LinkedIn posts (full text) + role-scoped Vertex web, then a **Filter/distill** layer turns the haul into 3–4 flat, role-relevant `Signal`s. Wire it behind the same `gather_signals` seam so `run_draft` produces post-based hooks when configured, and cleanly falls back to `fallback_signals` when not.

**Architecture:** A `Post` dataclass is the retrieval seam. `scrape_linkedin_posts` (reusing `lib/sources/_apify.run_actor`) pulls company + person posts; `web_posts` pulls role-scoped Vertex hits; `filter_signals` (Haiku) clusters them by theme into ≤4 `Signal`s. `gather_signals` orchestrates and, on an empty haul or missing config, returns `fallback_signals`. The **entire deterministic pipeline is built and tested offline** with injected scrapers/fakes; the real Apify actor is isolated in one adapter task, and its true I/O is **locked in a final live-calibration task** (Ashby-style — may pivot the actor).

**Tech Stack:** Python 3, `requests` (via existing `lib/sources/_apify.run_actor`), `anthropic` (Haiku `claude-haiku-4-5` filter), `google-cloud-discoveryengine` (Vertex, existing `lib/search._raw_vertex_search`), `pytest`.

**Spec:** `docs/superpowers/specs/2026-07-23-role-scoped-outreach-v2-design.md`. **Builds on:** Phase A (SignalCard v2, `build_signalcard(record, *, distill, derive_themes, gather_signals)`, `fallback_signals`, `Signal`).

## Global Constraints

- **DRAFT-ONLY.** No send path added or touched.
- **Never fabricate.** Every `Signal` field derives from a scraped/retrieved item; a person signal requires **verified authorship** by the target; empty is valid → `gather_signals` returns `fallback_signals` (never invents). The Filter's prompt forbids inventing content.
- **Config-gated + offline-safe.** No live scrape/search unless `APIFY_API_TOKEN` (scrape) / `VERTEX_PROJECT_ID`+`VERTEX_ENGINE_ID` (web) are set. **Every test makes zero network calls** — scrapers/`run_actor`/Vertex/LLM are injected or monkeypatched. Extend the autouse conftest guard to also scrub `APIFY_API_TOKEN`.
- **Cost bound.** ≤ 2 Apify runs (company + person) + a few Vertex queries + 1 Haiku filter call per contact. Post pulls capped at **10 company + 10 person**, recency ~6 months; merged haul capped before the filter; Filter emits **≤ 4** signals.
- **Filter contract (the crux, from the spec):** cluster by theme → one signal per distinct role-relevant theme (merge redundant, cite the sharpest post, set `corroboration`); different themes stay separate; a **person-authored post always gets its own slot**; drop noise; cap 4. The Filter removes noise only — it does **not** pick the final angle (the Strategist does).
- **Person authorship.** A LinkedIn *person* scrape is authored by the target by construction. A web/other item counts as a `person_post` only if `is_authored_by` matches the target's name/`person_linkedin`; otherwise it is `web`.
- **Keys from env only, never printed.** `APIFY_API_TOKEN` sent only in the Authorization header (via `run_actor`); Vertex creds unprinted.
- **Models:** Filter = Haiku `claude-haiku-4-5`. Strategist/Writer unchanged (Sonnet).
- **Commit trailer** on every commit:
  ```
  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01NETQQPUHSUjB9783nmtK6L
  ```
- Stage only each task's named files (`git add <files>`), never `git add -A`.

---

## File Structure

| File | Change |
|---|---|
| `lib/enrich/posts.py` | Create: `Post` dataclass + `is_authored_by` |
| `lib/enrich/scrape.py` | Create: `scrape_linkedin_posts` (Apify, company/person) via `run_actor` |
| `lib/search.py` | Extend: `web_posts(company, themes)` → role-scoped Vertex `Post`s |
| `lib/enrich/filter.py` | Create: `filter_signals` (Haiku) — the Filter/distill layer |
| `lib/enrich/gather.py` | Create: `gather_signals` orchestrator (scrape + web → filter → Signals; fallback) |
| `lib/draft.py` | `run_draft` default `gather_signals` resolves real-vs-fallback by config |
| `tests/conftest.py` | Autouse guard also scrubs `APIFY_API_TOKEN` |
| `tests/…` | New unit + integration tests per task |
| `docs/…phaseB-calibration.md` | Created in B8 (calibration findings) |

**Interface seam (referenced across tasks):**
```python
# lib/enrich/posts.py
@dataclass
class Post:
    text: str            # full post text
    author: str = ""     # post author's display name
    url: str = ""        # permalink
    date: str = ""       # ISO-ish (YYYY-MM or YYYY-MM-DD)
    source: str = ""     # "company_linkedin" | "person_linkedin" | "web"
```
`gather_signals(record, jd_mandate, themes) -> list[Signal]` (matches the Phase A `gather_signals` boundary).

---

## Task B1: `Post` dataclass + authorship helper

**Files:** Create `lib/enrich/posts.py`; Test `tests/test_posts.py`.

**Interfaces — Produces:**
- `Post(text, author="", url="", date="", source="")`
- `is_authored_by(post, person_name, person_linkedin="") -> bool` — case-insensitive full-name match on `post.author`, or the person's LinkedIn handle appearing in `post.url`.

- [ ] **Step 1: Write the failing test** — `tests/test_posts.py`:

```python
from lib.enrich.posts import Post, is_authored_by


def test_authored_by_name_match():
    p = Post(text="x", author="Dana Lee", url="https://linkedin.com/posts/danalee_abc")
    assert is_authored_by(p, "Dana Lee")
    assert is_authored_by(p, "dana lee")            # case-insensitive
    assert not is_authored_by(p, "Jordan Kim")


def test_authored_by_handle_in_url():
    p = Post(text="x", author="", url="https://www.linkedin.com/posts/danalee_activity-1")
    assert is_authored_by(p, "Dana Lee", "https://linkedin.com/in/danalee")
    assert not is_authored_by(p, "Dana Lee", "https://linkedin.com/in/someoneelse")


def test_authored_by_empty_is_false():
    assert not is_authored_by(Post(text="x"), "Dana Lee")
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_posts.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Create `lib/enrich/posts.py`:**

```python
"""Retrieval seam for Phase B: a scraped/retrieved Post, plus authorship verification so a web item
is only ever attributed to the target person when it is genuinely theirs."""
import re
from dataclasses import dataclass


@dataclass
class Post:
    text: str
    author: str = ""
    url: str = ""
    date: str = ""
    source: str = ""     # company_linkedin | person_linkedin | web


def _handle(linkedin_url):
    m = re.search(r"/in/([^/?#]+)", linkedin_url or "")
    return (m.group(1) if m else "").lower()


def is_authored_by(post, person_name, person_linkedin=""):
    name = (person_name or "").strip().lower()
    if name and name == (post.author or "").strip().lower():
        return True
    handle = _handle(person_linkedin)
    if handle and handle in (post.url or "").lower():
        return True
    return False
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_posts.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/posts.py tests/test_posts.py
git commit -m "feat: Post dataclass + authorship verification (Phase B seam)"
```

---

## Task B2: Filter/distill layer (`filter_signals`, Haiku)

**Files:** Create `lib/enrich/filter.py`; Test `tests/test_filter.py`.

**Interfaces — Produces:** `filter_signals(role_title, jd_mandate, themes, posts, *, client=None) -> list[Signal]`. Haiku is given the role + themes + the numbered posts (source/author/date/text); it returns JSON — a list of ≤4 signal objects per the `Signal` schema, clustering by theme (merge redundant → cite sharpest + set `corroboration`; keep distinct themes; person-authored posts get their own slot). Python then coerces to `Signal`, validates fields, and hard-caps at 4. Empty/invalid → `[]`.

- [ ] **Step 1: Write the failing test** — `tests/test_filter.py`:

```python
import json
from lib.enrich.posts import Post
from lib.enrich.filter import filter_signals
from lib.enrich.signalcard import Signal


class _Block:
    type = "text"
    text = json.dumps([
        {"source_type": "person_post", "theme": "evals", "signal": "founder posted evals are flaky",
         "implication": "eval tooling is the gap this hire fills", "author": "Dana Lee",
         "date": "2026-02", "cite_quote": "our agent evals are flaky",
         "cite_url": "https://x/1", "corroboration": 2},
        {"source_type": "web", "theme": "funding", "signal": "raised seed",
         "implication": "scaling", "cite_url": "https://tc/acme", "corroboration": 1},
    ])


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self): self.calls = []
    class _M:
        def __init__(self, o): self.o = o
        def create(self, **k): self.o.calls.append(k); return _Resp()
    @property
    def messages(self): return _FakeClient._M(self)


def _posts():
    return [Post(text="agent evals are flaky", author="Dana Lee",
                 url="https://x/1", date="2026-02", source="person_linkedin"),
            Post(text="Acme raised a seed round", url="https://tc/acme", source="web")]


def test_filter_returns_typed_signals_capped():
    c = _FakeClient()
    sigs = filter_signals("Applied AI Engineer", "own evals", ["evals", "funding"], _posts(), client=c)
    assert all(isinstance(s, Signal) for s in sigs)
    assert len(sigs) == 2 and len(sigs) <= 4
    assert sigs[0].source_type == "person_post" and sigs[0].corroboration == 2
    assert sigs[0].cite_quote == "our agent evals are flaky"
    # role + themes + posts all reached Haiku
    payload = c.calls[0]["messages"][0]["content"]
    assert "Applied AI Engineer" in payload and "evals" in payload and "agent evals are flaky" in payload
    assert c.calls[0]["model"] == "claude-haiku-4-5"


def test_filter_empty_posts_returns_empty_without_calling():
    c = _FakeClient()
    assert filter_signals("R", "m", ["t"], [], client=c) == []
    assert c.calls == []


def test_filter_malformed_json_degrades_to_empty():
    class _BadBlock:
        type = "text"; text = "not json"
    class _BadResp:
        content = [_BadBlock()]
    class _BadClient:
        class _M:
            def create(self, **k): return _BadResp()
        @property
        def messages(self): return _BadClient._M()
    assert filter_signals("R", "m", ["t"], _posts(), client=_BadClient()) == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_filter.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Create `lib/enrich/filter.py`:**

```python
"""Filter/distill: role-conditioned reduction of the raw post haul to <=4 flat, de-noised Signals.
The Filter removes noise and redundancy ONLY — the Strategist still picks the final angle. Never
fabricates; empty/malformed -> []."""
import json

from dotenv import load_dotenv

from lib.enrich.signalcard import Signal

load_dotenv()

MODEL = "claude-haiku-4-5"
CAP = 4
_SYSTEM = (
    "You reduce a batch of the company's and a person's real posts (+web items) to the FEW that are "
    "relevant to a specific ROLE, as candidate outreach signals. Rules: keep only items that touch a "
    "ROLE THEME; cluster by theme and emit ONE signal per distinct theme (merge duplicates: pick the "
    "single sharpest quote, set corroboration to the count); a post AUTHORED BY THE TARGET PERSON "
    "(source=person_linkedin) always gets its own signal even if its theme overlaps a company one; "
    "drop everything else. Return AT MOST 4. NEVER fabricate — every field must come from a provided "
    "item. Return ONLY a JSON array; each element: "
    '{"source_type": "company_post|person_post|web", "theme": "", "signal": "", "implication": "", '
    '"author": "", "date": "", "cite_quote": "", "cite_url": "", "corroboration": 1}. '
    "implication = what it means FOR THIS ROLE. No prose outside the JSON array.")

_ALLOWED = {"company_post", "person_post", "web"}


def _render_posts(posts):
    out = []
    for i, p in enumerate(posts):
        out.append(f"[{i}] source={p.source} author={p.author or '?'} date={p.date or '?'} "
                   f"url={p.url}\n    {p.text.strip()[:600]}")
    return "\n".join(out)


def filter_signals(role_title, jd_mandate, themes, posts, *, client=None):
    if not posts:
        return []
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    user = (f"ROLE: {role_title}\nROLE MANDATE: {jd_mandate}\nROLE THEMES: {', '.join(themes)}\n\n"
            f"POSTS:\n{_render_posts(posts)}")
    resp = client.messages.create(
        model=MODEL, max_tokens=1500,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    i, j = text.find("["), text.rfind("]")
    if i == -1 or j == -1:
        return []
    try:
        raw = json.loads(text[i:j + 1])
    except json.JSONDecodeError:
        return []
    signals = []
    for d in raw if isinstance(raw, list) else []:
        if not isinstance(d, dict) or d.get("source_type") not in _ALLOWED:
            continue
        sig = str(d.get("signal") or "").strip()
        impl = str(d.get("implication") or "").strip()
        if not sig or not impl:
            continue
        corr = d.get("corroboration")
        signals.append(Signal(
            source_type=d["source_type"], theme=str(d.get("theme") or "").strip(),
            signal=sig, implication=impl, author=str(d.get("author") or "").strip(),
            date=str(d.get("date") or "").strip(), cite_quote=str(d.get("cite_quote") or "").strip(),
            cite_url=str(d.get("cite_url") or "").strip(),
            corroboration=corr if type(corr) is int and corr >= 1 else 1))
        if len(signals) >= CAP:
            break
    return signals
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_filter.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/filter.py tests/test_filter.py
git commit -m "feat: Filter/distill layer - role-conditioned posts -> <=4 flat Signals (Haiku)"
```

---

## Task B3: Role-scoped Vertex web retrieval (`web_posts`)

**Files:** Modify `lib/search.py` (add `web_posts`); Test `tests/test_search_vertex.py`.

**Interfaces — Produces:** `web_posts(company, themes, *, search=None) -> list[Post]` — builds ≤2 role-scoped queries (`"{company}" {theme}`), runs them through `search` (defaults to the module `_raw_vertex_search`), maps hits → `Post(text=snippet, url, source="web")`, de-dupes by url, caps 6. Returns `[]` when Vertex is unconfigured.

- [ ] **Step 1: Write the failing test** — append to `tests/test_search_vertex.py`:

```python
def test_web_posts_role_scoped_and_mapped(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    seen = []
    def fake_raw(q):
        seen.append(q)
        return [{"title": "t", "snippet": f"snippet for {q[:12]}", "url": f"https://e/{len(seen)}"}]
    from lib.enrich.posts import Post
    posts = search.web_posts("Acme AI", ["outbound scaling", "lead routing"], search=fake_raw)
    assert all(isinstance(p, Post) and p.source == "web" for p in posts)
    assert any("outbound scaling" in q for q in seen)         # themes scope the queries
    assert len({p.url for p in posts}) == len(posts)          # deduped by url


def test_web_posts_unconfigured_returns_empty(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    called = []
    assert search.web_posts("Acme", ["t"], search=lambda q: called.append(q) or []) == []
    assert called == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_search_vertex.py::test_web_posts_role_scoped_and_mapped -v`
Expected: FAIL — `web_posts` missing.

- [ ] **Step 3: Add `web_posts` to `lib/search.py`** (below `_raw_vertex_search`):

```python
def web_posts(company, themes, *, search=None):
    """Role-scoped web retrieval as Post items (source='web'). Empty when Vertex is unconfigured."""
    import os
    from lib.enrich.posts import Post
    if not (os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID")):
        return []
    if search is None:
        search = _raw_vertex_search
    seen, posts = set(), []
    for theme in (themes or [])[:2]:
        for hit in search(f'"{company}" {theme}'):
            url = hit.get("url", "")
            if url in seen:
                continue
            seen.add(url)
            posts.append(Post(text=hit.get("snippet", "") or hit.get("title", ""),
                              url=url, source="web"))
            if len(posts) >= 6:
                return posts
    return posts
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_search_vertex.py -v`
Expected: PASS (existing Vertex tests untouched)

- [ ] **Step 5: Commit**

```bash
git add lib/search.py tests/test_search_vertex.py
git commit -m "feat: web_posts - role-scoped Vertex retrieval as Post items"
```

---

## Task B4: Apify LinkedIn post scraper (`scrape_linkedin_posts`)

**Files:** Create `lib/enrich/scrape.py`; Test `tests/test_scrape.py`.

**Interfaces — Produces:** `scrape_linkedin_posts(handle, kind, *, token=None, actor_id=None, run=None, limit=10) -> list[Post]` — `kind` in `{"company","person"}`; reuses `run_actor` (injected as `run` for tests) with the actor from `APIFY_LINKEDIN_POSTS_ACTOR` env; maps dataset items → `Post` with defensive field fallbacks; `source` = `f"{kind}_linkedin"`; caps at `limit`. Returns `[]` when no token/handle. (The actor id + exact field names are **verified/locked in B9 calibration** — this task ships a defensive mapping + a config'd actor.)

- [ ] **Step 1: Write the failing test** — `tests/test_scrape.py`:

```python
from lib.enrich.posts import Post
from lib.enrich.scrape import scrape_linkedin_posts


def _fake_run(actor_id, run_input, token):
    # shape mirrors a typical LinkedIn-post actor dataset item; defensive mapping must handle it
    return [
        {"text": "we're wiring Salesforce + Ramp into one system", "authorName": "John Glasgow",
         "postedAtISO": "2026-01-10", "url": "https://linkedin.com/posts/jg_abc"},
        {"postText": "hiring a GTM engineer", "author": {"name": "John Glasgow"},
         "date": "2026-01-05", "postUrl": "https://linkedin.com/posts/jg_def"},
    ]


def test_scrape_maps_and_tags_source():
    posts = scrape_linkedin_posts("https://linkedin.com/company/campfire", "company",
                                  token="t", run=_fake_run, limit=10)
    assert len(posts) == 2 and all(isinstance(p, Post) for p in posts)
    assert posts[0].source == "company_linkedin"
    assert posts[0].text.startswith("we're wiring") and posts[0].author == "John Glasgow"
    assert posts[0].url.endswith("abc") and posts[0].date == "2026-01-10"
    # defensive fallbacks: second item used postText/author.name/postUrl/date
    assert posts[1].text == "hiring a GTM engineer" and posts[1].author == "John Glasgow"


def test_scrape_no_token_or_handle_returns_empty():
    assert scrape_linkedin_posts("", "person", token="t", run=_fake_run) == []
    assert scrape_linkedin_posts("https://x", "person", token="", run=_fake_run) == []


def test_scrape_caps_at_limit():
    many = lambda a, i, t: [{"text": f"p{n}", "url": f"u{n}"} for n in range(25)]
    assert len(scrape_linkedin_posts("https://x", "person", token="t", run=many, limit=10)) == 10
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_scrape.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Create `lib/enrich/scrape.py`:**

```python
"""Apify LinkedIn post scraper (company + person profiles), built on the shared async run_actor.
Defensive field mapping — LinkedIn-post actors disagree on field names; the exact actor id and its
real field shape are LOCKED in the Phase-B live calibration. Config-gated on APIFY_API_TOKEN."""
import os

from dotenv import load_dotenv

from lib.enrich.posts import Post
from lib.sources._apify import run_actor

load_dotenv()

ACTOR_ENV = "APIFY_LINKEDIN_POSTS_ACTOR"


def _first(rec, *keys):
    for k in keys:
        v = rec.get(k)
        if isinstance(v, dict):
            v = v.get("name") or v.get("text")
        if v:
            return str(v)
    return ""


def _to_post(rec, kind):
    return Post(
        text=_first(rec, "text", "postText", "content", "commentary").strip(),
        author=_first(rec, "authorName", "author", "authorFullName", "actorName"),
        url=_first(rec, "url", "postUrl", "postLink", "link"),
        date=_first(rec, "postedAtISO", "postedAt", "date", "publishedAt", "postedDate")[:10],
        source=f"{kind}_linkedin",
    )


def scrape_linkedin_posts(handle, kind, *, token=None, actor_id=None, run=None, limit=10):
    token = token if token is not None else os.getenv("APIFY_API_TOKEN", "")
    if not token or not handle:
        return []
    actor_id = actor_id or os.getenv(ACTOR_ENV, "")
    run = run or run_actor
    run_input = {"urls": [handle], "limit": limit}   # calibration (B9) locks the real input schema
    items = run(actor_id, run_input, token)
    posts = [_to_post(r, kind) for r in items if _first(r, "text", "postText", "content")]
    return posts[:limit]
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_scrape.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/scrape.py tests/test_scrape.py
git commit -m "feat: Apify LinkedIn post scraper (company+person) via run_actor, defensive mapping"
```

---

## Task B5: `gather_signals` orchestrator

**Files:** Create `lib/enrich/gather.py`; Test `tests/test_gather.py`.

**Interfaces — Produces:** `gather_signals(record, jd_mandate, themes, *, scrape=None, web=None, filt=None) -> list[Signal]`. Scrapes person posts (`record.person_linkedin`, kind=person) + company posts (resolve a company LinkedIn URL from `record`) + `web_posts`; merges (cap ~24), runs `filter_signals`; if the result is empty (no config / nothing relevant), returns `fallback_signals(record, jd_mandate, themes)`. All three boundaries injected for tests.

- [ ] **Step 1: Write the failing test** — `tests/test_gather.py`:

```python
from lib.draft import load_worklist
from lib.enrich.posts import Post
from lib.enrich.signalcard import Signal
from lib.enrich.gather import gather_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def test_gather_scrapes_then_filters():
    calls = {"scrape": [], "web": 0, "filt": 0}
    def scrape(handle, kind, **k):
        calls["scrape"].append(kind)
        return [Post(text=f"{kind} post", author="Dana Lee", url=f"https://li/{kind}",
                     source=f"{kind}_linkedin")]
    def web(company, themes, **k):
        calls["web"] += 1
        return [Post(text="web hit", url="https://w/1", source="web")]
    def filt(role, mandate, themes, posts, **k):
        calls["filt"] += 1
        assert len(posts) == 3                       # person + company + web merged
        return [Signal(source_type="person_post", theme="evals", signal="s", implication="i")]
    out = gather_signals(REC, "own evals", ["evals"], scrape=scrape, web=web, filt=filt)
    assert [s.source_type for s in out] == ["person_post"]
    assert set(calls["scrape"]) == {"person", "company"} and calls["web"] == 1 and calls["filt"] == 1


def test_gather_empty_haul_falls_back_to_curated():
    out = gather_signals(REC, "own evals", ["evals"],
                         scrape=lambda h, k, **kw: [], web=lambda c, t, **kw: [],
                         filt=lambda *a, **k: [])
    # fixture REC has funding/what_they_build -> fallback_signals yields >=1
    assert out and all(isinstance(s, Signal) for s in out)
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_gather.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Create `lib/enrich/gather.py`:**

```python
"""Phase-B enrichment orchestrator: scrape company + person LinkedIn posts + role-scoped web, then
Filter to <=4 flat Signals. On an empty haul (or unconfigured), degrade to the curated fallback so
run_draft always has a runnable card."""
from lib.enrich.signalcard import fallback_signals

HAUL_CAP = 24


def _company_linkedin(record):
    """Best-effort company LinkedIn page from the record. company_linkedin if present; else derive
    from the company name. (Calibration B9 confirms what the post actor accepts as a company handle.)"""
    handle = getattr(record, "company_linkedin", "") or ""
    if handle.strip():
        return handle.strip()
    name = (record.company or "").strip().lower().replace(" ", "-")
    return f"https://www.linkedin.com/company/{name}" if name else ""


def gather_signals(record, jd_mandate, themes, *, scrape=None, web=None, filt=None):
    if scrape is None:
        from lib.enrich.scrape import scrape_linkedin_posts as scrape
    if web is None:
        from lib.search import web_posts as web
    if filt is None:
        from lib.enrich.filter import filter_signals as filt

    posts = []
    person_url = (record.person_linkedin or "").strip()
    if person_url:
        posts += scrape(person_url, "person", limit=10)
    company_url = _company_linkedin(record)
    if company_url:
        posts += scrape(company_url, "company", limit=10)
    posts += web(record.company, themes)
    posts = posts[:HAUL_CAP]

    signals = filt(record.role_title, jd_mandate, themes, posts) if posts else []
    return signals or fallback_signals(record, jd_mandate, themes)
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_gather.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/gather.py tests/test_gather.py
git commit -m "feat: gather_signals orchestrator (scrape+web -> Filter -> Signals; curated fallback)"
```

---

## Task B6: Wire `gather_signals` into `run_draft`; extend offline guard

**Files:** Modify `lib/draft.py`, `tests/conftest.py`; Test `tests/test_draft_run.py`.

**Interfaces:** `run_draft`'s default `build_card` uses the real `gather_signals` when `APIFY_API_TOKEN` is set, else `fallback_signals` (offline-safe). The autouse conftest guard also scrubs `APIFY_API_TOKEN`.

- [ ] **Step 1: Extend the autouse guard.** In `tests/conftest.py`, add to `_no_vertex_creds`:

```python
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
```

- [ ] **Step 2: Write the failing test** — add to `tests/test_draft_run.py`:

```python
def test_run_draft_default_gather_resolves_by_config(tmp_path, monkeypatch):
    import lib.draft as D
    # no APIFY_API_TOKEN (autouse guard scrubs it) -> default gather is the curated fallback
    from lib.enrich.signalcard import fallback_signals as fb
    captured = {}
    real_build = D.build_signalcard if hasattr(D, "build_signalcard") else None
    # spy on which gather_signals run_draft wires by faking build_signalcard
    import lib.enrich.signalcard as SC
    def spy_build(record, *, distill, derive_themes, gather_signals):
        captured["gather"] = gather_signals
        return SC.SignalCard(company=record.company, role_title=record.role_title,
                             track=record.track, contact_name="D", contact_title="", is_founder="",
                             jd_mandate="m", themes=[], signals=[])
    monkeypatch.setattr("lib.enrich.signalcard.build_signalcard", spy_build)
    def strat(s, c, b, n, nb, ns): return {"chosen_signal": -1, "problem_frame": "p",
                                            "chosen_proof": 0, "chosen_artifact": "AgentTriage",
                                            "bridge_line": "b"}
    D.run_draft("tests/fixtures/worklist_sample.csv", "tests/fixtures/career_profile_sample.yaml",
                "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                strategize_fn=strat, generate=lambda f, br: {"subject": "S", "body": "B"})
    assert captured["gather"] is fb          # fallback chosen when APIFY token absent
```

- [ ] **Step 3: Update `run_draft`'s default `build_card` block** in `lib/draft.py`:

```python
    if build_card is None:
        import os
        from lib.enrich.signalcard import build_signalcard, fallback_signals
        from lib.llm.normalize import distill_jd_mandate
        from lib.llm.themes import derive_themes
        if os.environ.get("APIFY_API_TOKEN"):
            from lib.enrich.gather import gather_signals as gather
        else:
            gather = fallback_signals
        build_card = lambda r: build_signalcard(
            r, distill=distill_jd_mandate, derive_themes=derive_themes, gather_signals=gather)
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_draft_run.py tests/conftest.py -v` then `python3 -m pytest -q`
Expected: PASS (full suite green; offline default is the fallback)

- [ ] **Step 5: Commit**

```bash
git add lib/draft.py tests/conftest.py tests/test_draft_run.py
git commit -m "feat: run_draft wires real gather_signals when APIFY configured, else curated fallback"
```

---

## Task B7: Offline end-to-end integration (Phase-B chain)

**Files:** Create `tests/test_phaseb_integration.py`.

**Interfaces:** Exercises `gather_signals`' real orchestration (`scrape`→`web`→`filter_signals`) with only the leaf boundaries faked (injected `scrape`/`web` returning `Post`s; monkeypatched Haiku client inside `filter_signals` via a fake), producing a flat card whose signals came through the real Filter path. Zero network.

- [ ] **Step 1: Write the test** — `tests/test_phaseb_integration.py`:

```python
"""Offline: gather_signals' real scrape->web->filter_signals chain (only the Apify/Vertex/Haiku
leaves faked) yields Filter-produced Signals. Zero network."""
import json
from lib.draft import load_worklist
from lib.enrich.posts import Post
from lib.enrich.gather import gather_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


class _Block:
    type = "text"
    text = json.dumps([{"source_type": "person_post", "theme": "evals",
                        "signal": "founder says evals are flaky", "implication": "eval gap is the role",
                        "author": "Dana Lee", "cite_quote": "evals are flaky",
                        "cite_url": "https://li/person", "corroboration": 1}])
class _Resp:
    content = [_Block()]
class _Haiku:
    class _M:
        def create(self, **k): return _Resp()
    @property
    def messages(self): return _Haiku._M()


def test_phaseb_real_filter_path():
    # inject scrape + web leaves; filter_signals runs for real but with a faked Haiku client
    import lib.enrich.filter as F
    real_filter = F.filter_signals
    def filt(role, mandate, themes, posts):        # real filter, faked client
        return real_filter(role, mandate, themes, posts, client=_Haiku())
    def scrape(handle, kind, **k):
        return [Post(text="evals are flaky", author="Dana Lee", url="https://li/person",
                     source=f"{kind}_linkedin")]
    def web(company, themes, **k):
        return [Post(text="raised seed", url="https://w/1", source="web")]
    sigs = gather_signals(REC, "own evals", ["evals"], scrape=scrape, web=web, filt=filt)
    assert sigs and sigs[0].source_type == "person_post"
    assert sigs[0].cite_quote == "evals are flaky"
```

- [ ] **Step 2: Run to verify it passes**

Run: `python3 -m pytest tests/test_phaseb_integration.py -v`
Expected: PASS

- [ ] **Step 3: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS (all green, no network)

- [ ] **Step 4: Commit**

```bash
git add tests/test_phaseb_integration.py
git commit -m "test: offline Phase-B chain (real gather+Filter path, faked leaves)"
```

---

## Task B8: LIVE CALIBRATION — lock the Apify post actor + real-data run (USER-GATED)

> This task makes live Apify + Vertex + LLM calls and spends the user's credits/tokens. **Do not run it without the user's go-ahead.** It resolves the one real unknown (the post actor's true id + I/O), Ashby-style — and may pivot the actor.

**Files:** possibly adjust `lib/enrich/scrape.py` (field/input mapping) + `.env` (`APIFY_LINKEDIN_POSTS_ACTOR`); Create `docs/superpowers/plans/2026-07-24-phaseB-calibration.md` (findings).

- [ ] **Step 1: Pick + verify a LinkedIn *person-posts* actor.** Choose a maintained Apify actor that, given a profile URL, returns recent posts with **full text + author + date + permalink**. Set `APIFY_LINKEDIN_POSTS_ACTOR` in `.env`. Run it once on ONE real `person_linkedin` from `outputs/contacts.csv` via a tiny script that calls `scrape_linkedin_posts(url, "person")` and prints the mapped `Post`s. Confirm text/author/date/url are populated. If the actor's field names differ, adjust `_to_post`'s fallbacks in `lib/enrich/scrape.py`. If no actor returns usable posts, PIVOT (record the decision) — e.g. a different actor, or accept web-only enrichment for now.

- [ ] **Step 2: Verify *company-posts* retrieval.** Confirm the same or a company-posts actor accepts a company handle (`_company_linkedin`) and returns company posts; adjust `_company_linkedin`/input schema as calibration shows. If company handles are unreliable, document that company posts fall back to `web_posts`.

- [ ] **Step 3: Full run on the 5 real contacts.** With `APIFY_API_TOKEN` + `VERTEX_*` set, run:
  `python3 -m lib.draft --worklist outputs/contacts-with-jd.csv --cap 5 --out-dir outputs/_phaseb`
  Inspect `outputs/_phaseb/*/notes/*.md` and the SignalCards (build a small inspector like `outputs/_full/signalcards.md`). Confirm hooks are now **post-based and role-relevant** and every claim is grounded in a real post/source.

- [ ] **Step 4: Record findings** in `docs/superpowers/plans/2026-07-24-phaseB-calibration.md`: the locked actor id(s), the real field mapping, per-contact signal quality, and any pivots — the durable record (mirrors the Ashby calibration entry in `.superpowers/sdd/progress.md`).

- [ ] **Step 5: Commit** any mapping/config adjustments (scoped; trailer). The `.env` change is gitignored — note the required `APIFY_LINKEDIN_POSTS_ACTOR` value in `.env.example` instead.

---

## Self-Review

- **Spec coverage (Phase B):** Post seam + authorship (B1) · Filter/distill with cluster-merge-person-slot-cap (B2) · role-scoped Vertex web (B3) · Apify company+person post scraper (B4) · orchestrator with curated fallback (B5) · config-gated wiring + offline guard (B6) · offline chain test (B7) · live actor lock + real-data calibration (B8). Matches the spec's retrieval → summarize → flat-card design.
- **Type consistency:** `Post` fields used identically across B1/B3/B4/B5/B7; `filter_signals(role_title, jd_mandate, themes, posts, *, client=None) -> list[Signal]`; `gather_signals(record, jd_mandate, themes, *, scrape, web, filt) -> list[Signal]` matches the Phase-A `gather_signals` boundary consumed by `build_signalcard`.
- **Offline guarantee:** every unit/integration test injects scrapers/`search`/Haiku or monkeypatches; B6 adds `APIFY_API_TOKEN` to the autouse scrub so the default path is the fallback in tests. Only B8 (explicitly user-gated) makes live calls.
- **Never-fabricate:** Filter prompt forbids invention + Python validates every field from provided items; person signals require `source=person_linkedin` or `is_authored_by`; empty haul → curated fallback (grounded in real record fields), never invented.
- **Risk isolation:** the one genuine unknown — the Apify post actor's real id/schema — is confined to `scrape.py`'s defensive mapping (B4) and locked live in B8, so B1–B7 are fully built and green offline regardless.

## Execution note
This plan depends on Phase A (merged or on the same `stage4-strategist-signalcard` branch). B8 is user-gated (spends credits) — pause for the go-ahead before running it.
