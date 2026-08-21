"""Stage 4 draft engine — deterministic brief assembly.

The contact contract (ContactRecord / worklist columns) equals the Stage-3 `contacts.csv` output,
with field names aligned to the Apollo people export. The LLM writing call lives in
lib/llm/draft.py; the draft-only writer in lib/draft_client.py.

The brief lists all of a track's artifacts and lets the model link the one that best supports the
proof it leads with, so the link and the proof always describe the same project.
"""
import csv
from dataclasses import dataclass, fields

WORKLIST_COLUMNS = [
    # from the signal
    "company", "domain", "role_title", "apply_url", "track", "fit_label", "dedupe_key",
    # company context (Apify; funding from Apollo)
    "what_they_build", "team_size", "batch", "recent_hook", "hook_source_url",
    "latest_funding", "last_raised_at", "jd_text",
    # person (Apollo reveal)
    "first_name", "last_name", "person_title", "is_founder", "email", "email_status",
    "email_catchall", "person_linkedin", "apollo_contact_id",
]


@dataclass
class ContactRecord:
    company: str = ""
    domain: str = ""
    role_title: str = ""
    apply_url: str = ""
    track: str = ""
    fit_label: str = ""
    dedupe_key: str = ""
    what_they_build: str = ""
    team_size: str = ""
    batch: str = ""
    recent_hook: str = ""
    hook_source_url: str = ""
    latest_funding: str = ""
    last_raised_at: str = ""
    jd_text: str = ""
    first_name: str = ""
    last_name: str = ""
    person_title: str = ""
    is_founder: str = ""
    email: str = ""
    email_status: str = ""
    email_catchall: str = ""
    person_linkedin: str = ""
    apollo_contact_id: str = ""


def load_worklist(path):
    names = {f.name for f in fields(ContactRecord)}
    with open(path, newline="") as f:
        return [ContactRecord(**{k: (row.get(k) or "") for k in names}) for row in csv.DictReader(f)]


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
        tail = f" — {a.url}" if (a.url or "").strip() else ""
        lines.append(f"  - {a.name} — {a.one_line} — {a.outcome}{tail}")
    lines.append("CEILINGS (never exceed):")
    for c in profile.ceilings:
        lines.append(f"  - {c}")
    return "\n".join(lines), [a.name for a in artifacts], len(bullets)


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
        attrib = {"person_post": "their OWN post — say \"your post\"",
                  "company_post": f"a {r.company} post — say \"{r.company}'s post\""}.get(
                      sig.source_type, "public news — attribute honestly, do not say \"your post\"")
        src = sig.cite_url or f"({sig.source_type})"
        lines.append(f"CITE — OPEN the email with THIS specific observation, attributed to {attrib}; "
                     f"source: {src}; quote/point: {cite}")
    lines += [
        f"IDENTITY + INTENT: an early-career {r.track} candidate; say you are interested in the "
        f"{r.role_title} opening.",
        f"BRIDGE: {plan['bridge_line']}",
        f"PROOF - state exactly this, do not exceed: {b.claim}{metric}",
    ]
    if (art.url or "").strip():
        lines.append(f"LINK (optional, never attach): {art.url}  [{art.name}]")
    else:
        lines.append(f"PROOF PROJECT (no link available): {art.name} - do not invent a URL")
    lines.append(f"SIGN OFF AS: {profile.name or r.first_name or 'me'}")
    lines.append("CEILINGS (never exceed):")
    lines += [f"  - {c}" for c in profile.ceilings]
    return "\n".join(lines)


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


def _persist_card(out_dir, track, company, card_prompt):
    """Observability: save the exact SignalCard the Strategist saw, next to its plan."""
    plans_dir = Path(out_dir) / track / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)
    path = plans_dir / f"{_slug(company)}.card.md"
    path.write_text(card_prompt)
    return path


def run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *,
              build_card=None, strategize_fn=None, generate=None, push=None, write_local=True):
    """Enrich -> strategize -> deliver. Draft-only, capped. Every boundary is injectable for tests.

    Delivery sinks:
      - `push` given  -> each note is created as a Gmail DRAFT (the default CLI sink).
      - `write_local` -> the note/plan/card are ALSO saved as files under out_dir (the --local
        offline/debug sink). Default True for the injectable API; the CLI sets it False in Gmail mode.
    out_dir always hosts the shared post-cache (out_dir/_postcache), whichever sink is used.
    Returns one result dict per delivered contact:
    {"company", "to", "subject", "path": Path|None, "gmail": bool}.
    """
    from lib.profile import load_profile
    from lib.draft_client import write_note
    records = load_worklist(worklist_path)[:cap]
    if build_card is None:
        import os
        from functools import partial
        from lib.enrich.signalcard import build_signalcard, fallback_signals
        # Capture the APIFY flag BEFORE importing normalize/themes: their load_dotenv() at import
        # time repopulates os.environ and would undo a test's monkeypatch.delenv (see B6).
        apify = bool(os.environ.get("APIFY_API_TOKEN"))
        from lib.llm.normalize import distill_jd_mandate
        from lib.llm.themes import derive_themes
        if apify:
            from lib.enrich.gather import gather_signals, _company_linkedin
            from lib.enrich import scrape as _scrape
            cache_dir = str(Path(out_dir) / "_postcache")
            # BATCH pre-scrape: ONE actor run for all person URLs + ONE for all company URLs (the
            # actor paces itself), instead of ~2 rapid runs per contact — which trips LinkedIn's
            # burst throttle at scale. Results are cached; the per-contact scrape reads that cache.
            person_urls = [r.person_linkedin for r in records if r.person_linkedin.strip()]
            company_urls = [u for u in (_company_linkedin(r) for r in records) if u]
            if person_urls:
                _scrape.batch_scrape(person_urls, "person", cache_dir=cache_dir)
            if company_urls:
                _scrape.batch_scrape(company_urls, "company", cache_dir=cache_dir)
            cached_scrape = partial(_scrape.scrape_linkedin_posts, cache_dir=cache_dir)
            gather = lambda rec, mand, th: gather_signals(rec, mand, th, scrape=cached_scrape)
        else:
            gather = fallback_signals
        build_card = lambda r: build_signalcard(
            r, distill=distill_jd_mandate, derive_themes=derive_themes, gather_signals=gather)
    if strategize_fn is None:
        from lib.llm.strategist import strategize as strategize_fn
    if generate is None:
        from lib.llm.draft import generate_note as generate

    profile = load_profile(profile_path)
    framework = open(framework_path).read()
    strategy = open(strategy_path).read()
    results = []
    for r in records:
        try:
            card = build_card(r)
            card_prompt = card.to_prompt()
            if write_local:
                _persist_card(out_dir, r.track, r.company, card_prompt)   # what the Strategist saw
            bank_text, artifact_names, n_bullets = render_bank(profile, r.track)
            plan = strategize_fn(strategy, card_prompt, bank_text, artifact_names, n_bullets,
                                 len(card.signals))
            if write_local:
                _persist_plan(out_dir, r.track, r.company, plan)
            brief = build_writer_brief(plan, r, profile, card)
            note = generate(framework, brief)
            path = None
            if write_local:
                path = write_note(
                    out_dir, r.track, r.company, note["subject"], note["body"],
                    {"to": r.email, "email_confidence": r.email_status,
                     "role": f"{r.role_title} @ {r.company}"},
                )
            if push is not None:
                push(note["subject"], note["body"], r.email)      # create the Gmail draft
            results.append({"company": r.company, "to": r.email, "subject": note["subject"],
                            "path": path, "gmail": push is not None})
        except Exception as e:        # per-contact isolation: one failure must not sink the batch
            print(f"[4] SKIP {r.company}: {type(e).__name__}: {e}")
            continue
    return results


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(
        description="Stage 4 DRAFT: worklist -> SignalCard -> Strategist -> Writer (draft-only). "
                    "Default sink: Gmail DRAFTS in lizhenrong1718@gmail.com. Use --local for files.")
    ap.add_argument("--worklist", required=True)
    ap.add_argument("--profile", default="career_profile.yaml")
    ap.add_argument("--framework", default="4-note-framework.md")
    ap.add_argument("--strategy", default="4-strategy.md")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "outputs"))
    ap.add_argument("--cap", type=int, default=10)
    ap.add_argument("--local", action="store_true",
                    help="write note/plan/card FILES under --out-dir instead of creating Gmail "
                         "drafts (offline / debug sink)")
    args = ap.parse_args()

    push, write_local = None, args.local
    if not args.local:
        # DEFAULT sink = Gmail drafts. Build the drafter ONCE up front so a missing one-time OAuth
        # setup fails fast HERE — before any per-contact LLM calls are spent — and the single Gmail
        # service is then reused for every note.
        from lib.draft_client import push_gmail_draft
        try:
            from lib.gmail_auth import gmail_drafter
            drafter = gmail_drafter()
        except Exception as e:
            print("[4] Gmail drafting is not set up yet — nothing was drafted.\n"
                  f"    cause: {type(e).__name__}: {e}\n"
                  "    One-time setup (draft-only — this path never sends):\n"
                  "      1) Create a Google Cloud OAuth client (type: Desktop app); download its JSON.\n"
                  "      2) In .env set  GMAIL_OAUTH_CLIENT=<that.json>  and  GMAIL_TOKEN_PATH=<token.json dest>\n"
                  "      3) Run:  python -m lib.gmail_auth   (authorize as lizhenrong1718@gmail.com)\n"
                  "    …or re-run this stage with --local to write files instead of Gmail drafts.")
            raise SystemExit(1)
        push = lambda subject, body, to: push_gmail_draft(subject, body, to, drafter=drafter)

    results = run_draft(args.worklist, args.profile, args.framework, args.strategy, args.out_dir,
                        cap=args.cap, push=push, write_local=write_local)
    if write_local:
        print(f"[4] DRAFT: wrote {len(results)} note file(s) -> {args.out_dir}/<track>/ [DRAFT ONLY]")
    else:
        print(f"[4] DRAFT: created {len(results)} Gmail draft(s) in lizhenrong1718@gmail.com — "
              "review & send them one by one [DRAFT ONLY]")
        for x in results:
            print(f"      • {x['subject']}  →  {x['to']}  ({x['company']})")
