import pytest
from lib.llm import strategist as S


def _client(json_text):
    class _B:
        type = "text"; text = json_text
    class _R:
        content = [_B()]
    class _C:
        class _M:
            def create(self, **k): return _R()
        @property
        def messages(self): return _C._M()
    return _C()


GOOD = ('{"chosen_signal": 1, "problem_frame": "signal -> pain -> usually",'
        ' "chosen_proof": 0, "chosen_artifact": "AgentTriage", "bridge_line": "maps"}')


def test_valid_plan_parses():
    plan = S.strategize("DOC", "CARD", "BANK", ["AgentTriage"], n_bullets=1, n_signals=3,
                        client=_client(GOOD))
    assert plan["chosen_signal"] == 1 and plan["chosen_proof"] == 0


def test_chosen_signal_out_of_range_rejected():
    bad = GOOD.replace('"chosen_signal": 1', '"chosen_signal": 9')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))


def test_chosen_signal_bool_rejected():
    bad = GOOD.replace('"chosen_signal": 1', '"chosen_signal": true')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))


def test_empty_problem_frame_rejected():
    bad = GOOD.replace('"signal -> pain -> usually"', 'null')
    with pytest.raises(ValueError):
        S.strategize("D", "C", "B", ["AgentTriage"], 1, 3, client=_client(bad))
