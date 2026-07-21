"""Cheap Haiku normalization. distill_jd_mandate: full JD -> one-line 'what this hire owns'."""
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
