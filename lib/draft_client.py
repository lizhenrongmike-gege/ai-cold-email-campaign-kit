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
