"""Stage-3 contact router (cheap Haiku). Reads a JD and emits Apollo SEARCH PARAMETERS — which
function/titles/seniority to target. It never calls Apollo and never scrapes; the deterministic
client (lib/apollo_client) plugs its output into the people-search filters. Low confidence -> the
caller falls back to the track's deterministic function default (or skips)."""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5"
_DEFAULT = {"target_function": "", "target_titles": [], "seniority_hint": "", "confidence": "low"}

_SYSTEM = (
    "You are routing a cold job-application email to the RIGHT person at a startup. Given a role and "
    "its JD, decide who should receive it. Return ONLY JSON: "
    '{"target_function": "engineering|growth|marketing|sales|product|founder", '
    '"target_titles": ["exact title the JD names as the reporting line, if any"], '
    '"seniority_hint": "founder|head_vp|manager", "confidence": "high|low"}. '
    "target_titles is [] unless the JD explicitly names who the hire reports to / works under. "
    "Use confidence=low if the role's function is ambiguous. No prose, JSON only.")


def route_contact(role_title, track, jd_text, department="", client=None):
    if not (jd_text or "").strip():
        return dict(_DEFAULT)
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    user = f"ROLE: {role_title}\nTRACK: {track}\nDEPARTMENT: {department}\n\nJD:\n{jd_text}"
    resp = client.messages.create(
        model=MODEL, max_tokens=300,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        return dict(_DEFAULT)
    try:
        data = json.loads(text[i:j + 1])
    except json.JSONDecodeError:
        return dict(_DEFAULT)
    out = dict(_DEFAULT)
    out.update({k: data[k] for k in _DEFAULT if k in data})
    if not isinstance(out["target_titles"], list):
        out["target_titles"] = []
    return out
