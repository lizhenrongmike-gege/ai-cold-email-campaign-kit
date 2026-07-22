"""Cheap Haiku normalization. distill_jd_mandate: full JD -> one-line 'what this hire owns'."""
import json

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


_EXTRACT_SYSTEM = (
    "From the search hits, extract ONLY genuinely-supported fields for a cold email. Return JSON: "
    '{"why_now": "", "product_friction": "", "person_recent_signal": "", "person_built": "", '
    '"sources": {}}. Field meanings: '
    "person_recent_signal = the founder's OWN recent public words/opinion/post (their voice, ~1 line); "
    "person_built = what this person personally built or shipped before (their track record); "
    "why_now = a company-level trigger (funding, launch, hiring surge); "
    "product_friction = a concrete friction in their product or stack. "
    "Leave a field empty unless a hit clearly supports it — NEVER fabricate or infer beyond the hit. "
    "Put the supporting URL in sources keyed by field name.")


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
    if i == -1 or j == -1:
        return {}
    try:
        return json.loads(text[i:j + 1])
    except json.JSONDecodeError:
        return {}
