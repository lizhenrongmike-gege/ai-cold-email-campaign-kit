# Stage 4 Draft Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn one hand-sourced contact + the free Apify company context into a grounded, reviewable founder email (subject + body), written by a single Opus 4.8 call — draft-only.

**Architecture:** Deterministic Python assembles a "brief" (grounding + role + company + one matched artifact); a single `claude-opus-4-8` call with a cached framework prefix and structured output returns `{subject, body}`; a draft-only writer saves a reviewable note file. All grounding is capped by `career_profile.yaml`.

**Tech Stack:** `python3`, `anthropic` SDK (Claude API, structured outputs, prompt caching), `pyyaml`, `python-docx`, `pytest`.

## Global Constraints

- **Draft-only, always.** `lib/draft_client.py` writes a draft file and **must contain no send path** — no `send`, no SMTP, no Gmail send call. Verified by test.
- **Hard cap 25** drafts per run.
- **Grounding ceiling.** Every claim/metric/framing comes from `career_profile.yaml`; nothing beyond it. No invented experience.
- **No impersonation, no attachments** in generated drafts (enforced in `4-note-framework.md` and a guard test).
- **Model:** the draft call uses exactly `claude-opus-4-8`. (Other stages use `claude-haiku-4-5`; not in this plan.)
- **Keys from `.env` only**, never printed: `ANTHROPIC_API_KEY`. Load via `python-dotenv`.
- **Env:** `python3`/`pip3` only (no `python`). Tests: `python3 -m pytest -q`. Use `requests`/`curl`, never stdlib `urllib`.
- **Structured output** via `output_config.format` (json_schema); **prompt-cache** the framework system prompt with `cache_control: {"type": "ephemeral"}`.

---

### Task 1: Profile schema + loader

**Files:**
- Create: `lib/profile.py`
- Create: `tests/fixtures/career_profile_sample.yaml`
- Test: `tests/test_profile.py`
- Modify: `requirements.txt` (add `pyyaml>=6.0`)

**Interfaces:**
- Produces: `Bullet(claim, metric, methods, keywords)`, `Artifact(name, one_line, outcome, url, keywords)`,
  `Profile(summaries, bullets, artifacts, ceilings)` with methods `summary(track)->str`,
  `bullets(track)->list[Bullet]`, `artifacts(track)->list[Artifact]`, `ceilings->list[str]`;
  `load_profile(path)->Profile`.

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:
```
pyyaml>=6.0
```
Run: `pip3 install pyyaml`

- [ ] **Step 2: Write the fixture**

Create `tests/fixtures/career_profile_sample.yaml`:
```yaml
professional_summaries:
  ai_eng: "Early-career AI/agent engineer who ships end-to-end LLM features."
  gtm_eng: "Growth-systems generalist who builds GTM tooling."
tracks:
  ai_eng:
    bullets:
      - claim: "Built an agent that automates support triage"
        metric: "cut handle time 30%"
        methods: ["LLM", "tool-use", "eval harness"]
        keywords: ["agent", "llm", "eval", "support"]
    artifacts:
      - name: "AgentTriage"
        one_line: "An LLM agent that triages inbound support tickets"
        outcome: "used on 5k+ real tickets"
        url: "https://github.com/example/agenttriage"
        keywords: ["agent", "llm", "support", "eval"]
  gtm_eng:
    bullets:
      - claim: "Built a lead-scoring pipeline"
        metric: "2x reply rate"
        methods: ["python", "enrichment"]
        keywords: ["growth", "gtm", "scoring"]
    artifacts:
      - name: "LeadRank"
        one_line: "A deterministic lead-scoring pipeline"
        outcome: "ran on 20k leads"
        url: "https://github.com/example/leadrank"
        keywords: ["growth", "gtm", "scoring"]
ceilings:
  - "No experience claim beyond what the resume states."
  - "No metric above those listed here."
```

- [ ] **Step 3: Write the failing test**

Create `tests/test_profile.py`:
```python
from lib.profile import load_profile

FIX = "tests/fixtures/career_profile_sample.yaml"


def test_load_profile_parses_summaries_bullets_artifacts_ceilings():
    p = load_profile(FIX)
    assert p.summary("ai_eng").startswith("Early-career AI")
    bullets = p.bullets("ai_eng")
    assert bullets[0].claim.startswith("Built an agent")
    assert bullets[0].metric == "cut handle time 30%"
    assert "agent" in bullets[0].keywords
    arts = p.artifacts("ai_eng")
    assert arts[0].name == "AgentTriage"
    assert arts[0].url == "https://github.com/example/agenttriage"
    assert any("resume" in c for c in p.ceilings)
    assert p.artifacts("gtm_eng")[0].name == "LeadRank"
```

- [ ] **Step 4: Run test to verify it fails**

Run: `python3 -m pytest tests/test_profile.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'lib.profile'`

- [ ] **Step 5: Implement `lib/profile.py`**

```python
"""Load career_profile.yaml — the grounded proof bank. It is the ceiling."""
from dataclasses import dataclass, field
import yaml


@dataclass
class Bullet:
    claim: str
    metric: str = ""
    methods: list = field(default_factory=list)
    keywords: list = field(default_factory=list)


@dataclass
class Artifact:
    name: str
    one_line: str
    outcome: str = ""
    url: str = ""
    keywords: list = field(default_factory=list)


@dataclass
class Profile:
    summaries: dict            # track -> str
    _bullets: dict             # track -> list[Bullet]
    _artifacts: dict           # track -> list[Artifact]
    ceilings: list

    def summary(self, track):
        return self.summaries.get(track, "")

    def bullets(self, track):
        return self._bullets.get(track, [])

    def artifacts(self, track):
        return self._artifacts.get(track, [])


def load_profile(path):
    with open(path) as f:
        raw = yaml.safe_load(f) or {}
    tracks = raw.get("tracks", {})
    bullets, artifacts = {}, {}
    for track, block in tracks.items():
        bullets[track] = [Bullet(**b) for b in (block.get("bullets") or [])]
        artifacts[track] = [Artifact(**a) for a in (block.get("artifacts") or [])]
    return Profile(
        summaries=raw.get("professional_summaries", {}),
        _bullets=bullets,
        _artifacts=artifacts,
        ceilings=raw.get("ceilings", []),
    )
```

- [ ] **Step 6: Run test to verify it passes**

Run: `python3 -m pytest tests/test_profile.py -q`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add lib/profile.py tests/test_profile.py tests/fixtures/career_profile_sample.yaml requirements.txt
git commit -m "feat: career_profile.yaml schema + loader"
```

---

### Task 2: `parse_resume.py` + author the real `career_profile.yaml`

**Files:**
- Create: `lib/parse_resume.py`
- Create: `career_profile.yaml` (gitignored — real content)
- Test: `tests/test_parse_resume.py`
- Modify: `requirements.txt` (add `python-docx>=1.1`)
- Modify: `.gitignore` (ensure `career_profile.yaml` ignored — already listed per spec; verify)

**Interfaces:**
- Produces: `extract_paragraphs(doc)->list[str]` (doc is any object exposing `.paragraphs`, each with `.text`).

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:
```
python-docx>=1.1
```
Run: `pip3 install python-docx`

- [ ] **Step 2: Write the failing test**

Create `tests/test_parse_resume.py`:
```python
from lib.parse_resume import extract_paragraphs


class _Para:
    def __init__(self, text):
        self.text = text


class _Doc:
    def __init__(self, texts):
        self.paragraphs = [_Para(t) for t in texts]


def test_extract_paragraphs_strips_and_skips_blanks():
    doc = _Doc(["Professional Summary", "", "   ", "Built an agent (cut time 30%)"])
    assert extract_paragraphs(doc) == ["Professional Summary", "Built an agent (cut time 30%)"]
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m pytest tests/test_parse_resume.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'lib.parse_resume'`

- [ ] **Step 4: Implement `lib/parse_resume.py`**

```python
"""One-time helper: dump GTM.docx text so career_profile.yaml can be authored from it.

Authoring career_profile.yaml is a grounded content step (see the plan) — this module only
extracts the source text. It never invents content.

CLI:
    python3 -m lib.parse_resume GTM.docx
"""
import sys


def extract_paragraphs(doc):
    """Return non-empty, stripped paragraph texts from a python-docx Document."""
    return [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]


def _load_docx_text(path):
    import docx  # python-docx; imported lazily so tests don't need the package
    return extract_paragraphs(docx.Document(path))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -m lib.parse_resume <path-to.docx>")
    for line in _load_docx_text(sys.argv[1]):
        print(line)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python3 -m pytest tests/test_parse_resume.py -q`
Expected: PASS

- [ ] **Step 6: Author the real `career_profile.yaml` (content step)**

Run `python3 -m lib.parse_resume GTM.docx` to get the source text. Then author
`career_profile.yaml` at repo root using the Task-1 schema, **grounded strictly in that text**:
- `professional_summaries.gtm_eng`: from the GTM.docx summary.
- `professional_summaries.ai_eng`: **author from the same experience** — reframe the GTM builds
  toward AI/agent engineering. **No new claims, no new metrics.**
- `tracks.<track>.bullets`: one entry per resume bullet — `claim`, `metric` (only if stated),
  `methods`, `keywords`.
- `tracks.<track>.artifacts`: real projects with a real `url`, `one_line`, and a stated `outcome`.
- `ceilings`: explicit lines naming the max claims/metrics the resume supports.

Validate it loads:
```bash
python3 -c "from lib.profile import load_profile; p=load_profile('career_profile.yaml'); print(p.summary('ai_eng')[:40]); print(len(p.bullets('ai_eng')), 'ai bullets'); print(p.artifacts('ai_eng')[0].url)"
```
Expected: prints the ai_eng summary head, a bullet count ≥ 1, and a real artifact URL.

- [ ] **Step 7: Commit (code only — career_profile.yaml is gitignored)**

```bash
grep -q '^career_profile.yaml' .gitignore || echo 'career_profile.yaml' >> .gitignore
git add lib/parse_resume.py tests/test_parse_resume.py requirements.txt .gitignore
git commit -m "feat: parse_resume docx extractor (career_profile.yaml authored, gitignored)"
```

---

### Task 3: Worklist + brief assembly + artifact selection

**Files:**
- Create: `lib/draft.py`
- Create: `tests/fixtures/worklist_sample.csv`
- Test: `tests/test_draft.py`

**Interfaces:**
- Consumes: `Profile`, `Artifact` from `lib/profile.py`.
- Produces: `ContactRecord` dataclass (fields below); `load_worklist(path)->list[ContactRecord]`;
  `select_artifact(profile, track, role_title, extra_keywords)->Artifact`;
  `build_brief(record, profile, artifact)->str`.

- [ ] **Step 1: Write the fixture worklist**

Create `tests/fixtures/worklist_sample.csv` (header = the intake schema):
```csv
company,domain,role_title,apply_url,track,what_they_build,team_size,batch,recent_hook,hook_source_url,person_first_name,person_last_name,person_title,is_founder,person_email,email_confidence,person_linkedin
Autosana,autosana.ai,Founding Engineer,https://ycombinator.com/companies/autosana,ai_eng,AI agents for E2E testing across mobile & web,4,S25,,,Jason,Steinberg,Co-founder & CEO,y,jason@autosana.ai,likely,
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_draft.py`:
```python
from lib.profile import load_profile
from lib.draft import ContactRecord, load_worklist, select_artifact, build_brief

PROFILE = "tests/fixtures/career_profile_sample.yaml"
WORKLIST = "tests/fixtures/worklist_sample.csv"


def test_load_worklist_reads_contact_record():
    rows = load_worklist(WORKLIST)
    assert len(rows) == 1
    r = rows[0]
    assert isinstance(r, ContactRecord)
    assert r.company == "Autosana"
    assert r.role_title == "Founding Engineer"
    assert r.track == "ai_eng"
    assert r.person_first_name == "Jason"
    assert r.person_email == "jason@autosana.ai"
    assert r.email_confidence == "likely"


def test_select_artifact_picks_best_keyword_overlap():
    p = load_profile(PROFILE)
    art = select_artifact(p, "ai_eng", "Founding Engineer, AI agents", ["agent", "eval"])
    assert art.name == "AgentTriage"


def test_build_brief_is_grounded_and_names_role_person_one_artifact():
    p = load_profile(PROFILE)
    r = load_worklist(WORKLIST)[0]
    art = select_artifact(p, r.track, r.role_title, r.what_they_build.split())
    brief = build_brief(r, p, art)
    assert "Founding Engineer" in brief           # role named
    assert "Autosana" in brief                    # company named
    assert "Jason Steinberg" in brief             # person named
    assert "AgentTriage" in brief                 # exactly one artifact
    assert "https://github.com/example/agenttriage" in brief
    assert "LeadRank" not in brief                # not the other track's artifact
    assert "CEILINGS" in brief                    # ceiling passed to the model
    assert "AI agents for E2E testing" in brief   # company hook (falls back to what_they_build)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_draft.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'lib.draft'`

- [ ] **Step 4: Implement `lib/draft.py` (worklist + brief; run_draft added in Task 6)**

```python
"""Stage 4 draft engine — deterministic brief assembly + artifact selection.

The LLM writing call lives in lib/llm/draft.py; the draft-only writer in lib/draft_client.py.
"""
import csv
import re
from dataclasses import dataclass, fields

WORKLIST_COLUMNS = [
    "company", "domain", "role_title", "apply_url", "track",
    "what_they_build", "team_size", "batch", "recent_hook", "hook_source_url",
    "person_first_name", "person_last_name", "person_title", "is_founder",
    "person_email", "email_confidence", "person_linkedin",
]


@dataclass
class ContactRecord:
    company: str = ""
    domain: str = ""
    role_title: str = ""
    apply_url: str = ""
    track: str = ""
    what_they_build: str = ""
    team_size: str = ""
    batch: str = ""
    recent_hook: str = ""
    hook_source_url: str = ""
    person_first_name: str = ""
    person_last_name: str = ""
    person_title: str = ""
    is_founder: str = ""
    person_email: str = ""
    email_confidence: str = ""
    person_linkedin: str = ""


def load_worklist(path):
    names = {f.name for f in fields(ContactRecord)}
    with open(path, newline="") as f:
        return [ContactRecord(**{k: (row.get(k) or "") for k in names}) for row in csv.DictReader(f)]


def _tokens(text):
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(t) > 2}


def select_artifact(profile, track, role_title, extra_keywords):
    """Deterministic top-1 by keyword overlap. Enforces the one-link rule."""
    arts = profile.artifacts(track)
    if not arts:
        raise ValueError(f"No artifacts in career_profile.yaml for track '{track}'")
    want = _tokens(role_title) | {k.lower() for k in extra_keywords}
    return max(arts, key=lambda a: len(want & {k.lower() for k in a.keywords}))


def build_brief(record, profile, artifact):
    r = record
    hook = r.recent_hook.strip() or r.what_they_build.strip()
    hook_src = f" [source: {r.hook_source_url}]" if r.hook_source_url else ""
    founder = "yes" if r.is_founder.strip().lower() in ("y", "yes", "true") else "no"
    lines = [
        f"TRACK: {r.track}",
        f"ROLE: {r.role_title} @ {r.company}",
        f"PERSON: {r.person_first_name} {r.person_last_name} ({r.person_title}); founder={founder}",
        f"COMPANY — what they build: {r.what_they_build}",
        f"COMPANY — stage: team {r.team_size}, batch {r.batch}",
        f"COMPANY — recent hook: {hook}{hook_src}",
        f"MY SUMMARY ({r.track}): {profile.summary(r.track)}",
        "MY PROOF POINTS (ground every claim in these; never exceed):",
    ]
    for b in profile.bullets(r.track):
        metric = f" ({b.metric})" if b.metric else ""
        methods = f" [methods: {', '.join(b.methods)}]" if b.methods else ""
        lines.append(f"  - {b.claim}{metric}{methods}")
    lines.append(
        f"MY ARTIFACT (link exactly this one): {artifact.name} — {artifact.one_line}"
        f" — {artifact.outcome} — {artifact.url}"
    )
    lines.append("CEILINGS (never exceed):")
    for c in profile.ceilings:
        lines.append(f"  - {c}")
    return "\n".join(lines)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_draft.py -q`
Expected: PASS (3 tests)

- [ ] **Step 6: Commit**

```bash
git add lib/draft.py tests/test_draft.py tests/fixtures/worklist_sample.csv
git commit -m "feat: worklist loader + grounded brief assembly + artifact selection"
```

---

### Task 4: The note framework (`4-note-framework.md`)

**Files:**
- Create: `4-note-framework.md`
- Test: `tests/test_framework_doc.py`

**Interfaces:**
- Produces: `4-note-framework.md` — the frozen system prompt the draft call caches. No code interface;
  the guard test asserts the required rules are present so the framework can't silently drift.

- [ ] **Step 1: Write the failing test**

Create `tests/test_framework_doc.py`:
```python
def test_framework_encodes_the_hard_rules():
    text = open("4-note-framework.md").read().lower()
    for needle in [
        "subject",            # subject formula present
        "interested in",      # honest self-describing subject pattern
        "one link",           # exactly one artifact link
        "never attach",       # no attachments
        "no impersonation",   # honesty guardrail
        "15 min",             # low-friction time ask
        "ceiling",            # grounding ceiling
    ]:
        assert needle in text, f"framework missing rule: {needle}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_framework_doc.py -q`
Expected: FAIL with `FileNotFoundError: 4-note-framework.md`

- [ ] **Step 3: Write `4-note-framework.md`**

```markdown
# 4 — Note Framework (Stage [4] system prompt)

You write ONE cold email (subject + body) from a founder-outreach job seeker to the person in
charge of hiring for a specific role. Output JSON: `{"subject": ..., "body": ...}`. The user turn is
a grounded BRIEF — use only what it contains. **Ground every claim in the brief's proof points and
never exceed its CEILINGS.**

## Subject — honest self-description (never clickbait, never impersonation)
Format: `[sharp qualifier] interested in [role title] @ [company]`. ≤ ~9 words, low caps.
Examples of the pattern: "New-grad AI engineer interested in Founding Engineer @ Autosana."
**No impersonation** — never imply you are a colleague, referral, or existing contact you are not.

## Body — 3 moves, ~75–110 words, one ask
1. Why you're writing: name the exact role + one specific true company hook (the brief's recent
   hook) + the honest connection ("you're leading hiring for this, so I'm reaching out directly").
2. Why you: one or two sentences mapping your background to the role, with **one** quantified proof
   and **exactly one link** — the brief's artifact. **Never attach** anything; a single link only.
3. Low-friction ask: "would you be open to a quick 15 min?" — the goal is to get time, not the job.

## Hard rules
- Name the exact role. One link. One proof. One ask.
- **Never attach; never impersonate; no more than one link.**
- Stay within the CEILINGS; invent nothing not in the brief.
- Plain, warm, direct. No buzzwords, no filler, no multi-paragraph pitch.
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_framework_doc.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add 4-note-framework.md tests/test_framework_doc.py
git commit -m "feat: 4-note-framework.md (subject formula + body moves + guardrails)"
```

---

### Task 5: The Opus draft call (`lib/llm/draft.py`)

**Files:**
- Create: `lib/llm/__init__.py` (empty)
- Create: `lib/llm/draft.py`
- Test: `tests/test_llm_draft.py`
- Modify: `requirements.txt` (add `anthropic>=0.40`)

**Interfaces:**
- Produces: `generate_note(framework, brief, client=None)->dict` returning `{"subject": str, "body": str}`.
  Uses `claude-opus-4-8`, structured output, cached framework system prompt. `client` is injectable
  for tests (defaults to `anthropic.Anthropic()`).

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:
```
anthropic>=0.40
```
Run: `pip3 install anthropic`

- [ ] **Step 2: Write the failing test (mocks the client — no real API call)**

Create `tests/test_llm_draft.py`:
```python
from lib.llm.draft import generate_note


class _Block:
    type = "text"
    text = '{"subject": "New-grad AI engineer interested in Founding Engineer @ Autosana", "body": "Hi Jason,\\n..."}'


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


def test_generate_note_returns_subject_and_body():
    client = _FakeClient()
    out = generate_note("FRAMEWORK TEXT", "BRIEF TEXT", client=client)
    assert out["subject"].startswith("New-grad AI engineer")
    assert out["body"].startswith("Hi Jason")


def test_generate_note_uses_opus_caches_framework_and_sends_brief():
    client = _FakeClient()
    generate_note("FRAMEWORK TEXT", "BRIEF TEXT", client=client)
    call = client.calls[0]
    assert call["model"] == "claude-opus-4-8"
    # framework is the cached system prefix
    assert call["system"][0]["text"] == "FRAMEWORK TEXT"
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    # brief is the volatile user turn
    assert call["messages"][0]["content"] == "BRIEF TEXT"
    # structured output requested
    assert call["output_config"]["format"]["type"] == "json_schema"
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_llm_draft.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'lib.llm'`

- [ ] **Step 4: Implement `lib/llm/draft.py`**

```python
"""Stage 4 draft generation — a single Claude Opus 4.8 call.

System prompt = the frozen note framework (prompt-cached). User turn = the per-contact brief
(volatile). Output = {subject, body} via structured output. Draft text only; sending never happens
here or anywhere in this pipeline.
"""
import json
import os

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-opus-4-8"
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["subject", "body"],
    "additionalProperties": False,
}


def generate_note(framework, brief, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        thinking={"type": "adaptive"},
        system=[{"type": "text", "text": framework, "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        messages=[{"role": "user", "content": brief}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    data = json.loads(text)
    return {"subject": data["subject"], "body": data["body"]}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_llm_draft.py -q`
Expected: PASS (2 tests)

- [ ] **Step 6: Commit**

```bash
git add lib/llm/__init__.py lib/llm/draft.py tests/test_llm_draft.py requirements.txt
git commit -m "feat: single Opus 4.8 draft call (structured output, cached framework)"
```

---

### Task 6: Draft-only writer + orchestrator

**Files:**
- Create: `lib/draft_client.py`
- Modify: `lib/draft.py` (add `run_draft`)
- Test: `tests/test_draft_client.py`
- Test: `tests/test_draft_run.py`

**Interfaces:**
- Consumes: `load_worklist`, `select_artifact`, `build_brief` (Task 3); `generate_note` (Task 5); `load_profile` (Task 1).
- Produces: `lib/draft_client.py::write_note(out_dir, track, company, subject, body, meta)->Path`
  (draft file only, **no send**); `lib/draft.py::run_draft(worklist_path, profile_path, framework_path,
  out_dir, cap=25, generate=generate_note)->list[Path]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_draft_client.py`:
```python
import inspect
from pathlib import Path

import lib.draft_client as dc


def test_draft_client_has_no_send_path():
    src = inspect.getsource(dc).lower()
    for banned in ["def send", "smtp", ".send(", "send_message"]:
        assert banned not in src, f"draft_client must not send: found {banned!r}"


def test_write_note_writes_subject_and_body(tmp_path):
    path = dc.write_note(tmp_path, "ai_eng", "Autosana", "Sub", "Body here", {"to": "jason@autosana.ai"})
    assert path.exists()
    text = path.read_text()
    assert "Sub" in text and "Body here" in text and "jason@autosana.ai" in text
    assert Path(path).parent.name == "notes"
```

Create `tests/test_draft_run.py`:
```python
from lib.draft import run_draft


def _fake_generate(framework, brief, client=None):
    assert "Founding Engineer" in brief  # brief really reaches the model
    return {"subject": "New-grad AI engineer interested in Founding Engineer @ Autosana",
            "body": "Hi Jason, ..."}


def test_run_draft_writes_one_note_per_contact(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        out_dir=tmp_path,
        generate=_fake_generate,
    )
    assert len(paths) == 1
    text = paths[0].read_text()
    assert "Founding Engineer @ Autosana" in text
    assert "Hi Jason" in text


def test_run_draft_respects_cap(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        out_dir=tmp_path,
        cap=0,
        generate=_fake_generate,
    )
    assert paths == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_draft_client.py tests/test_draft_run.py -q`
Expected: FAIL (`ModuleNotFoundError: No module named 'lib.draft_client'` / `run_draft` missing)

- [ ] **Step 3: Implement `lib/draft_client.py`**

```python
"""Draft-only writer. Writes a reviewable note file. THERE IS NO SEND PATH HERE — by design."""
from pathlib import Path


def write_note(out_dir, track, company, subject, body, meta):
    notes_dir = Path(out_dir) / track / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    slug = "".join(c.lower() if c.isalnum() else "-" for c in company).strip("-") or "company"
    path = notes_dir / f"{slug}.md"
    to = meta.get("to", "")
    conf = meta.get("email_confidence", "")
    role = meta.get("role", "")
    header = f"<!-- DRAFT ONLY — review before sending. to: {to} ({conf}) · role: {role} -->"
    path.write_text(f"{header}\n\nSubject: {subject}\n\n{body}\n")
    return path
```

- [ ] **Step 4: Implement `run_draft` in `lib/draft.py`**

Append to `lib/draft.py`:
```python
def run_draft(worklist_path, profile_path, framework_path, out_dir, cap=25, generate=None):
    """Assemble each brief, generate the note, write a draft file. Draft-only, capped."""
    from lib.profile import load_profile
    from lib.draft_client import write_note
    if generate is None:
        from lib.llm.draft import generate_note as generate
    profile = load_profile(profile_path)
    framework = open(framework_path).read()
    records = load_worklist(worklist_path)[:cap]
    out_paths = []
    for r in records:
        keywords = (r.what_they_build + " " + r.recent_hook).split()
        artifact = select_artifact(profile, r.track, r.role_title, keywords)
        brief = build_brief(r, profile, artifact)
        note = generate(framework, brief)
        path = write_note(
            out_dir, r.track, r.company, note["subject"], note["body"],
            {"to": r.person_email, "email_confidence": r.email_confidence,
             "role": f"{r.role_title} @ {r.company}"},
        )
        out_paths.append(path)
    return out_paths
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_draft_client.py tests/test_draft_run.py -q`
Expected: PASS (4 tests)

- [ ] **Step 6: Add the CLI entry point**

Append to `lib/draft.py`:
```python
if __name__ == "__main__":
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description="Stage 4 DRAFT: worklist -> outputs/<track>/notes/*.md (draft-only)")
    ap.add_argument("--worklist", required=True, help="CSV of hand-sourced contacts")
    ap.add_argument("--profile", default="career_profile.yaml")
    ap.add_argument("--framework", default="4-note-framework.md")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "outputs"))
    ap.add_argument("--cap", type=int, default=25)
    args = ap.parse_args()
    paths = run_draft(args.worklist, args.profile, args.framework, args.out_dir, cap=args.cap)
    print(f"[4] DRAFT: wrote {len(paths)} draft note(s) -> {args.out_dir}/<track>/notes/ [DRAFT ONLY]")
```

- [ ] **Step 7: Run the full suite**

Run: `python3 -m pytest -q`
Expected: PASS (all tests, including the pre-existing Stage 1/2 suite)

- [ ] **Step 8: Commit**

```bash
git add lib/draft_client.py lib/draft.py tests/test_draft_client.py tests/test_draft_run.py
git commit -m "feat: draft-only writer + run_draft orchestrator (Stage 4 end-to-end)"
```

---

### Task 7: Live smoke test (real Opus call on one contact)

**Files:** none (verification only).

- [ ] **Step 1: Ensure the key + real profile exist**

Confirm `.env` has `ANTHROPIC_API_KEY` and `career_profile.yaml` (real, from Task 2) loads.

- [ ] **Step 2: Build a one-row real worklist**

Create `outputs/_worklist_smoke.csv` with the intake header (Task 3) and **one real hand-sourced
contact** (a founder + email you obtained manually). `outputs/` is gitignored.

- [ ] **Step 3: Run the real draft**

Run: `python3 -m lib.draft --worklist outputs/_worklist_smoke.csv --cap 1`
Expected: `[4] DRAFT: wrote 1 draft note(s) ...`; open the note under
`outputs/<track>/notes/<company>.md` and confirm: subject follows the formula, body names the role,
one link, one 15-min ask, no attachment, nothing beyond the ceiling. **This is the quality gate for
the Apollo purchase decision.**

- [ ] **Step 4: No commit** (smoke artifacts live under gitignored `outputs/`).

---

## Notes for the implementer

- **Deferred to Plan B (Stage 3, post-Apollo-purchase):** automated contact resolution, the
  `company_context` Haiku distill, per-person reconciliation, and the thin `apollo_client`.
- **Deferred optimizations:** embedding-based bullet selection (v1 gives the model all track bullets
  and lets it choose within the ceiling); Gmail-draft push via the Gmail MCP (v1 writes reviewable
  `.md` notes the human pastes/sends); the reply-rate feedback loop.
