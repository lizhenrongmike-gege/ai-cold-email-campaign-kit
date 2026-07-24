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
        src = sig.cite_url or f"({sig.source_type})"
        lines.append(f"CITE the observation honestly - source: {src}  quote: {cite}")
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


def run_draft(worklist_path, profile_path, framework_path, strategy_path, out_dir, cap=10, *,
              build_card=None, strategize_fn=None, generate=None, push=None):
    """Enrich -> strategize -> write. Draft-only, capped. Every boundary is injectable for tests."""
    from lib.profile import load_profile
    from lib.draft_client import write_note
    if build_card is None:
        import os
        from lib.enrich.signalcard import build_signalcard, fallback_signals
        # Check the env var before importing lib.llm.normalize/themes: both call load_dotenv() at
        # import time, which (on first import) repopulates os.environ from .env and would silently
        # undo a test's monkeypatch.delenv("APIFY_API_TOKEN") if read afterward.
        if os.environ.get("APIFY_API_TOKEN"):
            from lib.enrich.gather import gather_signals as gather
        else:
            gather = fallback_signals
        from lib.llm.normalize import distill_jd_mandate
        from lib.llm.themes import derive_themes
        build_card = lambda r: build_signalcard(
            r, distill=distill_jd_mandate, derive_themes=derive_themes, gather_signals=gather)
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
        try:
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
        except Exception as e:        # per-contact isolation: one failure must not sink the batch
            print(f"[4] SKIP {r.company}: {type(e).__name__}: {e}")
            continue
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
