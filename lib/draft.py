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


def build_brief(record, profile):
    r = record
    hook = r.recent_hook.strip() or r.what_they_build.strip()
    hook_src = f" [source: {r.hook_source_url}]" if r.hook_source_url else ""
    founder = "yes" if r.is_founder.strip().lower() in ("y", "yes", "true") else "no"
    funding = f", funding {r.latest_funding}" if r.latest_funding else ""
    raised = f" ({r.last_raised_at})" if r.last_raised_at else ""
    lines = [
        f"TRACK: {r.track}",
        f"ROLE: {r.role_title} @ {r.company}",
        f"PERSON: {r.first_name} {r.last_name} ({r.person_title}); founder={founder}",
        f"COMPANY — what they build: {r.what_they_build}",
        f"COMPANY — stage: team {r.team_size}, batch {r.batch}{funding}{raised}",
        f"COMPANY — recent hook: {hook}{hook_src}",
        f"MY SUMMARY ({r.track}): {profile.summary(r.track)}",
        "MY PROOF POINTS (ground every claim in these; never exceed):",
    ]
    for b in profile.bullets(r.track):
        metric = f" ({b.metric})" if b.metric else ""
        methods = f" [methods: {', '.join(b.methods)}]" if b.methods else ""
        lines.append(f"  - {b.claim}{metric}{methods}")
    arts = profile.artifacts(r.track)
    if not arts:
        raise ValueError(f"No artifacts in career_profile.yaml for track '{r.track}'")
    lines.append("MY ARTIFACTS (link exactly ONE — the one that best supports the proof you lead with):")
    for a in arts:
        lines.append(f"  - {a.name} — {a.one_line} — {a.outcome} — {a.url}")
    lines.append("CEILINGS (never exceed):")
    for c in profile.ceilings:
        lines.append(f"  - {c}")
    return "\n".join(lines)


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
        brief = build_brief(r, profile)
        note = generate(framework, brief)
        path = write_note(
            out_dir, r.track, r.company, note["subject"], note["body"],
            {"to": r.email, "email_confidence": r.email_status,
             "role": f"{r.role_title} @ {r.company}"},
        )
        out_paths.append(path)
    return out_paths


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(
        description="Stage 4 DRAFT: worklist -> outputs/<track>/notes/*.md (draft-only)"
    )
    ap.add_argument("--worklist", required=True, help="CSV of contacts (contacts.csv contract)")
    ap.add_argument("--profile", default="career_profile.yaml")
    ap.add_argument("--framework", default="4-note-framework.md")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "outputs"))
    ap.add_argument("--cap", type=int, default=25)
    args = ap.parse_args()
    paths = run_draft(args.worklist, args.profile, args.framework, args.out_dir, cap=args.cap)
    print(f"[4] DRAFT: wrote {len(paths)} draft note(s) -> {args.out_dir}/<track>/notes/ [DRAFT ONLY]")
