# Founder Research via Vertex → SignalCard → Strategist — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the shallow, unwired `vertex_search` into genuine founder research (the founder's own recent public voice on web/X/LinkedIn + company events), auto-wire it into Stage 4 so the SignalCard carries it, and let the Strategist weigh it.

**Architecture:** Founder research stays in `lib/search.py` as a Vertex AI Search + Haiku-extraction adapter — no new provider, no scraper. `vertex_search` fans out into two *targeted* queries (the founder's own posts, then company events), merges/de-dupes the hits, and hands them to the existing Haiku extractor, which fills the SignalCard's existing person/company fields. A `resolve_search()` resolver auto-selects the live adapter when Vertex creds are present and the offline `noop_search` otherwise, so `run_draft` "just works" with founder research when configured and makes zero network calls when not. The Strategist already reads these fields; we strengthen its guidance and surface which fields are citation-backed.

**Tech Stack:** Python 3, `google-cloud-discoveryengine` (Vertex AI Search, already used by `_raw_vertex_search`), `anthropic` (Haiku `claude-haiku-4-5` extraction), `pytest`.

## Global Constraints

These bind every task. Copy the exact values; do not paraphrase.

- **DRAFT-ONLY.** This feature adds no send path and touches none. No `.send(`, `messages().send`, `drafts().send`, `smtp`, `def send`, `send_message` anywhere.
- **Never fabricate.** Founder research returns `{}` when Vertex is unconfigured or nothing genuine is found. The Haiku extractor leaves any field empty unless a hit clearly supports it. **Empty person/product fields are a normal, common, valid state** — render honestly, never invent a post, opinion, metric, or event.
- **Config-gated, offline-safe.** No live Vertex call happens unless BOTH `VERTEX_PROJECT_ID` and `VERTEX_ENGINE_ID` are set in the environment. Every test makes zero network/API calls (fakes/monkeypatch only).
- **Keys from `.env` only; never printed/logged.** Vertex creds come from `VERTEX_*` env vars; never echo them.
- **Cost bound.** At most **2 Vertex queries + 1 Haiku extraction per contact**, capped total hits at 8. Founder research is deterministic Python off the main agent — sustainable by construction.
- **X/LinkedIn via the public-web engine only.** Site-scoped queries (`site:x.com`, `site:linkedin.com`, …). **No dedicated X/LinkedIn scraper** (deferred to Phase 2). Assumes `VERTEX_ENGINE_ID` points to a web-search / grounded engine.
- **Reuse existing SignalCard fields** — `person_recent_signal`, `person_built`, `product_friction`, `why_now`, `sources`. **No new fields, no schema churn.**
- **Models unchanged.** Extraction Haiku `claude-haiku-4-5`; Strategist Sonnet `claude-sonnet-5`.
- **All boundaries stay injectable.** Every existing test stays green. Do not break the offline guarantee of `tests/test_pipeline_integration.py`.
- **Commit trailer** on every commit:
  ```
  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01NETQQPUHSUjB9783nmtK6L
  ```

---

## File Structure

| File | Responsibility | Change |
|---|---|---|
| `lib/search.py` | Founder-research adapters: query building, multi-query fan-out, Vertex `vertex_search`, `noop_search`, `resolve_search` | Modify (extend) |
| `lib/llm/normalize.py` | Haiku extraction: strengthen `_EXTRACT_SYSTEM` to capture the founder's own voice vs. their track record | Modify |
| `lib/enrich/signalcard.py` | `SignalCard.to_prompt()` surfaces which fields are citation-backed (`SOURCES:`) | Modify |
| `lib/draft.py` | `run_draft` gains a `web` tri-state that resolves the search adapter; CLI gains `--no-web` | Modify |
| `4-strategy.md` | Strengthen the `person` angle: fields come from founder research; prefer them when a genuine founder POV is present; cite honestly | Modify |
| `tests/test_search_vertex.py` | Query-builder, fan-out, config-gate, and resolver tests | Modify + add |
| `tests/test_normalize.py` | Extraction sends the founder-voice prompt | Modify + add |
| `tests/test_signalcard.py` | `SOURCES:` render | Modify + add |
| `tests/test_pipeline_integration.py` | Force `web=False` to preserve its offline guarantee | Modify |
| `tests/test_founder_research_integration.py` | End-to-end: founder research reaches the Strategist; `--no-web` makes no live call | Create |

---

## Task 1: Targeted founder-research query builder

**Files:**
- Modify: `lib/search.py`
- Test: `tests/test_search_vertex.py`

**Interfaces:**
- Produces: `_founder_queries(company: str, person: str) -> list[str]` — returns a person-focused query (only when `person` is non-empty) followed by a company-focused query.

- [ ] **Step 1: Write the failing test** — append to `tests/test_search_vertex.py`:

```python
def test_founder_queries_person_and_company():
    qs = search._founder_queries("Acme AI", "Dana Lee")
    assert len(qs) == 2
    person_q, company_q = qs
    assert "Dana Lee" in person_q
    assert "x.com" in person_q and "linkedin" in person_q      # web/X targeting, no scraper
    assert "Acme AI" in company_q
    assert "funding" in company_q or "launch" in company_q      # company-event targeting


def test_founder_queries_skips_person_when_absent():
    qs = search._founder_queries("Acme AI", "")
    assert len(qs) == 1
    assert "Acme AI" in qs[0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_search_vertex.py::test_founder_queries_person_and_company tests/test_search_vertex.py::test_founder_queries_skips_person_when_absent -v`
Expected: FAIL — `AttributeError: module 'lib.search' has no attribute '_founder_queries'`

- [ ] **Step 3: Add `_founder_queries` to `lib/search.py`** (place it directly above `_raw_vertex_search`):

```python
def _founder_queries(company, person):
    """Targeted founder-research queries: the founder's OWN recent public voice first, then company
    events. X/LinkedIn come through the public-web engine via site-scoped terms — no dedicated
    scraper (Phase 2). The person query is skipped when no person is known."""
    company, person = company.strip(), person.strip()
    queries = []
    if person:
        queries.append(
            f'"{person}" {company} (site:x.com OR site:twitter.com OR site:linkedin.com '
            f'OR podcast OR interview OR blog) recent post OR thread'
        )
    queries.append(
        f'"{company}" (launch OR announcement OR funding OR "now hiring" OR changelog '
        f'OR incident OR outage) recent'
    )
    return queries
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_search_vertex.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/search.py tests/test_search_vertex.py
git commit -m "feat: targeted founder-research query builder (web/X + company events)"
```

---

## Task 2: Multi-query fan-out with merge + de-dupe

**Files:**
- Modify: `lib/search.py`
- Test: `tests/test_search_vertex.py`

**Interfaces:**
- Consumes: `_founder_queries` (Task 1); a `raw_search: Callable[[str], list[dict]]` injected by the caller.
- Produces: `_search_founder(company: str, person: str, raw_search) -> list[dict]` — runs every founder query through `raw_search`, concatenates the `{title, snippet, url}` hits, de-dupes by `url` (falling back to `title`), and caps the merged list at 8.

- [ ] **Step 1: Write the failing test** — append to `tests/test_search_vertex.py`:

```python
def test_search_founder_merges_and_dedupes():
    calls = []

    def fake_raw(query):
        calls.append(query)
        # person query returns a post; company query repeats it + adds one new hit
        if "x.com" in query:
            return [{"title": "Dana on evals", "snippet": "evals are broken",
                     "url": "https://x.com/dana/1"}]
        return [{"title": "Dana on evals", "snippet": "dup", "url": "https://x.com/dana/1"},
                {"title": "Acme raises seed", "snippet": "", "url": "https://tc.com/acme"}]

    hits = search._search_founder("Acme AI", "Dana Lee", fake_raw)
    assert len(calls) == 2                                   # both queries ran
    urls = [h["url"] for h in hits]
    assert urls == ["https://x.com/dana/1", "https://tc.com/acme"]   # deduped, order preserved


def test_search_founder_caps_at_eight():
    def fake_raw(query):
        return [{"title": f"t{i}", "snippet": "", "url": f"https://e/{query[:3]}/{i}"}
                for i in range(6)]

    hits = search._search_founder("Acme", "Dana", fake_raw)   # 2 queries * 6 = 12 unique
    assert len(hits) == 8
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_search_vertex.py::test_search_founder_merges_and_dedupes -v`
Expected: FAIL — `AttributeError: module 'lib.search' has no attribute '_search_founder'`

- [ ] **Step 3: Add `_search_founder` to `lib/search.py`** (place it below `_raw_vertex_search`):

```python
def _search_founder(company, person, raw_search):
    """Run each founder-research query through raw_search, merge hits, de-dupe by URL (then title),
    cap the merged list at 8 to bound cost/prompt size."""
    seen, merged = set(), []
    for query in _founder_queries(company, person):
        for hit in raw_search(query):
            key = hit.get("url") or hit.get("title", "")
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(hit)
            if len(merged) >= 8:
                return merged
    return merged
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_search_vertex.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lib/search.py tests/test_search_vertex.py
git commit -m "feat: fan-out founder-research queries, merge + de-dupe hits"
```

---

## Task 3: Strengthen the extractor for the founder's own voice

**Files:**
- Modify: `lib/llm/normalize.py`
- Test: `tests/test_normalize.py`

**Interfaces:**
- Consumes/Produces: `extract_enrichment(company, person, hits, client=None) -> dict` — unchanged signature; the change is the `_EXTRACT_SYSTEM` prompt it sends, which now distinguishes the founder's own recent words (`person_recent_signal`) from their track record (`person_built`).

- [ ] **Step 1: Write the failing test** — add to `tests/test_normalize.py` (reuse the `_FakeClient` capture pattern already in the file):

```python
def test_extract_sends_founder_voice_prompt():
    c = _FakeClient()      # its create() records kwargs and returns "owns lead routing..."
    hits = [{"title": "t", "snippet": "s", "url": "https://x.com/d/1"}]
    extract_enrichment("Acme AI", "Dana Lee", hits, client=c)
    sys_text = c.calls[0]["system"][0]["text"]
    assert "person_recent_signal" in sys_text
    assert "own recent public" in sys_text.lower()       # founder's own voice, not company news
    assert "person_built" in sys_text
    assert "never fabricate" in sys_text.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_normalize.py::test_extract_sends_founder_voice_prompt -v`
Expected: FAIL — `own recent public` not yet in the prompt.

- [ ] **Step 3: Replace `_EXTRACT_SYSTEM` in `lib/llm/normalize.py`** with:

```python
_EXTRACT_SYSTEM = (
    "From the search hits, extract ONLY genuinely-supported fields for a cold email. Return JSON: "
    '{"why_now": "", "product_friction": "", "person_recent_signal": "", "person_built": "", '
    '"sources": {}}. Field meanings: '
    "person_recent_signal = the founder's OWN recent public words/opinion/post (their voice, ~1 line); "
    "person_built = what this person personally built or shipped before (their track record); "
    "why_now = a company-level trigger (funding, launch, hiring surge); "
    "product_friction = a concrete friction in their product or stack. "
    "Leave a field empty unless a hit clearly supports it — NEVER fabricate or infer beyond the hit. "
    "Put the supporting URL in sources keyed by field name.")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_normalize.py -v`
Expected: PASS (new test passes; `test_extract_enrichment_returns_empty_dict_on_malformed_json` still passes — degradation logic is untouched)

- [ ] **Step 5: Commit**

```bash
git add lib/llm/normalize.py tests/test_normalize.py
git commit -m "feat: extractor separates founder's own voice from track record"
```

---

## Task 4: Rebuild `vertex_search` on the fan-out + config-gate

**Files:**
- Modify: `lib/search.py`
- Test: `tests/test_search_vertex.py`

**Interfaces:**
- Consumes: `_search_founder` (Task 2), module-level `_raw_vertex_search` and `_extract_enrichment` (existing, monkeypatchable).
- Produces: `vertex_search(company: str, person: str) -> dict` — returns `{}` when Vertex is unconfigured or no hits are found; otherwise the extractor's dict.

- [ ] **Step 1: Update the existing test + add a gate test** in `tests/test_search_vertex.py`.

First, make `test_vertex_search_normalizes_hits` set the Vertex env (it must now pass the config-gate). Change its signature and add two `setenv` lines at the top of the body:

```python
def test_vertex_search_normalizes_hits(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    # Fake the discoveryengine search + the Haiku extractor so no live calls happen.
    def _fake_raw_search(query):
        return [{"title": "Dana on evals", "snippet": "flaky agent evals are hard",
                 "url": "https://x.com/danalee/status/1"}]

    def _fake_extract(company, person, hits, client=None):
        return {"person_recent_signal": "posted on flaky agent evals",
                "sources": {"person_recent_signal": hits[0]["url"]}}

    monkeypatch.setattr(search, "_raw_vertex_search", _fake_raw_search)
    monkeypatch.setattr(search, "_extract_enrichment", _fake_extract)
    out = search.vertex_search("Acme AI", "Dana Lee")
    assert out["person_recent_signal"] == "posted on flaky agent evals"
    assert out["sources"]["person_recent_signal"].startswith("https://x.com")
```

Then add the gate test:

```python
def test_vertex_search_returns_empty_when_unconfigured(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    called = []
    monkeypatch.setattr(search, "_raw_vertex_search", lambda q: called.append(q) or [])
    assert search.vertex_search("Acme AI", "Dana Lee") == {}
    assert called == []      # no live search attempted without creds
```

- [ ] **Step 2: Run tests to verify the gate test fails**

Run: `pytest tests/test_search_vertex.py::test_vertex_search_returns_empty_when_unconfigured -v`
Expected: FAIL — current `vertex_search` calls `_raw_vertex_search` regardless of env.

- [ ] **Step 3: Replace `vertex_search` in `lib/search.py`** with:

```python
def vertex_search(company, person):
    """Founder research via Vertex AI Search + Haiku extraction. Returns {} when Vertex is not
    configured or nothing genuine is found — never fabricates."""
    if not (os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID")):
        return {}
    hits = _search_founder(company, person, _raw_vertex_search)
    if not hits:
        return {}
    return _extract_enrichment(company, person, hits)
```

(`_raw_vertex_search` is referenced by name inside `vertex_search`, so `monkeypatch.setattr(search, "_raw_vertex_search", ...)` still intercepts it.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_search_vertex.py -v`
Expected: PASS (all query-builder, fan-out, normalize, and gate tests)

- [ ] **Step 5: Commit**

```bash
git add lib/search.py tests/test_search_vertex.py
git commit -m "feat: vertex_search runs founder fan-out, config-gated (empty without creds)"
```

---

## Task 5: `resolve_search` + auto-wire into `run_draft` (offline-safe)

**Files:**
- Modify: `lib/search.py`, `lib/draft.py`, `tests/test_pipeline_integration.py`
- Test: `tests/test_search_vertex.py` (resolver), `tests/test_pipeline_integration.py` (offline preserved)

**Interfaces:**
- Produces: `resolve_search() -> Callable[[str, str], dict]` — `vertex_search` when both Vertex env vars are set, else `noop_search`.
- Modifies: `run_draft(..., cap=10, *, web=None, build_card=None, strategize_fn=None, generate=None, push=None)`. `web` tri-state: `None` = auto (`resolve_search()`), `True` = force `vertex_search`, `False` = force `noop_search`. Only consulted when `build_card` is not injected.

- [ ] **Step 1: Write the resolver test** — append to `tests/test_search_vertex.py`:

```python
def test_resolve_search_picks_vertex_when_configured(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    assert search.resolve_search() is search.vertex_search


def test_resolve_search_falls_back_to_noop(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    assert search.resolve_search() is search.noop_search
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_search_vertex.py::test_resolve_search_picks_vertex_when_configured -v`
Expected: FAIL — `resolve_search` does not exist.

- [ ] **Step 3: Add `resolve_search` to `lib/search.py`** (below `noop_search`):

```python
def resolve_search():
    """Pick the live founder-research adapter when Vertex is configured; else the offline noop."""
    if os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID"):
        return vertex_search
    return noop_search
```

- [ ] **Step 4: Wire it into `run_draft`.** In `lib/draft.py`, change the signature line:

```python
def run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *,
              web=None, build_card=None, strategize_fn=None, generate=None, push=None):
```

and replace the default-`build_card` block with:

```python
    if build_card is None:
        from lib.enrich.signalcard import build_signalcard
        from lib.llm.normalize import distill_jd_mandate
        from lib import search as search_mod
        if web is False:
            search = search_mod.noop_search
        elif web is True:
            search = search_mod.vertex_search
        else:
            search = search_mod.resolve_search()
        build_card = lambda r: build_signalcard(r, distill=distill_jd_mandate, search=search)
```

- [ ] **Step 5: Add the `--no-web` CLI flag.** In the `__main__` block of `lib/draft.py`, add after the `--gmail` argument:

```python
    ap.add_argument("--no-web", action="store_true",
                    help="skip live founder research (offline noop search)")
```

and change the `run_draft(...)` call to pass `web`:

```python
    web = False if args.no_web else None
    paths = run_draft(args.worklist, args.profile, args.framework, args.strategy, args.out_dir,
                      cap=args.cap, web=web, push=push)
```

- [ ] **Step 6: Preserve the integration test's offline guarantee.** In `tests/test_pipeline_integration.py`, pass `web=False` in the `run_draft(...)` call so the default resolver can never select a live adapter if `.env` happens to hold Vertex creds:

```python
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        web=False,
    )
```

and add one line to that file's module docstring noting the `web=False` offline pin (append after the existing "makes no network/API calls." sentence):

```
web=False pins the offline noop_search so this stays true even when Vertex creds are in .env.
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `pytest tests/test_search_vertex.py tests/test_pipeline_integration.py tests/test_draft_run.py -v`
Expected: PASS (resolver tests pass; integration test still offline; `test_draft_run` unaffected — it injects `build_card`, so the resolver block never runs)

- [ ] **Step 8: Commit**

```bash
git add lib/search.py lib/draft.py tests/test_search_vertex.py tests/test_pipeline_integration.py
git commit -m "feat: auto-wire founder research into run_draft (web tri-state, --no-web, offline-safe)"
```

---

## Task 6: Expose founder research to the Strategist

**Files:**
- Modify: `lib/enrich/signalcard.py`, `4-strategy.md`
- Test: `tests/test_signalcard.py`

**Interfaces:**
- Modifies: `SignalCard.to_prompt()` — appends a `SOURCES:` line listing the field names that are citation-backed (from `self.sources`), so the Strategist can tell grounded signals from empty ones. Omitted entirely when `sources` is empty.

- [ ] **Step 1: Write the failing test** — add to `tests/test_signalcard.py`:

```python
def test_to_prompt_lists_sourced_fields():
    def _search(company, person):
        return {"person_recent_signal": "argues agent evals are broken",
                "sources": {"person_recent_signal": "https://x.com/danalee/status/1"}}
    card = build_signalcard(REC, distill=_distill, search=_search)
    p = card.to_prompt()
    assert "SOURCES: person_recent_signal" in p


def test_to_prompt_omits_sources_when_empty():
    card = build_signalcard(REC, distill=_distill, search=lambda c, p: {})
    assert "SOURCES:" not in card.to_prompt()
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_signalcard.py::test_to_prompt_lists_sourced_fields -v`
Expected: FAIL — no `SOURCES:` line rendered yet.

- [ ] **Step 3: Update `to_prompt` in `lib/enrich/signalcard.py`.** Replace the method body's return with a version that appends the sources line:

```python
    def to_prompt(self):
        def val(x):
            return x.strip() if x and x.strip() else "(none observed)"
        lines = [
            f"COMPANY: {self.company} — {self.value_prop}",
            f"STAGE: {self.stage}",
            f"WHY-NOW: {val(self.why_now)}",
            f"ROLE MANDATE: {val(self.jd_mandate)}",
            f"PRODUCT FRICTION: {val(self.product_friction)}",
            f"PERSON — RECENT: {val(self.person_recent_signal)}",
            f"PERSON — BUILT: {val(self.person_built)}",
        ]
        if self.sources:
            lines.append(f"SOURCES: {', '.join(sorted(self.sources))}")
        return "\n".join(lines)
```

- [ ] **Step 4: Run to verify it passes**

Run: `pytest tests/test_signalcard.py -v`
Expected: PASS (new tests pass; existing `test_build_signalcard_from_row_and_jd` still passes — its search returns `{}`, so no `SOURCES:` line)

- [ ] **Step 5: Strengthen the Strategist guidance.** In `4-strategy.md`, replace the `person` bullet under "## Choose ONE angle" with:

```markdown
- `person` — their genuine recent public work or opinion (PERSON — RECENT / BUILT, sourced from live
  founder research). Only when present; prefer it when a real founder POV is available — it lands the
  shared problem peer-to-peer. Fields listed under SOURCES are citation-backed; treat unlisted person
  fields as weaker. Never quote or paraphrase a post that is not in the SignalCard.
```

- [ ] **Step 6: Commit**

```bash
git add lib/enrich/signalcard.py 4-strategy.md tests/test_signalcard.py
git commit -m "feat: surface citation-backed founder signals to the Strategist"
```

---

## Task 7: End-to-end founder-research integration test

**Files:**
- Create: `tests/test_founder_research_integration.py`

**Interfaces:**
- Consumes: `run_draft` with `web=True` (force the live adapter, but with `_raw_vertex_search`/`_extract_enrichment` monkeypatched so no network call happens) and injected `strategize_fn`/`generate` to capture the card and avoid live LLM calls. Uses the real `build_signalcard` → `render_bank` → `_persist_plan` chain.

- [ ] **Step 1: Write the test** — create `tests/test_founder_research_integration.py`:

```python
"""End-to-end: with web=True (+ Vertex creds set and the Vertex leaves monkeypatched), founder
research flows through the REAL build_signalcard wiring into the SignalCard the Strategist sees;
with web=False, no live search is attempted. No network/API calls — distill_jd_mandate, the two
Vertex leaves, and the injected strategize/generate are all faked. NOTE: tests/fixtures/
worklist_sample.csv row 0 HAS jd_text (~108 chars), so build_signalcard WILL call distill_jd_mandate
unless it is monkeypatched — both tests below do so."""
from lib.draft import run_draft


def _plan(names):
    return {"angle": "person", "problem_frame": "signal -> pain -> usually costs",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps to X"}


def _fake_generate(framework, brief):
    return {"subject": "S", "body": "B"}


def _fake_distill(jd):      # neutralize the real Haiku call (fixture row has jd_text)
    return "owns the eval platform"


def test_founder_research_reaches_strategist(tmp_path, monkeypatch):
    from lib import search as search_mod
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")   # so vertex_search passes its own config-gate
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    monkeypatch.setattr(search_mod, "_raw_vertex_search",
                        lambda q: [{"title": "Dana on evals", "snippet": "evals are broken",
                                    "url": "https://x.com/dana/1"}])
    monkeypatch.setattr(search_mod, "_extract_enrichment",
                        lambda c, p, hits, client=None: {
                            "person_recent_signal": "argues agent evals are broken",
                            "sources": {"person_recent_signal": hits[0]["url"]}})

    seen = {}

    def capture_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, person_available):
        seen["card"] = card_prompt
        seen["person_available"] = person_available
        return _plan(artifact_names)

    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        cap=1,
        web=True,
        strategize_fn=capture_strategize,
        generate=_fake_generate,
    )

    assert paths
    assert seen["person_available"] is True
    assert "argues agent evals are broken" in seen["card"]
    assert "SOURCES: person_recent_signal" in seen["card"]


def test_no_web_makes_no_live_search(tmp_path, monkeypatch):
    from lib import search as search_mod
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    called = []
    monkeypatch.setattr(search_mod, "_raw_vertex_search", lambda q: called.append(q) or [])

    seen = {}

    def capture_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, person_available):
        seen["person_available"] = person_available
        return {"angle": "product_pain", "problem_frame": "s -> p -> usually",
                "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "b"}

    run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        cap=1,
        web=False,
        strategize_fn=capture_strategize,
        generate=_fake_generate,
    )

    assert called == []                       # noop path: no live search
    assert seen["person_available"] is False  # no person signal without web
```

- [ ] **Step 2: Run to verify it passes**

Run: `pytest tests/test_founder_research_integration.py -v`
Expected: PASS

Note: `chosen_artifact="AgentTriage"` and `chosen_proof=0` must resolve against `tests/fixtures/career_profile_sample.yaml` for track `ai_eng` (the same values the existing `tests/test_pipeline_integration.py` uses). If the fixture's artifact name differs, read the fixture and use its real `ai_eng` artifact name + a valid bullet index instead.

- [ ] **Step 3: Run the full suite**

Run: `pytest -q`
Expected: PASS — all prior tests plus the new ones (no network calls).

- [ ] **Step 4: Commit**

```bash
git add tests/test_founder_research_integration.py
git commit -m "test: end-to-end founder research reaches Strategist; --no-web stays offline"
```

---

## Self-Review

- **Spec coverage:** "Vertex handles founder research (web/X)" → Tasks 1–4 (targeted queries incl. site:x.com/linkedin, fan-out, config-gated `vertex_search`). "Expose to the Strategist" → Task 6 (`SOURCES:` render + `4-strategy.md`) and it already reads the person fields. "Write those info in the SignalCard" → reuses existing person/product fields, populated via Task 4 + wired via Task 5. Auto-unblock the pipeline → Task 5 (`resolve_search`, `web` tri-state, `--no-web`).
- **Placeholder scan:** none — every step carries complete code, exact commands, expected output. The one conditional (Task 7 Step 2 fixture note) is a verification instruction, not a placeholder.
- **Type consistency:** `_founder_queries(company, person) -> list[str]`, `_search_founder(company, person, raw_search) -> list[dict]`, `vertex_search(company, person) -> dict`, `resolve_search() -> callable`, `run_draft(..., web=None, ...)` — names and shapes match across tasks and the existing `_raw_vertex_search`/`_extract_enrichment`/`extract_enrichment` signatures.
- **Offline guarantee:** every test uses monkeypatch/fakes and either forces `web=False` or sets/unsets `VERTEX_*` explicitly; no test can reach the network. Task 5 Step 6 closes the one hole (default resolver + `.env` creds).
```
