import json
import pytest
from lib.llm.strategist import strategize


def _client_returning(plan):
    payload = json.dumps(plan)

    class _Block:
        type = "text"
        text = payload

    class _Resp:
        content = [_Block()]

    class _C:
        def __init__(self):
            self.calls = []

        class _M:
            def __init__(self, o):
                self.o = o

            def create(self, **kw):
                self.o.calls.append(kw)
                return _Resp()

        @property
        def messages(self):
            return _C._M(self)

    return _C()


GOOD = {"angle": "product_pain", "problem_frame": "signal -> pain -> usually costs...",
        "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "that maps to X"}


def test_strategize_parses_and_validates():
    c = _client_returning(GOOD)
    plan = strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, True, client=c)
    assert plan["angle"] == "product_pain"
    assert plan["chosen_artifact"] == "AgentTriage"
    assert c.calls[0]["model"] == "claude-sonnet-5"
    assert c.calls[0]["system"][0]["text"] == "STRAT"
    assert c.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_strategize_rejects_unknown_artifact():
    c = _client_returning({**GOOD, "chosen_artifact": "Nope"})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, True, client=c)


def test_strategize_rejects_person_angle_when_no_person_signal():
    c = _client_returning({**GOOD, "angle": "person"})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, False, client=c)


def test_strategize_rejects_bool_chosen_proof():
    # bool is a subclass of int in Python; True must not be accepted as index 1.
    c = _client_returning({**GOOD, "chosen_proof": True})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 2, True, client=c)


def test_strategize_rejects_null_problem_frame():
    # JSON null parses back to None; None must be treated as empty, not as a truthy string.
    c = _client_returning({**GOOD, "problem_frame": None})
    with pytest.raises(ValueError):
        strategize("STRAT", "CARD", "BANK", ["AgentTriage"], 1, True, client=c)
