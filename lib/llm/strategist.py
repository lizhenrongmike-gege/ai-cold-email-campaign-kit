"""Stage 4 Strategist — one Sonnet call: SignalCard + proof bank -> validated OutreachPlan.

Framing and proof-selection are merged (they are coupled). Output is prompt-instructed JSON, parsed
tolerantly (mirrors lib/llm/draft.py), then validated against the bank so a bad plan fails fast.
"""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5"
_JSON_ONLY = ('Respond with ONLY a JSON object: {"angle": "...", "problem_frame": "...", '
              '"chosen_proof": <int>, "chosen_artifact": "...", "bridge_line": "..."} — no fences.')
_ANGLES = {"product_pain", "growth_signal", "person"}


def _extract_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        raise ValueError(f"No JSON object in Strategist output: {text[:120]!r}")
    return json.loads(text[i:j + 1])


def strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets,
               person_available, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        thinking={"type": "adaptive"},
        system=[
            {"type": "text", "text": strategy_doc, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": _JSON_ONLY},
        ],
        messages=[{"role": "user", "content": f"SIGNALCARD:\n{card_prompt}\n\nMY PROOF BANK:\n{bank_prompt}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    plan = _extract_json(text)

    angle = plan.get("angle")
    if angle not in _ANGLES:
        raise ValueError(f"Strategist returned invalid angle: {angle!r}")
    if angle == "person" and not person_available:
        raise ValueError("Strategist chose 'person' angle with no person signal available")
    if not isinstance(plan.get("chosen_proof"), int) or not (0 <= plan["chosen_proof"] < n_bullets):
        raise ValueError(f"chosen_proof out of range: {plan.get('chosen_proof')!r}")
    if plan.get("chosen_artifact") not in artifact_names:
        raise ValueError(f"chosen_artifact not in bank: {plan.get('chosen_artifact')!r}")
    for k in ("problem_frame", "bridge_line"):
        if not str(plan.get(k, "")).strip():
            raise ValueError(f"Strategist returned empty {k}")
    return plan
