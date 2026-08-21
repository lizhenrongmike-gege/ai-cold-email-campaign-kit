# Stage 4 Redesign — SignalCard + Strategist + Writer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Stage 4's single monolithic writer with a three-stage pipeline — enrich (SignalCard) → strategize (merged frame+select → OutreachPlan) → write — so every draft hits one of three worked-example hook patterns, and push each draft to Gmail (draft-only) for `lizhenrong1718@gmail.com`.

**Architecture:** Per capped worklist row: `build_signalcard` assembles observed facts (from the contacts row + re-plumbed full JD + best-effort web search) into a `SignalCard`; a single Sonnet `strategize` call reads the card + the whole proof bank and returns an `OutreachPlan {angle, problem_frame, chosen_proof, chosen_artifact, bridge_line}` (persisted to disk as a review checkpoint); a Sonnet writer renders the plan into `{subject, body}`, written to a note file and pushed as a Gmail draft. Live web search (Vertex) and Gmail OAuth are thin injectable adapters added last, so the reasoning core is fully testable with fakes.

**Tech Stack:** Python 3.13, `anthropic` SDK (structured JSON via prompt-instructed output), `pyyaml`, `pytest`. Live adapters (added last): Vertex AI Search (`google-cloud-discoveryengine`), Gmail API (`google-api-python-client` + `google-auth-oauthlib`).

## Global Constraints

Every task implicitly includes these (verbatim from the spec):

- **DRAFT-ONLY.** No `send()` path in any module. Gmail delivery is `drafts().create()` only, to `lizhenrong1718@gmail.com`. The existing `tests/test_draft_client.py` bans the substrings `def send`, `smtp`, `.send(`, `send_message` — keep it green.
- **Hard cap per run, default `10`** (`CLAUDE.md`).
- **Keys from `.env` only, never printed.**
- **`career_profile.yaml` is the ceiling** — never exceed; **never fabricate** person/product signals (empty is a valid, common state).
- **One link, never attach.** Honest, angle-matched subjects — no clickbait, no impersonation.
- **Models:** Strategist `claude-sonnet-5`; Writer `claude-sonnet-5`; normalize/distill `claude-haiku-4-5`.
- **Angles:** `product_pain` | `growth_signal` | `person`. `problem_frame` = *specific signal → the pain it implies → a hedged, general consequence* (never a fabricated target-specific metric).
- **Judgment in markdown** (`4-strategy.md`, `4-note-framework.md`); **mechanics in thin python**.
- **All commits end with the trailer:** `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`
- **Run tests with** `python3 -m pytest -q` from the repo root.

---

## File Structure

**New (mechanics):**
- `lib/enrich/__init__.py` — package marker.
- `lib/enrich/jd.py` — `backfill_jd_text()` (join Stage-2 `description` into `contacts.csv` by `dedupe_key`).
- `lib/enrich/signalcard.py` — `SignalCard` dataclass + `build_signalcard(record, *, distill, search)`.
- `lib/llm/normalize.py` — `distill_jd_mandate(jd_text, client=None)` (Haiku).
- `lib/llm/strategist.py` — `strategize(...) -> OutreachPlan` (Sonnet, validated).
- `lib/search.py` — `noop_search()` (default) + `vertex_search()` live adapter (added last).
- `lib/gmail_auth.py` — one-time OAuth token minter for `lizhenrong1718@gmail.com` (added last).

**New (judgment):**
- `4-strategy.md` — Strategist judgment doc (angles, problem_frame shape, grounding, output schema).

**Modified:**
- `lib/draft.py` — add `jd_text` to `WORKLIST_COLUMNS` + `ContactRecord`; add `render_bank()`, `build_writer_brief()`, `_persist_plan()`; rewrite `run_draft()` as enrich→strategize→write→push; retire `build_brief`.
- `lib/llm/draft.py` — Writer: `MODEL = "claude-sonnet-5"` (interface unchanged).
- `lib/draft_client.py` — add `push_gmail_draft(subject, body, to, *, drafter=None)` (no send path).
- `4-note-framework.md` — rebuilt around the three §2.1 examples, angle-matched subjects, signal→pain→consequence hook, one link (never attach).
- `requirements.txt` — add Google client libs (final task).

**Tests (new/updated):** `tests/test_enrich_jd.py`, `tests/test_signalcard.py`, `tests/test_normalize.py`, `tests/test_strategist.py`, `tests/test_strategy_doc.py`, `tests/test_gmail_draft.py`, updated `tests/test_draft.py`, `tests/test_draft_run.py`, `tests/test_llm_draft.py`, `tests/test_framework_doc.py`. New fixtures under `tests/fixtures/`.

---

## Task 1: `jd_text` in the contacts contract + backfill helper

Restore the full JD (the richest discarded signal) to Stage 4 by adding a `jd_text` column and a helper that backfills it into an existing `contacts.csv` from the Stage-2 `signals-filtered.csv`.

**Files:**
- Modify: `lib/draft.py` (`WORKLIST_COLUMNS`, `ContactRecord`)
- Create: `lib/enrich/__init__.py`, `lib/enrich/jd.py`
- Create: `tests/fixtures/contacts_no_jd.csv`, `tests/fixtures/signals_filtered_sample.csv`
- Modify: `tests/fixtures/worklist_sample.csv` (append a `jd_text` column)
- Test: `tests/test_enrich_jd.py`

**Interfaces:**
- Produces: `ContactRecord.jd_text: str`; `backfill_jd_text(contacts_path, signals_filtered_path, out_path) -> int` (returns rows written).

- [ ] **Step 1: Create the empty package marker**

Create `lib/enrich/__init__.py`:

```python
```

(intentionally empty)

- [ ] **Step 2: Write the failing test**

Create `tests/test_enrich_jd.py`:

```python
from lib.draft import ContactRecord, load_worklist
from lib.enrich.jd import backfill_jd_text


def test_contactrecord_has_jd_text():
    assert "jd_text" in {f for f in ContactRecord.__dataclass_fields__}


def test_backfill_joins_description_by_dedupe_key(tmp_path):
    out = tmp_path / "contacts_with_jd.csv"
    n = backfill_jd_text(
        "tests/fixtures/contacts_no_jd.csv",
        "tests/fixtures/signals_filtered_sample.csv",
        out,
    )
    assert n == 1
    rows = load_worklist(out)
    assert rows[0].company == "Acme AI"
    assert "eval" in rows[0].jd_text.lower()   # description was joined in
```

- [ ] **Step 3: Create the fixtures**

Create `tests/fixtures/signals_filtered_sample.csv`:

```csv
company,dedupe_key,description
Acme AI,acme ai::founding engineer,"We're hiring a founding engineer to build and own our AI agent eval and test-automation platform end to end. You'll design the eval harness and ship agentic features."
```

Create `tests/fixtures/contacts_no_jd.csv` (the current contract, no `jd_text`):

```csv
company,domain,role_title,apply_url,track,fit_label,dedupe_key,what_they_build,team_size,batch,recent_hook,hook_source_url,latest_funding,last_raised_at,first_name,last_name,person_title,is_founder,email,email_status,email_catchall,person_linkedin,apollo_contact_id
Acme AI,acme.example,Founding Engineer,https://example.com/apply,ai_eng,strong,acme ai::founding engineer,AI agents for end-to-end test automation,4,S25,,,Seed,2025-05-01,Dana,Lee,Co-Founder & CEO,y,dana@acme.example,Verified,Not Catch-all,https://linkedin.com/in/danalee,abc123
```

Append `,jd_text` to the header line of `tests/fixtures/worklist_sample.csv` and `,"We're hiring a founding engineer to build and own our AI agent eval and test-automation platform end to end."` to its single data row (so downstream fixtures carry a JD).

- [ ] **Step 4: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_enrich_jd.py -q`
Expected: FAIL — `AttributeError`/`ImportError` (`jd_text` field and `lib.enrich.jd` don't exist yet).

- [ ] **Step 5: Add `jd_text` to the contract**

In `lib/draft.py`, add `"jd_text"` to `WORKLIST_COLUMNS` (append after `"last_raised_at"`), and add the field to `ContactRecord` (after `last_raised_at: str = ""`):

```python
    jd_text: str = ""
```

- [ ] **Step 6: Implement the backfill helper**

Create `lib/enrich/jd.py`:

```python
"""Backfill the full JD text into contacts.csv from the Stage-2 signals-filtered.csv.

Stage 2 keeps the full `description`; the contacts contract dropped it. This joins it back
by `dedupe_key` so Stage 4 can distill it to a role mandate.
"""
import csv

from lib.draft import WORKLIST_COLUMNS, load_worklist


def backfill_jd_text(contacts_path, signals_filtered_path, out_path):
    jd_by_key = {}
    with open(signals_filtered_path, newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("dedupe_key") or "").strip()
            if key:
                jd_by_key[key] = (row.get("description") or "").strip()

    records = load_worklist(contacts_path)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=WORKLIST_COLUMNS)
        w.writeheader()
        for r in records:
            if not r.jd_text.strip():
                r.jd_text = jd_by_key.get(r.dedupe_key.strip(), "")
            w.writerow({c: getattr(r, c) for c in WORKLIST_COLUMNS})
    return len(records)
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python3 -m pytest tests/test_enrich_jd.py tests/test_draft.py -q`
Expected: PASS (existing `test_draft.py::test_load_worklist_reads_contact_record` still passes — `jd_text` defaults to `""`).

- [ ] **Step 8: Commit**

```bash
git add lib/enrich/__init__.py lib/enrich/jd.py lib/draft.py tests/test_enrich_jd.py tests/fixtures/
git commit -m "feat: carry full JD into the contacts contract (jd_text + backfill)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: `SignalCard` + `build_signalcard`

Assemble observed facts into a `SignalCard`. Web search and JD distillation are **injected** so the card logic is testable without live calls.

**Files:**
- Create: `lib/enrich/signalcard.py`
- Test: `tests/test_signalcard.py`

**Interfaces:**
- Consumes: `ContactRecord` (Task 1); a `distill(jd_text) -> str` callable; a `search(company, person_name) -> dict` callable (keys: `why_now`, `product_friction`, `person_recent_signal`, `person_built`, `sources`).
- Produces: `SignalCard` dataclass with `.to_prompt() -> str`; `build_signalcard(record, *, distill, search) -> SignalCard`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_signalcard.py`:

```python
from lib.draft import load_worklist
from lib.enrich.signalcard import SignalCard, build_signalcard

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def _distill(jd):            # fake Haiku
    return "owns the AI agent eval + test-automation platform"


def test_build_signalcard_from_row_and_jd():
    card = build_signalcard(REC, distill=_distill, search=lambda c, p: {})
    assert card.company == "Acme AI"
    assert card.value_prop == "AI agents for end-to-end test automation"
    assert "team 4" in card.stage and "S25" in card.stage and "Seed" in card.stage
    assert card.jd_mandate.startswith("owns the AI agent eval")
    assert card.product_friction == "" and card.person_recent_signal == ""   # empty is fine
    p = card.to_prompt()
    assert "ROLE MANDATE" in p and "(none observed)" in p                     # empty rendered honestly


def test_build_signalcard_merges_search_enrichment():
    def _search(company, person):
        return {"person_recent_signal": "posted on flaky agent evals",
                "sources": {"person_recent_signal": "https://x.com/danalee/status/1"}}
    card = build_signalcard(REC, distill=_distill, search=_search)
    assert card.person_recent_signal == "posted on flaky agent evals"
    assert card.sources["person_recent_signal"].startswith("https://x.com")
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_signalcard.py -q`
Expected: FAIL — `ModuleNotFoundError: lib.enrich.signalcard`.

- [ ] **Step 3: Implement `SignalCard` + `build_signalcard`**

Create `lib/enrich/signalcard.py`:

```python
"""SignalCard — observed facts per contact (no inference; that is the Strategist's job).

Web search and JD distillation are injected so this is testable without live calls. Person and
product fields are best-effort — empty is a normal, common state and is rendered honestly.
"""
from dataclasses import dataclass, field


@dataclass
class SignalCard:
    company: str
    role_title: str
    track: str
    value_prop: str
    stage: str
    why_now: str
    jd_mandate: str
    product_friction: str = ""
    person_recent_signal: str = ""
    person_built: str = ""
    sources: dict = field(default_factory=dict)

    def person_available(self):
        return bool(self.person_recent_signal.strip() or self.person_built.strip())

    def to_prompt(self):
        def val(x):
            return x.strip() if x and x.strip() else "(none observed)"
        return "\n".join([
            f"COMPANY: {self.company} — {self.value_prop}",
            f"STAGE: {self.stage}",
            f"WHY-NOW: {val(self.why_now)}",
            f"ROLE MANDATE: {val(self.jd_mandate)}",
            f"PRODUCT FRICTION: {val(self.product_friction)}",
            f"PERSON — RECENT: {val(self.person_recent_signal)}",
            f"PERSON — BUILT: {val(self.person_built)}",
        ])


def _stage(r):
    bits = []
    if r.team_size.strip():
        bits.append(f"team {r.team_size.strip()}")
    if r.batch.strip():
        bits.append(r.batch.strip())
    if r.latest_funding.strip():
        bits.append(r.latest_funding.strip())
    return ", ".join(bits)


def _funding_whynow(r):
    if r.latest_funding.strip() and r.last_raised_at.strip():
        return f"{r.latest_funding.strip()} ({r.last_raised_at.strip()})"
    return r.latest_funding.strip() or r.recent_hook.strip()


def build_signalcard(record, *, distill, search):
    r = record
    enr = search(r.company, f"{r.first_name} {r.last_name}".strip()) or {}
    jd = r.jd_text.strip()
    return SignalCard(
        company=r.company,
        role_title=r.role_title,
        track=r.track,
        value_prop=r.what_they_build.strip(),
        stage=_stage(r),
        why_now=(enr.get("why_now") or _funding_whynow(r)).strip(),
        jd_mandate=(distill(jd) if jd else r.role_title).strip(),
        product_friction=(enr.get("product_friction") or "").strip(),
        person_recent_signal=(enr.get("person_recent_signal") or "").strip(),
        person_built=(enr.get("person_built") or "").strip(),
        sources=enr.get("sources") or {},
    )
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python3 -m pytest tests/test_signalcard.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/signalcard.py tests/test_signalcard.py
git commit -m "feat: SignalCard + build_signalcard (facts-only, injected enrichment)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Haiku JD-mandate distiller

The default `distill` for `build_signalcard`: a single cheap Haiku call turning the full JD into a one-line mandate.

**Files:**
- Create: `lib/llm/normalize.py`
- Test: `tests/test_normalize.py`

**Interfaces:**
- Produces: `distill_jd_mandate(jd_text, client=None) -> str`.

- [ ] **Step 1: Write the failing test** (mirrors `tests/test_llm_draft.py`'s fake-client pattern)

Create `tests/test_normalize.py`:

```python
from lib.llm.normalize import distill_jd_mandate


class _Block:
    type = "text"
    text = "owns lead routing and funnel instrumentation from scratch"


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self):
        self.calls = []

    class _Messages:
        def __init__(self, outer):
            self.outer = outer

        def create(self, **kwargs):
            self.outer.calls.append(kwargs)
            return _Resp()

    @property
    def messages(self):
        return _FakeClient._Messages(self)


def test_distill_returns_one_line_and_uses_haiku():
    c = _FakeClient()
    out = distill_jd_mandate("Long JD text about owning the funnel...", client=c)
    assert out == "owns lead routing and funnel instrumentation from scratch"
    assert c.calls[0]["model"] == "claude-haiku-4-5"
    assert "Long JD text" in c.calls[0]["messages"][0]["content"]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_normalize.py -q`
Expected: FAIL — `ModuleNotFoundError: lib.llm.normalize`.

- [ ] **Step 3: Implement the distiller**

Create `lib/llm/normalize.py`:

```python
"""Cheap Haiku normalization. distill_jd_mandate: full JD -> one-line 'what this hire owns'."""
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5"
_SYSTEM = (
    "You distill a job description into ONE plain sentence naming the single thing this hire will "
    "own or the operational bottleneck the role exists to fix — in the JD's own terms. No preamble, "
    "no quotes, one sentence, under 25 words."
)


def distill_jd_mandate(jd_text, client=None):
    if not jd_text.strip():
        return ""
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=200,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": jd_text}],
    )
    return next(b.text for b in resp.content if b.type == "text").strip()
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python3 -m pytest tests/test_normalize.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/llm/normalize.py tests/test_normalize.py
git commit -m "feat: Haiku JD-mandate distiller (default SignalCard distill)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: `4-strategy.md` (Strategist judgment doc)

The frozen system prompt for the Strategist: the three angles, the `problem_frame` shape, grounding rules, and the exact output schema.

**Files:**
- Create: `4-strategy.md`
- Test: `tests/test_strategy_doc.py`

**Interfaces:** none (a document consumed by Task 5).

- [ ] **Step 1: Write the failing test**

Create `tests/test_strategy_doc.py`:

```python
def test_strategy_doc_encodes_the_rules():
    text = open("4-strategy.md").read().lower()
    for needle in [
        "product_pain", "growth_signal", "person",   # the three angles
        "hedged",                                     # hedged consequence rule
        "never fabricate",                            # accuracy-over-reach
        "chosen_proof", "chosen_artifact",            # output schema
        "problem_frame",
    ]:
        assert needle in text, f"strategy doc missing rule: {needle}"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_strategy_doc.py -q`
Expected: FAIL — file not found.

- [ ] **Step 3: Write the doc**

Create `4-strategy.md`:

```markdown
# 4 — Strategy (Stage 4 Strategist system prompt)

You pick the outreach angle and the ONE proof for a cold founder-note, from a SignalCard (facts about
the company + person) and my proof bank. Output JSON only:
`{"angle": ..., "problem_frame": ..., "chosen_proof": <int>, "chosen_artifact": "<name>", "bridge_line": ...}`

## Choose ONE angle
- `product_pain` — a specific friction in their product / system / stack (from PRODUCT FRICTION, or the
  ROLE MANDATE reframed as a current pain: what they're hiring to build is what's manual/missing today).
  Best for technical/engineering roles.
- `growth_signal` — a macro trigger (funding / rapid hiring / expansion, from WHY-NOW) and the strain it
  *usually* creates. Best for growth/GTM/sales roles.
- `person` — their genuine recent post or public work (PERSON — RECENT / BUILT). Only if those are
  present; land the shared problem peer-to-peer.

## problem_frame — the shape that makes a hook land
Write it as **specific signal → the pain it implies → a hedged, general consequence.** A felt tension,
never a description of what they build. Consequence clauses stay general and hedged ("usually",
"typically") — **never fabricate a specific metric about the target** and never claim their internal
numbers. One or two sentences.

Good: "You're hiring your first growth marketer to bring visibility to a funnel 3M+ developers already
move through — a first growth hire usually means activation and lifecycle are still uninstrumented."
Bad (description): "You build developer-first email infrastructure and you're hiring a growth marketer."

## Select the proof
- `chosen_proof` = the index of the one bullet in MY PROOF BANK that most directly answers the
  problem_frame.
- `chosen_artifact` = the exact `name` of the one artifact whose project is that same proof. The proof
  and the artifact must describe the SAME project.
- `bridge_line` = one sentence connecting the problem_frame to that proof.

## Hard rules
- `angle` ∈ {product_pain, growth_signal, person}; use `person` ONLY when a person signal is present.
- `chosen_proof` is a valid bank index; `chosen_artifact` is an exact bank artifact name.
- Never exceed the CEILINGS; invent nothing not in the SignalCard or the bank.
- Ground the problem_frame in SignalCard facts. Never fabricate a signal.
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python3 -m pytest tests/test_strategy_doc.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add 4-strategy.md tests/test_strategy_doc.py
git commit -m "docs: 4-strategy.md — Strategist judgment (angles, problem_frame, grounding)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Strategist (`strategize`)

One Sonnet call: SignalCard + proof bank → validated `OutreachPlan`.

**Files:**
- Create: `lib/llm/strategist.py`
- Test: `tests/test_strategist.py`

**Interfaces:**
- Produces: `strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets, person_available, client=None) -> dict` with keys `angle, problem_frame, chosen_proof (int), chosen_artifact (str), bridge_line`. Raises `ValueError` on an invalid plan.

- [ ] **Step 1: Write the failing test**

Create `tests/test_strategist.py`:

```python
import json
import pytest
from lib.llm.strategist import strategize


def _client_returning(plan):
    payload = json.dumps(plan)

    class _Block:
        type = "text"
        text = payload

    class _Resp:
        content = [_Block()]

    class _C:
        def __init__(self):
            self.calls = []

        class _M:
            def __init__(self, o):
                self.o = o

            def create(self, **kw):
                self.o.calls.append(kw)
                return _Resp()

        @property
        def messages(self):
            return _C._M(self)

    return _C()


GOOD = {"angle": "product_pain", "problem_frame": "signal -> pain -> usually costs...",
        "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "that maps to X"}


def test_strategize_parses_and_validates():
    c = _client_returning(GOOD)
    plan = strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, True, client=c)
    assert plan["angle"] == "product_pain"
    assert plan["chosen_artifact"] == "AgentTriage"
    assert c.calls[0]["model"] == "claude-sonnet-5"
    assert c.calls[0]["system"][0]["text"] == "STRAT"
    assert c.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_strategize_rejects_unknown_artifact():
    c = _client_returning({**GOOD, "chosen_artifact": "Nope"})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, True, client=c)


def test_strategize_rejects_person_angle_when_no_person_signal():
    c = _client_returning({**GOOD, "angle": "person"})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, False, client=c)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_strategist.py -q`
Expected: FAIL — `ModuleNotFoundError: lib.llm.strategist`.

- [ ] **Step 3: Implement the Strategist**

Create `lib/llm/strategist.py`:

```python
"""Stage 4 Strategist — one Sonnet call: SignalCard + proof bank -> validated OutreachPlan.

Framing and proof-selection are merged (they are coupled). Output is prompt-instructed JSON, parsed
tolerantly (mirrors lib/llm/draft.py), then validated against the bank so a bad plan fails fast.
"""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5"
_JSON_ONLY = ('Respond with ONLY a JSON object: {"angle": "...", "problem_frame": "...", '
              '"chosen_proof": <int>, "chosen_artifact": "...", "bridge_line": "..."} — no fences.')
_ANGLES = {"product_pain", "growth_signal", "person"}


def _extract_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        raise ValueError(f"No JSON object in Strategist output: {text[:120]!r}")
    return json.loads(text[i:j + 1])


def strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets,
               person_available, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        thinking={"type": "adaptive"},
        system=[
            {"type": "text", "text": strategy_doc, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": _JSON_ONLY},
        ],
        messages=[{"role": "user", "content": f"SIGNALCARD:\n{card_prompt}\n\nMY PROOF BANK:\n{bank_prompt}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    plan = _extract_json(text)

    angle = plan.get("angle")
    if angle not in _ANGLES:
        raise ValueError(f"Strategist returned invalid angle: {angle!r}")
    if angle == "person" and not person_available:
        raise ValueError("Strategist chose 'person' angle with no person signal available")
    if not isinstance(plan.get("chosen_proof"), int) or not (0 <= plan["chosen_proof"] < n_bullets):
        raise ValueError(f"chosen_proof out of range: {plan.get('chosen_proof')!r}")
    if plan.get("chosen_artifact") not in artifact_names:
        raise ValueError(f"chosen_artifact not in bank: {plan.get('chosen_artifact')!r}")
    for k in ("problem_frame", "bridge_line"):
        if not str(plan.get(k, "")).strip():
            raise ValueError(f"Strategist returned empty {k}")
    return plan
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3 -m pytest tests/test_strategist.py -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add lib/llm/strategist.py tests/test_strategist.py
git commit -m "feat: Strategist — SignalCard + bank -> validated OutreachPlan (Sonnet)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: `render_bank` + `build_writer_brief` in `lib/draft.py`

Deterministic assembly: render the proof bank for the Strategist, and turn an `OutreachPlan` into the Writer's brief. Retire `build_brief`.

**Files:**
- Modify: `lib/draft.py` (add `render_bank`, `build_writer_brief`; remove `build_brief`)
- Modify: `tests/test_draft.py` (replace the `build_brief` test)

**Interfaces:**
- Consumes: `Profile` (`lib/profile.py`), `ContactRecord`, an `OutreachPlan` dict (Task 5).
- Produces: `render_bank(profile, track) -> (bank_text: str, artifact_names: list[str], n_bullets: int)`; `build_writer_brief(plan, record, profile) -> str`.

- [ ] **Step 1: Write the failing test**

Replace the body of `tests/test_draft.py` with (keep the `test_load_worklist_reads_contact_record` test unchanged; replace the `build_brief` test):

```python
from lib.profile import load_profile
from lib.draft import ContactRecord, load_worklist, render_bank, build_writer_brief

PROFILE = "tests/fixtures/career_profile_sample.yaml"
WORKLIST = "tests/fixtures/worklist_sample.csv"


def test_load_worklist_reads_contact_record():
    rows = load_worklist(WORKLIST)
    r = rows[0]
    assert isinstance(r, ContactRecord)
    assert r.company == "Acme AI"
    assert r.role_title == "Founding Engineer"
    assert r.track == "ai_eng"
    assert r.email == "dana@acme.example"


def test_render_bank_numbers_bullets_and_lists_artifacts():
    p = load_profile(PROFILE)
    text, names, n = render_bank(p, "ai_eng")
    assert "[0]" in text and "AgentTriage" in text and "CEILINGS" in text
    assert names == ["AgentTriage"]
    assert n == 1
    assert "LeadRank" not in text            # other track excluded


def test_build_writer_brief_resolves_proof_and_artifact():
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    plan = {"angle": "product_pain", "problem_frame": "signal->pain->cost",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps to X"}
    brief = build_writer_brief(plan, r, p)
    assert "Founding Engineer @ Acme AI" in brief
    assert "signal->pain->cost" in brief                 # the frame is handed to the writer
    assert "automates support triage" in brief           # the resolved proof
    assert "https://github.com/example/agenttriage" in brief   # the one link
    assert "never attach" in brief.lower()
    assert "CEILINGS" in brief
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_draft.py -q`
Expected: FAIL — `ImportError` (`render_bank`, `build_writer_brief` not defined).

- [ ] **Step 3: Implement the helpers and remove `build_brief`**

In `lib/draft.py`, delete the entire `build_brief` function, and add:

```python
def render_bank(profile, track):
    bullets = profile.bullets(track)
    artifacts = profile.artifacts(track)
    if not artifacts:
        raise ValueError(f"No artifacts in career_profile.yaml for track '{track}'")
    lines = ["PROOF POINTS (choose one by index):"]
    for i, b in enumerate(bullets):
        metric = f" ({b.metric})" if b.metric else ""
        lines.append(f"  [{i}] {b.claim}{metric}")
    lines.append("ARTIFACTS (choose one by name; must be the same project as the chosen proof):")
    for a in artifacts:
        lines.append(f"  - {a.name} — {a.one_line} — {a.outcome} — {a.url}")
    lines.append("CEILINGS (never exceed):")
    for c in profile.ceilings:
        lines.append(f"  - {c}")
    return "\n".join(lines), [a.name for a in artifacts], len(bullets)


def build_writer_brief(plan, record, profile):
    r = record
    bullets = profile.bullets(r.track)
    artifacts = profile.artifacts(r.track)
    b = bullets[plan["chosen_proof"]]
    art = next(a for a in artifacts if a.name == plan["chosen_artifact"])
    metric = f" ({b.metric})" if b.metric else ""
    lines = [
        f"ANGLE: {plan['angle']}",
        f"ROLE: {r.role_title} @ {r.company}",
        f"PERSON: {r.first_name} {r.last_name} ({r.person_title}); founder={r.is_founder}",
        f"OPEN WITH THIS PROBLEM FRAME (signal -> pain -> hedged consequence): {plan['problem_frame']}",
        f"BRIDGE: {plan['bridge_line']}",
        f"PROOF — state exactly this, do not exceed: {b.claim}{metric}",
        f"LINK — the one link, never attach: {art.url}  [{art.name}]",
        "CEILINGS (never exceed):",
    ]
    lines += [f"  - {c}" for c in profile.ceilings]
    return "\n".join(lines)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python3 -m pytest tests/test_draft.py -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add lib/draft.py tests/test_draft.py
git commit -m "feat: render_bank + build_writer_brief; retire build_brief" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7: Rebuild `4-note-framework.md` around the three examples

Rewrite the Writer's judgment doc: the three §2.1 hook patterns as few-shot, angle-matched subjects, the signal→pain→consequence shape, one link (never attach).

**Files:**
- Modify: `4-note-framework.md`
- Modify: `tests/test_framework_doc.py`

**Interfaces:** none (consumed by the Writer at runtime).

- [ ] **Step 1: Update the failing test**

Replace `tests/test_framework_doc.py` with:

```python
def test_framework_encodes_the_hard_rules():
    text = open("4-note-framework.md").read().lower()
    for needle in [
        "subject",            # subject guidance present
        "angle",              # angle-matched subject
        "product_pain", "growth_signal", "person",   # the three hook patterns
        "consequence",        # the signal -> pain -> consequence shape
        "one link", "never attach",                  # link, no attachment
        "no impersonation",   # honesty
        "ceiling",            # grounding
    ]:
        assert needle in text, f"framework missing rule: {needle}"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_framework_doc.py -q`
Expected: FAIL — new needles (`angle`, `product_pain`, `consequence`) absent from the current doc.

- [ ] **Step 3: Rewrite the doc**

Overwrite `4-note-framework.md`:

```markdown
# 4 — Note Framework (Stage 4 Writer system prompt)

You write ONE cold email (subject + body) from a founder-outreach job seeker. The user turn is a
grounded BRIEF from the Strategist — the angle, the problem_frame to open with, the one proof, the one
link. Output JSON: `{"subject": ..., "body": ...}`. **Use only what the brief contains. Never exceed
its CEILINGS. Never attach anything. Exactly one link.**

## The hook shape (all three angles share it)
**specific signal → the pain it implies → a hedged, general consequence → your matched proof + one
link → a low-friction ask.** Open with the brief's problem_frame verbatim in spirit — a felt tension,
never a description of what they build. Keep consequence clauses general and hedged ("usually",
"typically"); never state a specific metric about their company.

## Three hook patterns (match the brief's ANGLE)
- **product_pain** — name the specific product/system friction, then its likely cost. *"I noticed your
  demo form routes to a generic booking page rather than routing enterprise leads by size — at your
  scale that usually costs ~15–20% in pipeline drop-off. I build automated lead triage: [proof + link]."*
- **growth_signal** — the macro trigger, then the strain it usually creates. *"You're rapidly expanding
  your mid-market AE team — rapid AE hiring typically strains top-of-funnel. I build programmatic
  outbound sourcing: [proof + link]."*
- **person** — reference their genuine recent post/work; land the shared problem peer-to-peer. *"Your
  post on LLMs hallucinating employee counts was spot on — I hit the same wall and solved it by
  [proof + link]. Would love to swap notes."*

## Subject — angle-matched, honest
Match the subject to the angle (a pain question / a growth line / a genuine reference to their post).
Honest, ≤ ~9 words, low caps. **No clickbait, no impersonation** — never imply you are a colleague,
referral, or existing contact.

## Body — ~75–110 words, one ask
1. The problem_frame (signal → pain → hedged consequence).
2. The bridge + your one quantified proof, then the one link — the link and the proof are the SAME
   project. **Never attach.**
3. Low-friction ask: "would you be open to a quick 15 min?" — the goal is time, not the job.

## Hard rules
One link. One proof. One ask. Never attach. No impersonation. Stay within CEILINGS; invent nothing not
in the brief. Plain, warm, direct — no buzzwords, no filler.
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `python3 -m pytest tests/test_framework_doc.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add 4-note-framework.md tests/test_framework_doc.py
git commit -m "docs: rebuild 4-note-framework.md around the three worked-example hooks" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8: Writer model → Sonnet 5

The Writer keeps its interface; only the model changes (the brief is now pre-digested).

**Files:**
- Modify: `lib/llm/draft.py` (`MODEL`)
- Modify: `tests/test_llm_draft.py` (model assertion)

**Interfaces:** unchanged — `generate_note(framework, brief, client=None) -> {"subject","body"}`.

- [ ] **Step 1: Update the failing test**

In `tests/test_llm_draft.py`, rename `test_generate_note_uses_opus_caches_framework_and_sends_brief` to `test_generate_note_uses_sonnet_caches_framework_and_sends_brief` and change the model assertion:

```python
    assert call["model"] == "claude-sonnet-5"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_llm_draft.py -q`
Expected: FAIL — `assert 'claude-opus-4-8' == 'claude-sonnet-5'`.

- [ ] **Step 3: Change the model**

In `lib/llm/draft.py`, change:

```python
MODEL = "claude-sonnet-5"
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3 -m pytest tests/test_llm_draft.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/llm/draft.py tests/test_llm_draft.py
git commit -m "feat: Writer runs on Sonnet 5 (brief is pre-digested)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9: Orchestration — rewrite `run_draft` (enrich → strategize → write)

Wire the stages together, persist each `OutreachPlan` to disk (the review checkpoint), inject every LLM/IO boundary so the flow is testable with fakes.

**Files:**
- Modify: `lib/draft.py` (`run_draft`, add `_persist_plan`, default wiring, CLI)
- Modify: `tests/test_draft_run.py`

**Interfaces:**
- Consumes: `build_signalcard`/`distill_jd_mandate` (Tasks 2–3), `render_bank`/`build_writer_brief` (Task 6), `strategize` (Task 5), `generate_note` (Task 8), `write_note` (existing).
- Produces: `run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *, build_card=None, strategize_fn=None, generate=None, push=None) -> list[Path]`. Persists `outputs/<track>/plans/<slug>.json`.

- [ ] **Step 1: Write the failing test**

Replace `tests/test_draft_run.py` with:

```python
import json
from lib.draft import run_draft
from lib.enrich.signalcard import SignalCard


def _fake_card(record):
    return SignalCard(company=record.company, role_title=record.role_title, track=record.track,
                      value_prop=record.what_they_build, stage="team 4, S25, Seed",
                      why_now="Seed (2025-05-01)", jd_mandate="owns the eval platform")


def _fake_strategize(strategy, card_prompt, bank, names, n, person_available):
    assert "AgentTriage" in bank            # the real bank reached the Strategist
    return {"angle": "product_pain", "problem_frame": "signal -> pain -> usually costs",
            "chosen_proof": 0, "chosen_artifact": names[0], "bridge_line": "maps to X"}


def _fake_generate(framework, brief):
    assert "Founding Engineer @ Acme AI" in brief
    return {"subject": "Agent-eval engineer interested in Founding Engineer @ Acme AI",
            "body": "Hi Dana, quick note about your agent eval platform."}


def test_run_draft_enrich_strategize_write(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card,
        strategize_fn=_fake_strategize,
        generate=_fake_generate,
    )
    assert len(paths) == 1
    assert "Founding Engineer @ Acme AI" in paths[0].read_text()
    plan_file = tmp_path / "ai_eng" / "plans" / "acme-ai.json"
    assert plan_file.exists()
    assert json.loads(plan_file.read_text())["angle"] == "product_pain"


def test_run_draft_pushes_gmail_when_push_given(tmp_path):
    pushed = []
    run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
        push=lambda subject, body, to: pushed.append((subject, to)),
    )
    assert pushed and pushed[0][1] == "dana@acme.example"


def test_run_draft_respects_cap(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md", strategy_path="4-strategy.md",
        out_dir=tmp_path, cap=0,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
    )
    assert paths == []
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_draft_run.py -q`
Expected: FAIL — `run_draft()` has the old signature (no `strategy_path`, `build_card`, etc.).

- [ ] **Step 3: Rewrite `run_draft` and add `_persist_plan`**

In `lib/draft.py`, replace the existing `run_draft` and its `__main__` block with:

```python
import json
from pathlib import Path


def _slug(company):
    return "".join(c.lower() if c.isalnum() else "-" for c in company).strip("-") or "company"


def _persist_plan(out_dir, track, company, plan):
    plans_dir = Path(out_dir) / track / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)
    path = plans_dir / f"{_slug(company)}.json"
    path.write_text(json.dumps(plan, indent=2))
    return path


def run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *,
              build_card=None, strategize_fn=None, generate=None, push=None):
    """Enrich -> strategize -> write. Draft-only, capped. Every boundary is injectable for tests."""
    from lib.profile import load_profile
    from lib.draft_client import write_note
    if build_card is None:
        from lib.enrich.signalcard import build_signalcard
        from lib.llm.normalize import distill_jd_mandate
        from lib.search import noop_search
        build_card = lambda r: build_signalcard(r, distill=distill_jd_mandate, search=noop_search)
    if strategize_fn is None:
        from lib.llm.strategist import strategize as strategize_fn
    if generate is None:
        from lib.llm.draft import generate_note as generate

    profile = load_profile(profile_path)
    framework = open(framework_path).read()
    strategy = open(strategy_path).read()
    records = load_worklist(worklist_path)[:cap]
    out_paths = []
    for r in records:
        card = build_card(r)
        bank_text, artifact_names, n_bullets = render_bank(profile, r.track)
        plan = strategize_fn(strategy, card.to_prompt(), bank_text, artifact_names, n_bullets,
                             card.person_available())
        _persist_plan(out_dir, r.track, r.company, plan)
        brief = build_writer_brief(plan, r, profile)
        note = generate(framework, brief)
        path = write_note(
            out_dir, r.track, r.company, note["subject"], note["body"],
            {"to": r.email, "email_confidence": r.email_status,
             "role": f"{r.role_title} @ {r.company}"},
        )
        if push is not None:
            push(note["subject"], note["body"], r.email)
        out_paths.append(path)
    return out_paths


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(
        description="Stage 4 DRAFT: worklist -> SignalCard -> Strategist -> Writer (draft-only)")
    ap.add_argument("--worklist", required=True)
    ap.add_argument("--profile", default="career_profile.yaml")
    ap.add_argument("--framework", default="4-note-framework.md")
    ap.add_argument("--strategy", default="4-strategy.md")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "outputs"))
    ap.add_argument("--cap", type=int, default=10)
    ap.add_argument("--gmail", action="store_true", help="also push a Gmail draft per note (draft-only)")
    args = ap.parse_args()
    push = None
    if args.gmail:
        from lib.draft_client import push_gmail_draft
        push = push_gmail_draft
    paths = run_draft(args.worklist, args.profile, args.framework, args.strategy, args.out_dir,
                      cap=args.cap, push=push)
    print(f"[4] DRAFT: wrote {len(paths)} note(s) + plan(s) -> {args.out_dir}/<track>/ [DRAFT ONLY]")
```

Remove the now-unused top `from dataclasses import ... fields` only if unused; keep `csv`, `dataclass`, `fields` imports as they are still used by `load_worklist`. Ensure `render_bank`/`build_writer_brief` (Task 6) remain above `run_draft`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3 -m pytest tests/test_draft_run.py -q`
Expected: FAIL on `test_run_draft_pushes_gmail_when_push_given` only if `push_gmail_draft` import is triggered — it is not (push is injected in that test), so all 3 pass. If the CLI import path is exercised, `push_gmail_draft` arrives in Task 10; the tests here inject `push`, so they pass now.

Run the full suite: `python3 -m pytest -q`
Expected: PASS except any test that imports `lib.search.noop_search` (added in Task 11's default path — not exercised by injected tests). If `noop_search` is referenced at import time, add the one-liner stub now: create `lib/search.py` with `def noop_search(company, person): return {}`.

- [ ] **Step 5: Add the `noop_search` stub** (unblocks the default wiring)

Create `lib/search.py`:

```python
"""Web-search adapters. noop_search is the default (no live calls); vertex_search is added later."""


def noop_search(company, person):
    """Best-effort enrichment with no provider wired yet. Person/product fields stay empty."""
    return {}
```

- [ ] **Step 6: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add lib/draft.py lib/search.py tests/test_draft_run.py
git commit -m "feat: run_draft = enrich -> strategize -> write; persist OutreachPlan" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 10: Gmail draft push (`push_gmail_draft`, injectable, no send)

Add draft-only Gmail delivery. The `drafter` is injected so the flow is testable without live Gmail; the live adapter is Task 11.

**Files:**
- Modify: `lib/draft_client.py`
- Test: `tests/test_gmail_draft.py`

**Interfaces:**
- Produces: `push_gmail_draft(subject, body, to, *, drafter=None) -> None`. `drafter(mime_bytes: bytes) -> None` creates the draft. Never sends.

- [ ] **Step 1: Write the failing test**

Create `tests/test_gmail_draft.py`:

```python
import inspect
import lib.draft_client as dc


def test_push_builds_mime_and_never_sends():
    captured = {}

    def _drafter(mime_bytes):
        captured["raw"] = mime_bytes

    dc.push_gmail_draft("Sub line", "Body line", "jason@autosana.ai", drafter=_drafter)
    raw = captured["raw"].decode()
    assert "Sub line" in raw and "Body line" in raw and "jason@autosana.ai" in raw


def test_draft_client_still_has_no_send_path():
    src = inspect.getsource(dc).lower()
    for banned in ["def send", "smtp", ".send(", "send_message"]:
        assert banned not in src, f"draft_client must not send: found {banned!r}"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_gmail_draft.py -q`
Expected: FAIL — `AttributeError: module 'lib.draft_client' has no attribute 'push_gmail_draft'`.

- [ ] **Step 3: Implement `push_gmail_draft`**

Append to `lib/draft_client.py` (do not add any send path — the `test_draft_client_has_no_send_path` invariant must hold):

```python
from email.mime.text import MIMEText


def _build_mime(subject, body, to):
    msg = MIMEText(body)
    msg["To"] = to
    msg["Subject"] = subject
    return msg.as_bytes()


def push_gmail_draft(subject, body, to, *, drafter=None):
    """Create a Gmail DRAFT (never a send) for the note. `drafter` is injected for tests; the live
    adapter (Gmail API drafts().create for lizhenrong1718@gmail.com) is wired in lib/gmail_auth.py."""
    mime = _build_mime(subject, body, to)
    if drafter is None:
        from lib.gmail_auth import gmail_drafter
        drafter = gmail_drafter()
    drafter(mime)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3 -m pytest tests/test_gmail_draft.py tests/test_draft_client.py -q`
Expected: PASS (the no-send invariant holds — `drafts().create` is added only in Task 11 and contains no banned substring).

- [ ] **Step 5: Commit**

```bash
git add lib/draft_client.py tests/test_gmail_draft.py
git commit -m "feat: push_gmail_draft (draft-only, injectable drafter)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 11: Live adapters — Vertex search + Gmail OAuth (config-gated)

Wire the two live integrations behind the interfaces already used. These need real credentials; the code is testable in shape, the credential steps are manual (run once).

**Files:**
- Modify: `lib/search.py` (add `vertex_search`)
- Create: `lib/gmail_auth.py` (`gmail_drafter`, one-time auth `main`)
- Modify: `requirements.txt`
- Modify: `.env.example`
- Test: `tests/test_search_vertex.py`

**Interfaces:**
- Produces: `vertex_search(company, person) -> dict` (same shape as `noop_search`); `gmail_drafter() -> callable(mime_bytes)` that calls `drafts().create` for `lizhenrong1718@gmail.com`.

- [ ] **Step 1: Add dependencies**

Append to `requirements.txt`:

```
google-api-python-client>=2.100
google-auth-oauthlib>=1.2
google-cloud-discoveryengine>=0.13
```

Run: `python3 -m pip install -r requirements.txt`
Expected: installs cleanly.

- [ ] **Step 2: Add config placeholders**

Append to `.env.example`:

```
# Vertex AI Search (Stage 4 enrichment)
VERTEX_PROJECT_ID=
VERTEX_LOCATION=global
VERTEX_ENGINE_ID=
# Gmail draft delivery (Stage 4) — must be authenticated as lizhenrong1718@gmail.com
GMAIL_OAUTH_CLIENT=./secrets/gmail_client.json
GMAIL_TOKEN_PATH=./secrets/gmail_token.json
```

- [ ] **Step 3: Write the shape test for `vertex_search`**

Create `tests/test_search_vertex.py`:

```python
from lib import search


def test_vertex_search_normalizes_hits(monkeypatch):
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

- [ ] **Step 4: Run the test to verify it fails**

Run: `python3 -m pytest tests/test_search_vertex.py -q`
Expected: FAIL — `vertex_search` / `_raw_vertex_search` / `_extract_enrichment` not defined.

- [ ] **Step 5: Implement `vertex_search`**

Add to `lib/search.py`:

```python
import os


def _raw_vertex_search(query):
    """Query Vertex AI Search; return a list of {title, snippet, url}. Thin adapter."""
    from google.cloud import discoveryengine_v1 as de
    project = os.environ["VERTEX_PROJECT_ID"]
    location = os.environ.get("VERTEX_LOCATION", "global")
    engine = os.environ["VERTEX_ENGINE_ID"]
    client = de.SearchServiceClient()
    serving_config = (f"projects/{project}/locations/{location}/collections/default_collection/"
                      f"engines/{engine}/servingConfigs/default_config")
    resp = client.search(de.SearchRequest(serving_config=serving_config, query=query, page_size=5))
    hits = []
    for r in resp.results:
        doc = r.document.derived_struct_data
        hits.append({
            "title": doc.get("title", ""),
            "snippet": " ".join(s.get("snippet", "") for s in doc.get("snippets", [])),
            "url": doc.get("link", ""),
        })
    return hits


def _extract_enrichment(company, person, hits, client=None):
    """Haiku: turn raw search hits into best-effort card fields. Never fabricate — empty if nothing
    genuine is found."""
    from lib.llm.normalize import extract_enrichment
    return extract_enrichment(company, person, hits, client=client)


def vertex_search(company, person):
    query = f"{company} {person} recent announcement OR post OR launch OR funding".strip()
    hits = _raw_vertex_search(query)
    if not hits:
        return {}
    return _extract_enrichment(company, person, hits)
```

- [ ] **Step 6: Add the Haiku `extract_enrichment`**

Append to `lib/llm/normalize.py`:

```python
import json

_EXTRACT_SYSTEM = (
    "From the search hits, extract ONLY genuinely-supported fields for a cold email. Return JSON: "
    '{"why_now": "", "product_friction": "", "person_recent_signal": "", "person_built": "", '
    '"sources": {}}. Leave a field empty unless a hit clearly supports it — NEVER fabricate. Put the '
    "supporting URL in sources keyed by field name.")


def extract_enrichment(company, person, hits, client=None):
    if not hits:
        return {}
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    payload = json.dumps({"company": company, "person": person, "hits": hits})
    resp = client.messages.create(
        model=MODEL,
        max_tokens=600,
        system=[{"type": "text", "text": _EXTRACT_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": payload}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1]) if i != -1 and j != -1 else {}
```

- [ ] **Step 7: Run the search test**

Run: `python3 -m pytest tests/test_search_vertex.py -q`
Expected: PASS (monkeypatched — no live calls).

- [ ] **Step 8: Implement the Gmail drafter + one-time auth**

Create `lib/gmail_auth.py`:

```python
"""Gmail draft delivery for lizhenrong1718@gmail.com — DRAFT creation only, never send.

One-time setup: put an OAuth client at $GMAIL_OAUTH_CLIENT, then run `python -m lib.gmail_auth` and
authorize as lizhenrong1718@gmail.com. That mints $GMAIL_TOKEN_PATH used by gmail_drafter().
"""
import base64
import os

# gmail.compose is the minimal scope that permits draft creation. This module never calls send().
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(os.environ["GMAIL_TOKEN_PATH"], SCOPES)
    return build("gmail", "v1", credentials=creds)


def gmail_drafter():
    svc = _service()

    def _drafter(mime_bytes):
        raw = base64.urlsafe_b64encode(mime_bytes).decode()
        svc.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()

    return _drafter


def main():
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(os.environ["GMAIL_OAUTH_CLIENT"], SCOPES)
    creds = flow.run_local_server(port=0)
    with open(os.environ["GMAIL_TOKEN_PATH"], "w") as f:
        f.write(creds.to_json())
    print(f"Saved Gmail token -> {os.environ['GMAIL_TOKEN_PATH']} (authorize as lizhenrong1718@gmail.com)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 9: Verify no send path leaked into draft delivery**

Run: `python3 -m pytest tests/test_draft_client.py tests/test_gmail_draft.py -q`
Expected: PASS. Also confirm by inspection that `lib/gmail_auth.py` uses `drafts().create` only (no `.send(`, no `messages().send`).

- [ ] **Step 10: One-time Gmail authorization (MANUAL — user runs this)**

Tell the user to place their Google OAuth client JSON at `./secrets/gmail_client.json`, then run in this session:

`! GMAIL_OAUTH_CLIENT=./secrets/gmail_client.json GMAIL_TOKEN_PATH=./secrets/gmail_token.json python -m lib.gmail_auth`

and complete the browser consent **as `lizhenrong1718@gmail.com`**. This is a prerequisite for `--gmail`; the pipeline runs without it (notes are always written to disk).

- [ ] **Step 11: Commit**

```bash
git add lib/search.py lib/gmail_auth.py lib/llm/normalize.py requirements.txt .env.example tests/test_search_vertex.py
git commit -m "feat: live Vertex search + Gmail draft adapters (config-gated)" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 12: Golden re-run over the six known companies

Verify the pipeline reproduces the §2.1 hook quality on the real last-run contacts, and inspect the persisted plans.

**Files:**
- Uses: `outputs/contacts.csv` (the 6 real rows), `outputs/*/signals-filtered.csv`
- Produces: `outputs/_golden/contacts_with_jd.csv`, `outputs/<track>/plans/*.json`, `outputs/<track>/notes/*.md`

- [ ] **Step 1: Backfill `jd_text` for the six real contacts**

Run:

```bash
python3 -c "from lib.enrich.jd import backfill_jd_text; \
print(backfill_jd_text('outputs/contacts.csv', 'outputs/gtm_eng/signals-filtered.csv', 'outputs/_golden/gtm_with_jd.csv'))"
```

Repeat for `ai_eng/signals-filtered.csv`, or concatenate both signal files first. Expected: prints the row count; each output row has a non-empty `jd_text` where the `dedupe_key` matched.

- [ ] **Step 2: Run the pipeline (notes + plans only, no Gmail)**

Run:

```bash
python3 -m lib.draft --worklist outputs/_golden/gtm_with_jd.csv --cap 10 --out-dir outputs/_golden
```

Expected: writes `outputs/_golden/<track>/notes/*.md` and `outputs/_golden/<track>/plans/*.json`. (Uses live Sonnet/Haiku; `noop_search` means person/product fields are empty and the Strategist falls back to `product_pain`/`growth_signal`.)

- [ ] **Step 3: Review against the §2.1 bar (MANUAL)**

Read each `plans/*.json` and `notes/*.md`. Confirm per draft: `problem_frame` is signal→pain→hedged consequence (not description); `angle` fits the role/signals; the note opens with the frame; exactly one link matching `chosen_artifact`; nothing exceeds the ceilings; subject is honest and angle-matched. Compare directly to the flat hooks in `outputs/{gtm_eng,ai_eng}/notes/` (the anti-pattern).

- [ ] **Step 4: Full test suite green**

Run: `python3 -m pytest -q`
Expected: PASS (entire suite).

- [ ] **Step 5: Commit the golden review notes** (not the generated outputs if `outputs/` is gitignored)

```bash
git add -A
git commit -m "test: golden re-run of Stage 4 over the six known companies" -m "Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review (completed while writing)

**Spec coverage:** SignalCard (T2) incl. `product_friction`/person fields (T2 + T11 extract); `jd_text` re-plumb (T1); merged Strategist + OutreachPlan (T5) with the three-angle taxonomy + signal→pain→consequence + hedged-consequence/never-fabricate grounding (T4/T5); persisted plan review checkpoint (T9); Writer on Sonnet consuming the plan (T6/T8); `4-note-framework.md` rebuilt around the three examples (T7); no embeddings / no LangChain (nothing introduces them); Vertex search + scrapers-deferred (T11 wires Vertex; person collector stays behind `search()` so an Apify actor is a later drop-in); Gmail draft-only push to `lizhenrong1718@gmail.com` (T10/T11); models Sonnet/Sonnet/Haiku (T3/T5/T8); golden bar (T12). Cap default 10 (T9). All spec sections map to a task.

**Placeholder scan:** no "TBD"/"handle edge cases"/"similar to Task N" — every code step shows complete code; the two inherently-manual steps (Gmail consent T11-S10, golden review T12-S3) give exact commands / explicit review criteria.

**Type consistency:** `search(company, person) -> dict` and `noop_search`/`vertex_search` share the shape (T2/T9/T11); `distill(jd) -> str` == `distill_jd_mandate` (T2/T3); `strategize(...)` signature identical in T5/T9; `OutreachPlan` keys (`angle, problem_frame, chosen_proof, chosen_artifact, bridge_line`) identical across T5/T6/T9; `push(subject, body, to)` == `push_gmail_draft` (T9/T10); `drafter(mime_bytes)` == `gmail_drafter()`'s return (T10/T11).
