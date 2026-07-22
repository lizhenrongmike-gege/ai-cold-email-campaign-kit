"""Stage 4 draft generation — a single Claude Opus 4.8 call.

System = frozen note framework (prompt-cached) + a JSON-only reinforcement. User = per-contact
brief. Output = {subject, body} parsed from the model's JSON. Draft text only; no sending anywhere.

We parse prompt-instructed JSON rather than the SDK's `output_config` structured-output param, so the
call works regardless of the installed anthropic SDK version. Robust parsing tolerates code fences.
"""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5"
_JSON_ONLY = 'Respond with ONLY a JSON object: {"subject": "...", "body": "..."} — no code fences, no commentary.'


def _extract_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        raise ValueError(f"No JSON object in model output: {text[:120]!r}")
    return json.loads(text[i:j + 1])


def generate_note(framework, brief, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    resp = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        thinking={"type": "adaptive"},
        system=[
            {"type": "text", "text": framework, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": _JSON_ONLY},
        ],
        messages=[{"role": "user", "content": brief}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    data = _extract_json(text)
    return {"subject": data["subject"], "body": data["body"]}
