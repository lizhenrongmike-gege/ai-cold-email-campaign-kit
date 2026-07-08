"""Stage 4 draft generation — a single Claude Opus 4.8 call.

System prompt = the frozen note framework (prompt-cached). User turn = the per-contact brief
(volatile). Output = {subject, body} via structured output. Draft text only; sending never happens
here or anywhere in this pipeline.
"""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-opus-4-8"
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["subject", "body"],
    "additionalProperties": False,
}


def generate_note(framework, brief, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        thinking={"type": "adaptive"},
        system=[{"type": "text", "text": framework, "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        messages=[{"role": "user", "content": brief}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    data = json.loads(text)
    return {"subject": data["subject"], "body": data["body"]}
