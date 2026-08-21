# Founder-note sourcing kit

A job-search tool that finds early-stage AI/GTM roles, researches each company and the
person doing the hiring, and drafts **one** personalized outreach note per fit — reviewed
and sent by a human, never blasted.

---

**This system found your posting, researched your company, and drafted the first version of
the note you just read.** Then I read it, rewrote it, and sent it myself. It has never sent
an email unattended — the never-auto-send rule is enforced in code, not in good intentions.

You can check that in about ten seconds. Stage 4's only delivery path creates a Gmail
**draft** — [`lib/gmail_auth.py`](lib/gmail_auth.py) requests the narrow `gmail.compose` scope
and calls `drafts().create()` only. That scope is *incapable of sending*; the note lands in your
drafts folder for you to read, edit, and send by hand. There is no `messages().send`, no SMTP,
no send call anywhere in the codebase — and a test
([`tests/test_draft_client.py`](tests/test_draft_client.py)) fails the build if anyone ever
adds one:

> `for banned in ["def send", "smtp", ".send(", "send_message"]:`
> `    assert banned not in src, f"draft_client must not send: found {banned!r}"`
>
> `"""Draft-only writer. THERE IS NO SEND PATH HERE — by design."""`

(Prefer files? Run the stage with `--local` and it writes a reviewable `.md` per note instead.)

![demo](docs/demo.gif)

*The funnel running stage by stage — discover, filter, enrich — ending on a drafted note.*

## A few decisions worth knowing

**We qualify hard before spending a cent on personalization.**
Recency, location, seniority, and an experience-floor cut run first, then a track-fit
judgment pass — all *before* any Apollo lookup or model call
([`lib/find_roles.py`](lib/find_roles.py), [`lib/filters/`](lib/filters/),
[`2-filtering.md`](2-filtering.md)). Personalization is the expensive step; filtering first
is why this stays low-volume and every note is hand-finishable. It's why you're not getting
blasted.

**Every claim in the note is chained to a fixed proof bank — the model can't inflate it.**
The draft is assembled only from a structured `career_profile.yaml` (claims, metrics, real
artifacts) plus an explicit *"CEILINGS (never exceed)"* list, and the builder refuses to run
without a real linked artifact ([`lib/draft.py`](lib/draft.py),
[`lib/profile.py`](lib/profile.py) — *"It is the ceiling."*). The writer works from a
human-authored bank, not free imagination, so it can't claim experience that isn't there.

**Discovery uses maintained sources, not hand-rolled scrapers.**
It reads the open-source JobSpy library (LinkedIn, Indeed, Google, ZipRecruiter), Ashby's
public posting API, and YC's static directory — all behind one source-agnostic contract, so
adding a source is one adapter and one line ([`lib/contract.py`](lib/contract.py),
[`lib/sources/`](lib/sources/), [`1-sources.md`](1-sources.md)). Scrapers rot; libraries and
official endpoints don't.

**One dead source can't sink the sweep.**
Stage 1 fans out to every source and isolates each one. A source that throws — a dead Apify
token, a rate-limited board — is caught, logged (`FAILED: <source>`), and the rest of the
sweep still finishes and writes candidates (the `sweep()` function in
[`lib/find_roles.py`](lib/find_roles.py)). One flaky provider degrades the run; it never
aborts it.

**The net is topic-based, not title-based.**
It searches by *topic* — AI/agent, growth/GTM — across every department, not by the word
"engineer," because the best-fit roles are often oddly titled ("AI Innovation Associate").
Missing a good role because of its title is worse than reading a few extra; the filter
handles the noise downstream.

## The funnel

Stage 1 fans out to every source; from there everything narrows through the gates down to a
handful of drafts. Files between every stage, human review between every stage.

```
                    ┌──────────────────────────────────┐
                    │     lib.sweep · preset "all"      │   one knob: --hours-old
                    │    fan out to sources, isolated   │
                    └────────────────┬─────────────────┘
                                     │   one source failing ≠ sweep failing
        ┌────────────────────┬───────┴───────┬────────────────────┐
        ▼                    ▼               ▼
    ashby_jobs            jobspy         apify_yc_jobs
    (Ashby API)     (LinkedIn/Indeed/    (YC via Apify)
                     Google/ZipRec.)
        └────────────────────┴───────┬───────┴────────────────────┘
                                     ▼
                         outputs/signals.csv            deduped, append-only
                                     │
                     ┌───────────────┴───────────────┐   Stage 2 · Layer 1  (code)
                     │  recency → location → YOE cut  │
                     └───────────────┬───────────────┘
                                     ▼
                        outputs/candidates.csv
                                     │                   Stage 2 · Layer 2  (agent)
                                     ▼
                      outputs/roles-<date>.md            strong / possible / edge
                                     │                   Stage 3 · ENRICH   (Apollo)
                                     ▼
                        outputs/contacts.csv             decision-maker + verified email
                                     │                   Stage 4 · DRAFT    (Opus 4.8)
                                     ▼
                   outputs/<track>/notes/*.md            ← DRAFT ONLY · no send path
```

Each stage is a small, inspectable step. The pipeline stops between stages so a human can
look before anything moves forward — and Stage 4 only ever writes a file.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env          # add APOLLO_API_KEY and ANTHROPIC_API_KEY
python3 -m lib.find_roles --hours-old 168 --location both
```

Draft-only by default. Nothing sends.
