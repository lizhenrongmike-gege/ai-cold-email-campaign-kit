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
