# SignalCard v2 — Phase A (decide + write) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Rebuild the card→Strategist→Writer half around a **flat candidate-signal** SignalCard and a **complete, application-shaped** email, built against a **stubbed enrichment** (curated-facts fallback) so it ships with zero external dependencies. Phase B swaps the stub for the real Apify/Vertex enrichment behind the same seam.

**Architecture:** `build_signalcard(record, *, distill, derive_themes, gather_signals)` assembles a `SignalCard` of flat `Signal`s. In Phase A, `gather_signals` defaults to `fallback_signals` (1–2 signals from curated `contacts.csv` facts). The Strategist picks one signal by role-fit (`chosen_signal` index, replacing the old `angle` enum); the Writer emits greeting → source-attributed hook → identity/intent → proof → optional link → CTA → sign-off. Draft-only.

**Tech Stack:** Python 3, `anthropic` (Haiku themes `claude-haiku-4-5`; Sonnet Strategist/Writer `claude-sonnet-5`), `pyyaml`, `pytest`.

**Spec:** `docs/superpowers/specs/2026-07-23-role-scoped-outreach-v2-design.md`.

## Global Constraints

- **DRAFT-ONLY.** No send path added or touched (`.send(`, `messages().send`, `drafts().send`, `smtp`, `send_message`).
- **Never fabricate.** Phase A signals come ONLY from curated `contacts.csv` fields; empty is valid and rendered honestly. No invented posts/metrics.
- **Offline / config-gated.** Phase A makes **zero network calls** — enrichment is the local `fallback_signals`; every LLM boundary is injected in tests. The autouse `VERTEX_*`-scrub fixture stays; no live adapter is reachable.
- **Models:** themes `claude-haiku-4-5`; Strategist & Writer `claude-sonnet-5`.
- **Injectable boundaries:** `distill`, `derive_themes`, `gather_signals`, `strategize_fn`, `generate`, `push` all injectable into `run_draft`.
- **Link optional, never attach.** Unlinked artifacts are first-class; the email includes a link only when the chosen artifact has one.
- **Subject** must be tied to the chosen signal, never `"[label] interested in [role] @ [company]"`.
- **Commit trailer** on every commit:
  ```
  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01NETQQPUHSUjB9783nmtK6L
  ```
- Stage only the files each task names (`git add <files>`), never `git add -A` (unrelated WIP in the tree).

---

## File Structure

| File | Change |
|---|---|
| `lib/enrich/signalcard.py` | Rewrite: `Signal` + `SignalCard` v2 + `to_prompt` + `build_signalcard` + `fallback_signals` |
| `lib/llm/themes.py` | Create: per-track backbone + `derive_themes` (Haiku sharpen) |
| `lib/llm/strategist.py` | v2: `chosen_signal` index + validation |
| `4-strategy.md` | Rewrite for flat signals + `chosen_signal` |
| `lib/profile.py` | Add sender `name` to `Profile` |
| `lib/draft.py` | `render_bank` (unlinked artifacts), `build_writer_brief` v2, `run_draft` v2 wiring |
| `4-note-framework.md` | Rewrite: application format |
| `tests/fixtures/career_profile_sample.yaml` | Add `name:` + one unlinked artifact |
| `tests/…` | New/updated unit + integration tests per task |

## Refactor sequencing note (read before Task A1)

This is a coupled rewrite of the card→Strategist→Writer→wiring chain, so the **shared** integration
tests (`tests/test_draft_run.py`, `tests/test_pipeline_integration.py`, `tests/test_founder_research_integration.py`)
are **expected to be red from A1 through A7** and are brought back green in A8–A9 (which update the
wiring and the integration tests). For tasks A1–A7:

- Each task must make **its own named tests pass** and must not regress tests **outside** the chain
  (e.g. `test_search_vertex.py`, `test_normalize.py`, `test_gmail_draft.py`, `test_find_roles.py`).
- Do **not** try to fix `test_draft_run.py` / `test_pipeline_integration.py` / `test_founder_research_integration.py`
  before the task that owns them (A8/A9). Treat their failures as expected and note them in the report.
- The **full suite is green at A9.** The final whole-branch review verifies that.

---

## Task A1: `Signal` + `SignalCard` v2 + `to_prompt`

**Files:** Modify `lib/enrich/signalcard.py` (replace the `SignalCard` dataclass + `to_prompt`, keep `_stage`/`_funding_whynow` for now — A2 uses them); Test `tests/test_signalcard.py`.

**Interfaces — Produces:**
- `Signal(source_type, theme, signal, implication, author="", date="", cite_quote="", cite_url="", corroboration=1)`
- `SignalCard(company, role_title, track, contact_name, contact_title, is_founder, jd_mandate, themes: list[str], signals: list[Signal])` with `.to_prompt() -> str`.

- [ ] **Step 1: Write the failing test** — replace the body of `tests/test_signalcard.py` with (keeps the fixture worklist load):

```python
from lib.draft import load_worklist
from lib.enrich.signalcard import Signal, SignalCard, build_signalcard, fallback_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def _card(signals):
    return SignalCard(company="Acme AI", role_title="Applied AI Engineer", track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own the agent eval platform",
                      themes=["evals", "agent reliability"], signals=signals)


def test_to_prompt_renders_header_themes_and_numbered_signals():
    s = Signal(source_type="person_post", theme="evals", signal="posted flaky agent evals hurt",
               implication="eval tooling is the gap this hire fills", author="Dana Lee",
               date="2026-02", cite_quote="our agent evals are flaky", cite_url="https://x.com/d/1")
    p = _card([s]).to_prompt()
    assert "Acme AI" in p and "Applied AI Engineer" in p
    assert "CONTACT: Dana Lee" in p
    assert "ROLE MANDATE: own the agent eval platform" in p
    assert "ROLE THEMES: evals" in p
    assert "[0] person_post" in p and "theme: evals" in p
    assert "SIGNAL" in p and "IMPLICATION" in p
    assert 'CITE' in p and "our agent evals are flaky" in p and "https://x.com/d/1" in p


def test_to_prompt_empty_signals_is_honest():
    p = _card([]).to_prompt()
    assert "(no signals gathered)" in p          # honest, not a crash
    assert "ROLE MANDATE" in p
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_signalcard.py -v`
Expected: FAIL — `ImportError`/`AttributeError` (Signal/new SignalCard not defined).

- [ ] **Step 3: Rewrite the top of `lib/enrich/signalcard.py`.** Replace everything from the module docstring through the end of the `SignalCard` class (the old `@dataclass class SignalCard … to_prompt`) with:

```python
"""SignalCard v2 — a flat list of role-relevant signals (facts + implication), the sole input the
Strategist sees. Enrichment (themes, signals) is injected so this is testable without live calls;
an empty signal list is a normal, honestly-rendered state.
"""
from dataclasses import dataclass, field


@dataclass
class Signal:
    source_type: str                 # company_post | person_post | web
    theme: str
    signal: str
    implication: str
    author: str = ""
    date: str = ""
    cite_quote: str = ""
    cite_url: str = ""
    corroboration: int = 1


@dataclass
class SignalCard:
    company: str
    role_title: str
    track: str
    contact_name: str
    contact_title: str
    is_founder: str
    jd_mandate: str
    themes: list = field(default_factory=list)
    signals: list = field(default_factory=list)

    def to_prompt(self):
        lines = [
            f"SIGNALCARD - {self.company} - {self.role_title} ({self.track})",
            f"CONTACT: {self.contact_name} - {self.contact_title} (founder: {self.is_founder or 'no'})",
            f"ROLE MANDATE: {self.jd_mandate or self.role_title}",
            f"ROLE THEMES: {' - '.join(self.themes) if self.themes else '(none derived)'}",
            "",
            "CANDIDATE SIGNALS  (role-relevant, flat - pick ONE angle):",
        ]
        if not self.signals:
            lines.append("  (no signals gathered - fall back to the role mandate itself)")
        for i, s in enumerate(self.signals):
            meta = f"{s.source_type} - theme: {s.theme}"
            if s.author:
                meta += f" - {s.author}"
            if s.corroboration and s.corroboration > 1:
                meta += f" - corroborated x{s.corroboration}"
            if s.date:
                meta += f" - {s.date}"
            lines.append(f"  [{i}] {meta}")
            lines.append(f"      SIGNAL -> {s.signal}")
            lines.append(f"      IMPLICATION -> {s.implication}")
            cite = s.cite_quote or "(no direct quote)"
            if s.cite_url:
                cite += f" - {s.cite_url}"
            lines.append(f"      CITE -> {cite}")
        return "\n".join(lines)
```

Leave the existing `_stage`, `_funding_whynow`, and `build_signalcard` below for now (A2/A3 rewrite them). If imports break because the old `build_signalcard` references removed fields, that is fine — A2/A3 fix it; but the module must still import. If needed, temporarily leave the old `build_signalcard` intact (tests for it were replaced above; A3 rewrites it).

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_signalcard.py -v`
Expected: PASS for the two new tests. (Other suites may fail until A3/A8 — that's expected mid-refactor; do not fix them here.)

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/signalcard.py tests/test_signalcard.py
git commit -m "feat: SignalCard v2 - flat Signal list + to_prompt"
```

---

## Task A2: `fallback_signals` (curated-facts enrichment stub)

**Files:** Modify `lib/enrich/signalcard.py`; Test `tests/test_signalcard.py`.

**Interfaces — Produces:** `fallback_signals(record, jd_mandate="", themes=None) -> list[Signal]` — 0–2 signals built ONLY from curated `contacts.csv` fields (funding → a `web` "funding/scale" signal; `what_they_build` + mandate → a `web` "role mandate" signal). Never fabricates; skips a signal when its source field is empty.

- [ ] **Step 1: Write the failing test** — append to `tests/test_signalcard.py`:

```python
def test_fallback_signals_from_funding_and_build():
    sigs = fallback_signals(REC, jd_mandate="own the agent eval platform")
    assert sigs, "fixture has funding/what_they_build -> at least one signal"
    assert all(s.source_type == "web" for s in sigs)
    # a funding signal exists when the record has latest_funding
    if REC.latest_funding.strip():
        assert any("fund" in s.theme.lower() or "scale" in s.theme.lower() for s in sigs)


def test_fallback_signals_never_fabricates_when_bare():
    bare = type(REC)(company="X", role_title="Eng", track="ai_eng")   # all curated facts empty
    assert fallback_signals(bare) == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_signalcard.py::test_fallback_signals_from_funding_and_build -v`
Expected: FAIL — `fallback_signals` not defined.

- [ ] **Step 3: Add `fallback_signals` to `lib/enrich/signalcard.py`** (below the dataclasses):

```python
def fallback_signals(record, jd_mandate="", themes=None):
    """Phase-A enrichment stub: build signals ONLY from curated contacts.csv facts. Never fabricates;
    an empty list is valid (the card then leans on the role mandate)."""
    r = record
    out = []
    funding = r.latest_funding.strip()
    if funding:
        when = f" ({r.last_raised_at.strip()})" if r.last_raised_at.strip() else ""
        out.append(Signal(
            source_type="web", theme="funding/scale",
            signal=f"{r.company} raised {funding}{when}".strip(),
            implication="a recent raise usually means the team is scaling and this function is being "
                        "built out now",
            cite_url=r.hook_source_url.strip(), date=r.last_raised_at.strip()))
    build = r.what_they_build.strip()
    if build:
        out.append(Signal(
            source_type="web", theme="role mandate",
            signal=f"{r.company} builds {build}",
            implication=(jd_mandate or r.role_title)))
    return out
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_signalcard.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/signalcard.py tests/test_signalcard.py
git commit -m "feat: fallback_signals - curated-facts enrichment stub (never fabricates)"
```

---

## Task A3: `build_signalcard` v2 (assemble from injected boundaries)

**Files:** Modify `lib/enrich/signalcard.py` (replace the old `build_signalcard`, delete `_funding_whynow`; keep `_stage` only if still referenced — otherwise delete); Test `tests/test_signalcard.py`.

**Interfaces — Produces:** `build_signalcard(record, *, distill, derive_themes, gather_signals) -> SignalCard`. Computes `jd_mandate = distill(jd) if jd else role_title`; `themes = derive_themes(record, jd_mandate)`; `signals = gather_signals(record, jd_mandate, themes)`.

- [ ] **Step 1: Write the failing test** — append to `tests/test_signalcard.py`:

```python
def test_build_signalcard_v2_assembles_from_boundaries():
    card = build_signalcard(
        REC,
        distill=lambda jd: "own the agent eval platform",
        derive_themes=lambda rec, mandate: ["evals", "agent reliability"],
        gather_signals=lambda rec, mandate, themes: fallback_signals(rec, mandate, themes),
    )
    assert card.company == REC.company
    assert card.role_title == REC.role_title
    assert card.contact_name.startswith(REC.first_name)
    assert card.jd_mandate == "own the agent eval platform"
    assert card.themes == ["evals", "agent reliability"]
    assert isinstance(card.signals, list)
    p = card.to_prompt()
    assert "ROLE THEMES: evals" in p
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_signalcard.py::test_build_signalcard_v2_assembles_from_boundaries -v`
Expected: FAIL — old `build_signalcard` signature/behavior.

- [ ] **Step 3: Replace `build_signalcard` (and drop `_funding_whynow`)** in `lib/enrich/signalcard.py`:

```python
def build_signalcard(record, *, distill, derive_themes, gather_signals):
    r = record
    jd = r.jd_text.strip()
    jd_mandate = (distill(jd) if jd else r.role_title).strip()
    themes = derive_themes(r, jd_mandate)
    signals = gather_signals(r, jd_mandate, themes)
    return SignalCard(
        company=r.company,
        role_title=r.role_title,
        track=r.track,
        contact_name=f"{r.first_name} {r.last_name}".strip(),
        contact_title=r.person_title,
        is_founder=r.is_founder,
        jd_mandate=jd_mandate,
        themes=list(themes or []),
        signals=list(signals or []),
    )
```

Delete `_funding_whynow`. Keep `_stage` only if some remaining code references it; otherwise delete it too (grep `_stage` in the repo first).

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_signalcard.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/enrich/signalcard.py tests/test_signalcard.py
git commit -m "feat: build_signalcard v2 - assemble flat card from injected themes+signals"
```

---

## Task A4: `derive_themes` (per-track backbone + Haiku sharpen)

**Files:** Create `lib/llm/themes.py`; Test `tests/test_themes.py`.

**Interfaces — Produces:** `derive_themes(record, jd_mandate, client=None) -> list[str]` — the per-track backbone plus up to 2 Haiku-derived JD-specific themes (deduped); falls back to the backbone alone when no client/JD.

- [ ] **Step 1: Write the failing test** — `tests/test_themes.py`:

```python
from lib.draft import load_worklist
from lib.llm import themes as T

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]   # track ai_eng


class _Block:
    type = "text"; text = "model evaluation harness, latency optimization"


class _Resp:
    content = [_Block()]


class _FakeClient:
    def __init__(self): self.calls = []
    class _M:
        def __init__(self, o): self.o = o
        def create(self, **k): self.o.calls.append(k); return _Resp()
    @property
    def messages(self): return _FakeClient._M(self)


def test_backbone_present_and_haiku_sharpens():
    c = _FakeClient()
    out = T.derive_themes(REC, "build the agent eval platform", client=c)
    assert set(T.BACKBONE["ai_eng"]).issubset(set(out))          # backbone always present
    assert "model evaluation harness" in out                      # haiku-added theme merged
    assert c.calls[0]["model"] == "claude-haiku-4-5"
    assert len(out) == len(set(out))                              # deduped


def test_no_client_returns_backbone_only():
    out = T.derive_themes(REC, "", client=None, _offline=True)
    assert out == T.BACKBONE["ai_eng"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_themes.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Create `lib/llm/themes.py`:**

```python
"""Role themes: a fixed per-track backbone (approach c) sharpened with up to 2 JD-specific themes."""
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5"
BACKBONE = {
    "gtm_eng": ["outbound scaling", "lead routing", "lifecycle/activation",
                "funnel instrumentation", "GTM tool integration"],
    "ai_eng": ["agent reliability", "evals", "model/inference optimization",
               "production LLM systems", "data/extraction pipelines"],
}
_SYSTEM = ("Given a role and its one-line mandate, name AT MOST 2 extra problem themes this specific "
           "role solves that a generic list would miss. Output a comma-separated list, lowercase, no "
           "preamble. If nothing to add, output nothing.")


def derive_themes(record, jd_mandate, client=None, _offline=False):
    base = list(BACKBONE.get(record.track, []))
    if _offline or not jd_mandate.strip():
        return base
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=120,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": f"ROLE: {record.role_title} ({record.track})\nMANDATE: {jd_mandate}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    extra = [t.strip() for t in text.split(",") if t.strip()]
    out = base + [t for t in extra if t not in base]
    return out[:len(base) + 2]
```

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_themes.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/llm/themes.py tests/test_themes.py
git commit -m "feat: derive_themes - per-track backbone + Haiku JD sharpen"
```

---

## Task A5: Strategist v2 (`chosen_signal`)

**Files:** Modify `lib/llm/strategist.py` and `4-strategy.md`; Test `tests/test_strategist.py`.

**Interfaces — Produces:** `strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets, n_signals, client=None) -> dict` returning `{"chosen_signal": int, "problem_frame": str, "chosen_proof": int, "chosen_artifact": str, "bridge_line": str}`. Validates: `chosen_signal` in `[0, n_signals)` (int, not bool); `chosen_proof` in `[0, n_bullets)`; `chosen_artifact` in `artifact_names`; non-empty `problem_frame`/`bridge_line`.

- [ ] **Step 1: Write the failing test** — replace `tests/test_strategist.py` with:

```python
import pytest
from lib.llm import strategist as S


def _client(json_text):
    class _B:
        type = "text"; text = json_text
    class _R:
        content = [_B()]
    class _C:
        class _M:
            def create(self, **k): return _R()
        @property
        def messages(self): return _C._M()
    return _C()


GOOD = ('{"chosen_signal": 1, "problem_frame": "signal -> pain -> usually",'
        ' "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}')


def test_valid_plan_parses():
    plan = S.strategize("DOC", "CARD", "BANK", ["AgentTriage"], n_bullets=1, n_signals=3,
                        client=_client(GOOD))
    assert plan["chosen_signal"] == 1 and plan["chosen_proof"] == 0


def test_chosen_signal_out_of_range_rejected():
    bad = GOOD.replace('"chosen_signal": 1', '"chosen_signal": 9')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))


def test_chosen_signal_bool_rejected():
    bad = GOOD.replace('"chosen_signal": 1', '"chosen_signal": true')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))


def test_empty_problem_frame_rejected():
    bad = GOOD.replace('"signal -> pain -> usually"', 'null')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_strategist.py -v`
Expected: FAIL — signature/keys differ (`angle` vs `chosen_signal`, missing `n_signals`).

- [ ] **Step 3: Replace `lib/llm/strategist.py`:**

```python
"""Stage 4 Strategist - one Sonnet call: SignalCard v2 + proof bank -> validated OutreachPlan.
Picks ONE candidate signal by role-fit (chosen_signal), then the one proof; JSON parsed tolerantly
then validated so a bad plan fails fast."""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5"
_JSON_ONLY = ('Respond with ONLY a JSON object: {"chosen_signal": <int>, "problem_frame": "...", '
              '"chosen_proof": <int>, "chosen_artifact": "...", "bridge_line": "..."} - no fences.')


def _extract_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        raise ValueError(f"No JSON object in Strategist output: {text[:120]!r}")
    return json.loads(text[i:j + 1])


def _int_in_range(x, n):
    return type(x) is int and 0 <= x < n


def strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets, n_signals,
               client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=2000, thinking={"type": "adaptive"},
        system=[{"type": "text", "text": strategy_doc, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": _JSON_ONLY}],
        messages=[{"role": "user",
                   "content": f"SIGNALCARD:\n{card_prompt}\n\nMY PROOF BANK:\n{bank_prompt}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    plan = _extract_json(text)

    if not _int_in_range(plan.get("chosen_signal"), n_signals):
        raise ValueError(f"chosen_signal out of range: {plan.get('chosen_signal')!r}")
    if not _int_in_range(plan.get("chosen_proof"), n_bullets):
        raise ValueError(f"chosen_proof out of range: {plan.get('chosen_proof')!r}")
    if plan.get("chosen_artifact") not in artifact_names:
        raise ValueError(f"chosen_artifact not in bank: {plan.get('chosen_artifact')!r}")
    for k in ("problem_frame", "bridge_line"):
        if not str(plan.get(k) or "").strip():
            raise ValueError(f"Strategist returned empty {k}")
    return plan
```

- [ ] **Step 4: Rewrite `4-strategy.md`** to:

```markdown
# 4 - Strategy (Stage 4 Strategist system prompt)

You pick the outreach angle and the ONE proof for a cold email that is a JOB APPLICATION, from a
SignalCard (a flat list of role-relevant CANDIDATE SIGNALS about the company + person) and my proof
bank. Output JSON only:
`{"chosen_signal": <int>, "problem_frame": ..., "chosen_proof": <int>, "chosen_artifact": "<name>", "bridge_line": ...}`

## Pick ONE signal
- `chosen_signal` = the index of the ONE candidate signal most relevant to the ROLE MANDATE — the
  problem this hire is brought in to solve. A company problem the role would NOT own is the wrong pick,
  even if it is a sharper signal. A `person_post` the target wrote themselves is a valid pick (a warm
  peer angle) ONLY when its theme maps to the role.
- The signals are already flat and de-noised; judge them purely on role-fit.

## problem_frame - the shape that makes a hook land
Rewrite the chosen signal's SIGNAL + IMPLICATION as **specific observation -> the pain it implies -> a
hedged, general consequence.** A felt tension, never a description of what they build. Consequence
clauses stay general and hedged ("usually", "typically"); **never fabricate a specific metric about the
target.** Preserve the signal's CITE so the writer can attribute it ("I saw your post...", "on the news
of your raise..."). One or two sentences.

## Select the proof
- `chosen_proof` = the index of the one bullet in MY PROOF BANK that most directly answers the
  problem_frame.
- `chosen_artifact` = the exact `name` of the artifact that is that same project (linked or not).
- `bridge_line` = one sentence connecting the problem_frame to that proof.

## Hard rules
- `chosen_signal` is a valid signal index; `chosen_proof` a valid bank index; `chosen_artifact` an exact
  bank name.
- Ground everything in the SignalCard + bank; never exceed the CEILINGS; invent no signal not present.
```

- [ ] **Step 5: Run to verify pass**

Run: `python3 -m pytest tests/test_strategist.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add lib/llm/strategist.py 4-strategy.md tests/test_strategist.py
git commit -m "feat: Strategist v2 - chosen_signal by role-fit (replaces angle enum)"
```

---

## Task A6: Proof bank — sender name + unlinked artifacts

**Files:** Modify `lib/profile.py`, `lib/draft.py` (`render_bank`), `tests/fixtures/career_profile_sample.yaml`; Test `tests/test_draft.py` (render_bank).

**Interfaces:** `Profile` gains `name: str = ""` (from top-level `name:` in the YAML). `render_bank` renders every artifact uniformly, showing the URL only when present (unlinked artifacts are equal citizens).

- [ ] **Step 1: Write the failing test** — add to `tests/test_draft.py`:

```python
def test_render_bank_handles_unlinked_artifact():
    from lib.profile import load_profile
    from lib.draft import render_bank
    prof = load_profile("tests/fixtures/career_profile_sample.yaml")
    bank, names, n = render_bank(prof, "ai_eng")
    assert "AgentTriage" in bank
    # an unlinked artifact appears with no dangling URL text
    assert "NoLinkProof" in names          # fixture adds an unlinked artifact (Step 3)
    assert "— \n" not in bank and "—  —" not in bank   # no empty-url artifacts left dangling
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_draft.py::test_render_bank_handles_unlinked_artifact -v`
Expected: FAIL — fixture has no `NoLinkProof`.

- [ ] **Step 3: Add an unlinked artifact + a `name` to `tests/fixtures/career_profile_sample.yaml`.** Under `tracks.ai_eng.artifacts`, add an entry with NO `url:` key:

```yaml
      - name: "NoLinkProof"
        one_line: "A private client build with no public repo"
        outcome: "shipped end-to-end; metrics only"
```

And add a top-level key:

```yaml
name: "Test User"
```

- [ ] **Step 4: Add `name` to `Profile` in `lib/profile.py`.** Add the field and load it:

```python
@dataclass
class Profile:
    summaries: dict
    _bullets: dict
    _artifacts: dict
    ceilings: list
    name: str = ""

    def summary(self, track):
        return self.summaries.get(track, "")
    def bullets(self, track):
        return self._bullets.get(track, [])
    def artifacts(self, track):
        return self._artifacts.get(track, [])
```

and in `load_profile(...)`, add `name=raw.get("name", ""),` to the `Profile(...)` call.

- [ ] **Step 5: Make `render_bank` render unlinked artifacts cleanly.** In `lib/draft.py`, replace the artifact loop line in `render_bank`:

```python
    for a in artifacts:
        tail = f" — {a.url}" if a.url.strip() else ""
        lines.append(f"  - {a.name} — {a.one_line} — {a.outcome}{tail}")
```

- [ ] **Step 6: Run to verify pass**

Run: `python3 -m pytest tests/test_draft.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add lib/profile.py lib/draft.py tests/fixtures/career_profile_sample.yaml tests/test_draft.py
git commit -m "feat: sender name + unlinked artifacts are first-class in the proof bank"
```

---

## Task A7: Writer brief v2 + application-format framework

**Files:** Modify `lib/draft.py` (`build_writer_brief`) and `4-note-framework.md`; Test `tests/test_draft.py` + `tests/test_framework_doc.py`.

**Interfaces:** `build_writer_brief(plan, record, profile, card)` — now also takes the `card` (to pull `card.signals[plan["chosen_signal"]]` for the CITE) and emits greeting name, the chosen signal's source-attribution, identity/intent, proof, optional link, sign-off name, ceilings.

- [ ] **Step 1: Write the failing test** — add to `tests/test_draft.py`:

```python
def test_build_writer_brief_v2_carries_cite_and_signoff():
    from lib.profile import load_profile
    from lib.draft import build_writer_brief, load_worklist
    from lib.enrich.signalcard import Signal, SignalCard
    prof = load_profile("tests/fixtures/career_profile_sample.yaml")
    rec = load_worklist("tests/fixtures/worklist_sample.csv")[0]
    card = SignalCard(company=rec.company, role_title=rec.role_title, track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own evals", themes=["evals"],
                      signals=[Signal(source_type="person_post", theme="evals",
                                      signal="posted evals are flaky", implication="eval gap",
                                      author="Dana Lee", cite_quote="evals are flaky",
                                      cite_url="https://x.com/d/1")])
    plan = {"chosen_signal": 0, "problem_frame": "evals flaky -> trust gap",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}
    brief = build_writer_brief(plan, rec, prof, card)
    assert "GREET: Dana Lee" in brief or "Dana Lee" in brief
    assert "CITE" in brief and "evals are flaky" in brief and "https://x.com/d/1" in brief
    assert "SIGN OFF AS: Test User" in brief
    assert "IDENTITY" in brief or rec.role_title in brief


def test_build_writer_brief_unlinked_proof_has_no_link_line():
    from lib.profile import load_profile
    from lib.draft import build_writer_brief, load_worklist
    from lib.enrich.signalcard import Signal, SignalCard
    prof = load_profile("tests/fixtures/career_profile_sample.yaml")
    rec = load_worklist("tests/fixtures/worklist_sample.csv")[0]
    card = SignalCard(company=rec.company, role_title=rec.role_title, track="ai_eng",
                      contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                      jd_mandate="own evals", themes=["evals"], signals=[
                          Signal(source_type="web", theme="funding/scale",
                                 signal="raised seed", implication="scaling")])
    # NoLinkProof is index? use the artifact with no url
    names = [a.name for a in prof.artifacts("ai_eng")]
    idx = names.index("NoLinkProof")
    # choose a bullet index valid for ai_eng
    plan = {"chosen_signal": 0, "problem_frame": "x -> y", "chosen_proof": 0,
            "chosen_artifact": "NoLinkProof", "bridge_line": "b"}
    brief = build_writer_brief(plan, rec, prof, card)
    assert "LINK" not in brief.upper().split("SIGN OFF")[0] or "no link" in brief.lower()
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_draft.py::test_build_writer_brief_v2_carries_cite_and_signoff -v`
Expected: FAIL — `build_writer_brief` old signature (no `card`).

- [ ] **Step 3: Replace `build_writer_brief` in `lib/draft.py`:**

```python
def build_writer_brief(plan, record, profile, card):
    r = record
    bullets = profile.bullets(r.track)
    artifacts = profile.artifacts(r.track)
    b = bullets[plan["chosen_proof"]]
    art = next(a for a in artifacts if a.name == plan["chosen_artifact"])
    sig = card.signals[plan["chosen_signal"]] if card.signals else None
    metric = f" ({b.metric})" if b.metric else ""
    lines = [
        f"GREET: {r.first_name or card.contact_name}",
        f"ROLE (applying for): {r.role_title} @ {r.company}",
        f"PERSON: {card.contact_name} ({r.person_title}); founder={r.is_founder}",
        f"OPEN WITH THIS PROBLEM FRAME (observation -> pain -> hedged consequence): {plan['problem_frame']}",
    ]
    if sig:
        cite = sig.cite_quote or sig.signal
        src = sig.cite_url or f"({sig.source_type})"
        lines.append(f"CITE the observation honestly - source: {src}  quote: {cite}")
    lines += [
        f"IDENTITY + INTENT: an early-career {r.track} candidate; say you are interested in the "
        f"{r.role_title} opening.",
        f"BRIDGE: {plan['bridge_line']}",
        f"PROOF - state exactly this, do not exceed: {b.claim}{metric}",
    ]
    if art.url.strip():
        lines.append(f"LINK (optional, never attach): {art.url}  [{art.name}]")
    else:
        lines.append(f"PROOF PROJECT (no link available): {art.name} - do not invent a URL")
    lines.append(f"SIGN OFF AS: {profile.name or r.first_name or 'me'}")
    lines.append("CEILINGS (never exceed):")
    lines += [f"  - {c}" for c in profile.ceilings]
    return "\n".join(lines)
```

- [ ] **Step 4: Rewrite `4-note-framework.md`:**

```markdown
# 4 - Note Framework (Stage 4 Writer system prompt)

You write ONE cold email (subject + body) that is a JOB APPLICATION from an early-career candidate.
The user turn is a grounded BRIEF from the Strategist. Output JSON: `{"subject": ..., "body": ...}`.
**Use only what the brief contains. Never exceed its CEILINGS. Never attach anything. At most one link.**

## The email is a complete note - all five parts, in order
1. **Greeting:** `Hi <GREET first name>,`
2. **Source-attributed hook:** open by naming WHERE you saw it, then the tension. Use the brief's CITE:
   "I saw your post about ...", "I read that <Company> just raised ...". Then the problem_frame:
   specific observation -> the pain it implies -> a hedged, general consequence ("usually", "typically").
   Never state a specific metric about their company. 1-2 sentences.
3. **Identity + intent:** one line that makes this unmistakably an application - who you are and that you
   are interested in the exact role (from IDENTITY + INTENT). Early-career; no senior claims.
4. **Proof + optional link:** the ONE proof from the brief, stated within CEILINGS, tied to the hook.
   Include the LINK only if the brief gives one; if the brief says no link, name the project without a URL.
   Never attach.
5. **Ask + sign-off:** a low-friction ask ("would you be open to a quick 15 min?"), then:
   `Best,` / `<SIGN OFF AS>`.

## Hook phrasing by signal type (honest attribution only)
- **person_post** - reference their genuine post peer-to-peer: "Your post on X was spot on - I hit the
  same wall and ...".
- **company_post** - reference the company's post/announcement.
- **web** (funding/news) - reference the public signal: "Saw <Company> raised ...".
Never imply you are a colleague, referral, or existing contact.

## Subject - tied to the chosen signal, honest, <= ~9 words
An observation or question about THEIR problem (e.g. "Question about <Company>'s lead routing"). Never
"[my label] interested in [role] @ [company]". Low caps, no clickbait, no impersonation.

## Body - ~80-120 words, one ask
Warm, plain, direct. No buzzwords. One proof, at most one link, one ask. Stay within CEILINGS; invent
nothing not in the brief.
```

- [ ] **Step 5: Update the framework needle test.** In `tests/test_framework_doc.py`, update assertions to the new doc (greeting, sign-off, identity, "at most one link", subject rule). Replace any assertion that referenced the removed `angle` patterns. Example assertions:

```python
def test_framework_requires_complete_application_shape():
    doc = open("4-note-framework.md").read().lower()
    assert "greeting" in doc and "hi <greet" in doc
    assert "identity" in doc and "interested in the exact role" in doc
    assert "sign off as" in doc or "sign-off" in doc
    assert "at most one link" in doc
    assert "source-attributed" in doc
```

- [ ] **Step 6: Run to verify pass**

Run: `python3 -m pytest tests/test_draft.py tests/test_framework_doc.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add lib/draft.py 4-note-framework.md tests/test_draft.py tests/test_framework_doc.py
git commit -m "feat: Writer v2 - complete application email (greeting/identity/source-cite/sign-off, optional link)"
```

---

## Task A8: `run_draft` v2 wiring

**Files:** Modify `lib/draft.py` (`run_draft`); Test `tests/test_draft_run.py`.

**Interfaces:** `run_draft` default `build_card` uses `build_signalcard(distill=distill_jd_mandate, derive_themes=derive_themes, gather_signals=fallback_signals)`; strategize receives `n_signals=len(card.signals)`; `build_writer_brief(plan, r, profile, card)`. All injectable params retained (`web` removed — Phase A has no live search; it returns in Phase B).

- [ ] **Step 1: Write/adjust the failing test.** In `tests/test_draft_run.py`, ensure the injected `strategize_fn` signature is `(strategy, card_prompt, bank, artifact_names, n_bullets, n_signals)` and returns a plan with `chosen_signal`. Add:

```python
def test_run_draft_v2_passes_n_signals_and_card_to_brief(tmp_path):
    seen = {}
    def fake_card(r):
        from lib.enrich.signalcard import Signal, SignalCard
        return SignalCard(company=r.company, role_title=r.role_title, track=r.track,
                          contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                          jd_mandate="own evals", themes=["evals"],
                          signals=[Signal(source_type="web", theme="funding/scale",
                                          signal="raised seed", implication="scaling")])
    def fake_strat(strategy, card_prompt, bank, names, n_bullets, n_signals):
        seen["n_signals"] = n_signals
        return {"chosen_signal": 0, "problem_frame": "x -> y", "chosen_proof": 0,
                "chosen_artifact": names[0], "bridge_line": "b"}
    def fake_gen(framework, brief):
        seen["brief"] = brief
        return {"subject": "S", "body": "B"}
    from lib.draft import run_draft
    paths = run_draft("tests/fixtures/worklist_sample.csv",
                      "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                      build_card=fake_card, strategize_fn=fake_strat, generate=fake_gen)
    assert seen["n_signals"] == 1
    assert "SIGN OFF AS" in seen["brief"]
    assert paths
```

Update the other `test_draft_run.py` cases' fake `strategize_fn`/`build_card` to the v2 signatures.

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m pytest tests/test_draft_run.py -v`
Expected: FAIL — old `run_draft` calls `strategize_fn` without `n_signals` and `build_writer_brief` without `card`.

- [ ] **Step 3: Update `run_draft` in `lib/draft.py`.** Replace the default wiring + the loop body:

```python
def run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *,
              build_card=None, strategize_fn=None, generate=None, push=None):
    """Enrich -> strategize -> write. Draft-only, capped. Every boundary is injectable for tests."""
    from lib.profile import load_profile
    from lib.draft_client import write_note
    if build_card is None:
        from lib.enrich.signalcard import build_signalcard, fallback_signals
        from lib.llm.normalize import distill_jd_mandate
        from lib.llm.themes import derive_themes
        build_card = lambda r: build_signalcard(
            r, distill=distill_jd_mandate, derive_themes=derive_themes, gather_signals=fallback_signals)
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
                             len(card.signals))
        _persist_plan(out_dir, r.track, r.company, plan)
        brief = build_writer_brief(plan, r, profile, card)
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
```

Remove the now-unused `web`/`resolve_search` wiring and the `--no-web` CLI flag (Phase B reintroduces live search). Leave the `--gmail` path intact.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_draft_run.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/draft.py tests/test_draft_run.py
git commit -m "feat: run_draft v2 wiring - flat card + chosen_signal + application brief"
```

---

## Task A9: Offline end-to-end integration test

**Files:** Replace `tests/test_pipeline_integration.py` (and remove the now-obsolete `tests/test_founder_research_integration.py` if its assertions reference v1 fields — verify first).

**Interfaces:** run_draft real default wiring (fallback signals, offline), with only the 3 LLM leaves faked (`distill_jd_mandate`, `derive_themes`'s client via `_offline`, `strategist.strategize`, `draft.generate_note`).

- [ ] **Step 1: Write the test** — replace `tests/test_pipeline_integration.py` with:

```python
"""Offline integration: run_draft's REAL default wiring (build_signalcard -> fallback_signals ->
render_bank -> strategize -> brief -> generate), only the LLM leaves faked. Zero network calls."""
import json
from lib.draft import run_draft


def _fake_distill(jd):
    return "own the eval platform"

def _fake_themes(record, jd_mandate, client=None, _offline=False):
    return ["evals", "agent reliability"]

def _fake_strategize(strategy, card_prompt, bank, artifact_names, n_bullets, n_signals):
    assert "AgentTriage" in bank                    # real proof bank reached the Strategist
    assert "CANDIDATE SIGNALS" in card_prompt       # real flat card reached the Strategist
    assert n_signals >= 1
    return {"chosen_signal": 0, "problem_frame": "raised seed -> scaling -> usually strains ops",
            "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}

def _fake_generate(framework, brief):
    assert "SIGN OFF AS" in brief
    return {"subject": "Question about Acme AI's evals", "body": "Hi Dana,\n...\nBest,\nTest User"}


def test_run_draft_real_default_wiring_offline(tmp_path, monkeypatch):
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", _fake_distill)
    monkeypatch.setattr("lib.llm.themes.derive_themes", _fake_themes)
    monkeypatch.setattr("lib.llm.strategist.strategize", _fake_strategize)
    monkeypatch.setattr("lib.llm.draft.generate_note", _fake_generate)

    paths = run_draft("tests/fixtures/worklist_sample.csv",
                      "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", out_dir=tmp_path)
    assert len(paths) == 1
    text = paths[0].read_text()
    assert "Subject: Question about Acme AI's evals" in text
    plan = json.loads((tmp_path / "ai_eng" / "plans" / "acme-ai.json").read_text())
    assert plan["chosen_signal"] == 0
```

- [ ] **Step 2: Check and delete the obsolete v1 integration test.** `grep -n "person_recent_signal\|_raw_vertex_search\|web=True\|angle" tests/test_founder_research_integration.py` — it tests v1 (`web`, vertex, `angle`). Since Phase A removes `web` from `run_draft`, delete this file:

```bash
git rm tests/test_founder_research_integration.py
```

(Phase B reintroduces a live-enrichment integration test.)

- [ ] **Step 3: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS. Fix any remaining v1-referencing tests (e.g. `test_search_vertex.py` still tests `vertex_search`/`resolve_search` — those stay valid and untouched; `test_normalize.py::extract_enrichment` stays valid). If any test imports the removed `build_writer_brief` old signature or `SignalCard` v1 fields, update it to v2.

- [ ] **Step 4: Commit**

```bash
git add tests/test_pipeline_integration.py
git commit -m "test: offline end-to-end for SignalCard v2 real wiring; drop v1 vertex integration test"
```

---

## Self-Review

- **Spec coverage (Phase A):** flat card (A1) · curated-facts stub (A2) · assembly seam (A3) · themes backbone+sharpen (A4) · Strategist `chosen_signal` role-fit (A5) · sender name + unlinked artifacts (A6) · complete application writer + source-cite + sign-off + optional link (A7) · v2 wiring (A8) · offline integration (A9). Phase B (Apify/Vertex/Filter) intentionally excluded.
- **Type consistency:** `build_signalcard(record, *, distill, derive_themes, gather_signals)`; `gather_signals(record, jd_mandate, themes)`; `strategize(..., n_bullets, n_signals)` → plan with `chosen_signal`; `build_writer_brief(plan, record, profile, card)`. All match across A3/A5/A7/A8.
- **Offline guarantee:** Phase A default wiring calls no live adapter; A9 fakes the 4 LLM leaves and asserts real card/bank reached the Strategist. The autouse `VERTEX_*` scrub fixture remains.
- **No placeholders:** every step has complete code/tests/commands. The fixture `name`/`NoLinkProof` and `career_profile.yaml` `name:` are data values the user supplies for the real profile (tests use the fixture).

## Inputs needed from the user
1. The **sign-off name** for the real `career_profile.yaml` (`name:`). Tests use `"Test User"` in the fixture.
2. **Branch** to execute on (continue `stage4-strategist-signalcard`, or a fresh branch off it).
