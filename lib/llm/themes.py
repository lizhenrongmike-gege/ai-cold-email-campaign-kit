"""Role themes: a fixed per-track backbone (approach c) sharpened with up to 2 JD-specific themes."""
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-haiku-4-5"
BACKBONE = {
    "gtm_eng": ["outbound scaling", "lead routing", "lifecycle/activation",
                "funnel instrumentation", "GTM tool integration"],
    "ai_eng": ["agent reliability", "evals", "model/inference optimization",
               "production LLM systems", "data/extraction pipelines"],
}
_SYSTEM = ("Given a role and its one-line mandate, name AT MOST 2 extra problem themes this specific "
           "role solves that a generic list would miss. Output a comma-separated list, lowercase, no "
           "preamble. If nothing to add, output nothing.")


def derive_themes(record, jd_mandate, client=None, _offline=False):
    base = list(BACKBONE.get(record.track, []))
    if _offline or not jd_mandate.strip():
        return base
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=120,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": f"ROLE: {record.role_title} ({record.track})\nMANDATE: {jd_mandate}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    extra = [t.strip() for t in text.split(",") if t.strip()]
    out = base + [t for t in extra if t not in base]
    return out[:len(base) + 2]
