"""Stage 4 Strategist - one Sonnet call: SignalCard v2 + proof bank -> validated OutreachPlan.
Picks ONE candidate signal by role-fit (chosen_signal), then the one proof; JSON parsed tolerantly
then validated so a bad plan fails fast."""
import json

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5"
_JSON_ONLY = ('Respond with ONLY a JSON object: {"chosen_signal": <int>, "problem_frame": "...", '
              '"chosen_proof": <int>, "chosen_artifact": "...", "bridge_line": "..."} - no fences.')


def _extract_json(text):
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j == -1:
        raise ValueError(f"No JSON object in Strategist output: {text[:120]!r}")
    return json.loads(text[i:j + 1])


def _int_in_range(x, n):
    return type(x) is int and 0 <= x < n


def strategize(strategy_doc, card_prompt, bank_prompt, artifact_names, n_bullets, n_signals,
               client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=2000, thinking={"type": "adaptive"},
        system=[{"type": "text", "text": strategy_doc, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": _JSON_ONLY}],
        messages=[{"role": "user",
                   "content": f"SIGNALCARD:\n{card_prompt}\n\nMY PROOF BANK:\n{bank_prompt}"}],
    )
    text = next(b.text for b in resp.content if b.type == "text")
    plan = _extract_json(text)

    cs = plan.get("chosen_signal")
    # -1 is the "no candidate signals -> frame from ROLE MANDATE" sentinel, valid ONLY when the card
    # carries zero signals. Allowing it generally would let card.signals[-1] silently mis-pick.
    if not (_int_in_range(cs, n_signals) or (n_signals == 0 and type(cs) is int and cs == -1)):
        raise ValueError(f"chosen_signal out of range: {cs!r}")
    if not _int_in_range(plan.get("chosen_proof"), n_bullets):
        raise ValueError(f"chosen_proof out of range: {plan.get('chosen_proof')!r}")
    if plan.get("chosen_artifact") not in artifact_names:
        raise ValueError(f"chosen_artifact not in bank: {plan.get('chosen_artifact')!r}")
    for k in ("problem_frame", "bridge_line"):
        if not str(plan.get(k) or "").strip():
            raise ValueError(f"Strategist returned empty {k}")
    return plan
