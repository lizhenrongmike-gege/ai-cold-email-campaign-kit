def test_strategy_doc_encodes_the_rules():
    text = open("4-strategy.md").read().lower()
    for needle in [
        "chosen_signal",                              # v2 output field (replaces the angle enum)
        "role mandate",                                # judge signals by fit to the ROLE MANDATE
        "candidate signal",                            # flat signal list, not the old 3-angle framing
        "role-fit",                                    # signals are judged purely on role-fit
        "hedged",                                      # hedged consequence rule
        "never fabricate",                             # accuracy-over-reach
        "never exceed the ceilings",                   # ceilings rule
        "chosen_proof", "chosen_artifact",              # output schema
        "problem_frame", "bridge_line",
    ]:
        assert needle in text, f"strategy doc missing rule: {needle}"


def test_strategy_doc_drops_the_old_angle_enum():
    text = open("4-strategy.md").read().lower()
    for stale in ["product_pain", "growth_signal"]:
        assert stale not in text, f"strategy doc still references retired angle: {stale}"
