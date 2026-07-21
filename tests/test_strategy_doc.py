def test_strategy_doc_encodes_the_rules():
    text = open("4-strategy.md").read().lower()
    for needle in [
        "product_pain", "growth_signal", "person",   # the three angles
        "hedged",                                     # hedged consequence rule
        "never fabricate",                            # accuracy-over-reach
        "chosen_proof", "chosen_artifact",            # output schema
        "problem_frame",
    ]:
        assert needle in text, f"strategy doc missing rule: {needle}"
