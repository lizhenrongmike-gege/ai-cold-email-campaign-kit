import json
from pathlib import Path
from lib.draft import run_draft
from lib.enrich.signalcard import SignalCard


def _fake_card(record):
    return SignalCard(company=record.company, role_title=record.role_title, track=record.track,
                      contact_name="Dana Lee", contact_title=record.person_title,
                      is_founder=record.is_founder, jd_mandate="owns the eval platform",
                      themes=["evals"], signals=[])


def _fake_strategize(strategy, card_prompt, bank, names, n_bullets, n_signals):
    assert "AgentTriage" in bank            # the real bank reached the Strategist
    return {"chosen_signal": 0, "problem_frame": "signal -> pain -> usually costs",
            "chosen_proof": 0, "chosen_artifact": names[0], "bridge_line": "maps to X"}


def _fake_generate(framework, brief):
    assert "Founding Engineer @ Acme AI" in brief
    return {"subject": "Agent-eval engineer interested in Founding Engineer @ Acme AI",
            "body": "Hi Dana, quick note about your agent eval platform."}


def test_run_draft_enrich_strategize_write(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card,
        strategize_fn=_fake_strategize,
        generate=_fake_generate,
    )
    assert len(paths) == 1
    assert "Founding Engineer @ Acme AI" in paths[0]["path"].read_text()
    plan_file = tmp_path / "ai_eng" / "plans" / "acme-ai.json"
    assert plan_file.exists()
    assert json.loads(plan_file.read_text())["problem_frame"] == "signal -> pain -> usually costs"


def test_run_draft_pushes_gmail_when_push_given(tmp_path):
    pushed = []
    run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        strategy_path="4-strategy.md",
        out_dir=tmp_path,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
        push=lambda subject, body, to: pushed.append((subject, to)),
    )
    assert pushed and pushed[0][1] == "dana@acme.example"


def test_run_draft_gmail_mode_delivers_and_writes_no_files(tmp_path):
    # DEFAULT sink: push given + write_local=False -> a Gmail draft per note, ZERO local files.
    pushed = []

    def strat(strategy, card_prompt, bank, names, n_bullets, n_signals):
        return {"chosen_signal": 0, "problem_frame": "p", "chosen_proof": 0,
                "chosen_artifact": names[0], "bridge_line": "b"}

    results = run_draft("tests/fixtures/worklist_sample.csv",
                        "tests/fixtures/career_profile_sample.yaml",
                        "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                        build_card=_fake_card, strategize_fn=strat, generate=_fake_generate,
                        push=lambda subject, body, to: pushed.append(to), write_local=False)
    assert pushed == ["dana@acme.example"]                        # delivered as a Gmail draft
    assert len(results) == 1 and results[0]["gmail"] is True and results[0]["path"] is None
    assert not (Path(tmp_path) / "ai_eng").exists()               # no per-run note/plan/card folders


def test_run_draft_respects_cap(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md", strategy_path="4-strategy.md",
        out_dir=tmp_path, cap=0,
        build_card=_fake_card, strategize_fn=_fake_strategize, generate=_fake_generate,
    )
    assert paths == []


def test_run_draft_v2_passes_n_signals_and_card_to_brief(tmp_path):
    seen = {}
    def fake_card(r):
        from lib.enrich.signalcard import Signal, SignalCard
        return SignalCard(company=r.company, role_title=r.role_title, track=r.track,
                          contact_name="Dana Lee", contact_title="Founder", is_founder="yes",
                          jd_mandate="own evals", themes=["evals"],
                          signals=[Signal(source_type="web", theme="funding/scale",
                                          signal="raised seed", implication="scaling")])
    def fake_strat(strategy, card_prompt, bank, names, n_bullets, n_signals):
        seen["n_signals"] = n_signals
        return {"chosen_signal": 0, "problem_frame": "x -> y", "chosen_proof": 0,
                "chosen_artifact": names[0], "bridge_line": "b"}
    def fake_gen(framework, brief):
        seen["brief"] = brief
        return {"subject": "S", "body": "B"}
    from lib.draft import run_draft
    paths = run_draft("tests/fixtures/worklist_sample.csv",
                      "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                      build_card=fake_card, strategize_fn=fake_strat, generate=fake_gen)
    assert seen["n_signals"] == 1
    assert "SIGN OFF AS" in seen["brief"]
    assert paths


def test_run_draft_bare_contact_degrades_not_crashes(tmp_path):
    # zero candidate signals -> Strategist returns chosen_signal=-1 -> a draft is STILL written
    def bare_card(r):
        return SignalCard(company=r.company, role_title=r.role_title, track=r.track,
                          contact_name="Dana Lee", contact_title=r.person_title,
                          is_founder=r.is_founder, jd_mandate="owns the eval platform",
                          themes=["evals"], signals=[])

    def strat_minus_one(strategy, card_prompt, bank, names, n_bullets, n_signals):
        assert n_signals == 0
        return {"chosen_signal": -1, "problem_frame": "mandate pain", "chosen_proof": 0,
                "chosen_artifact": names[0], "bridge_line": "maps"}

    paths = run_draft("tests/fixtures/worklist_sample.csv",
                      "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                      build_card=bare_card, strategize_fn=strat_minus_one, generate=_fake_generate)
    assert len(paths) == 1                       # degraded draft written, no crash


def test_run_draft_isolates_failing_contact(tmp_path):
    # two contacts; build_card raises for the first -> the second still drafts, batch not sunk
    import csv
    from lib.draft import WORKLIST_COLUMNS
    wl = tmp_path / "wl.csv"
    with open(wl, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=WORKLIST_COLUMNS)
        w.writeheader()
        base = {c: "" for c in WORKLIST_COLUMNS}
        w.writerow({**base, "company": "BadCo", "role_title": "Eng", "track": "ai_eng", "first_name": "X"})
        w.writerow({**base, "company": "GoodCo", "role_title": "Eng", "track": "ai_eng", "first_name": "Y"})

    def flaky_card(r):
        if r.company == "BadCo":
            raise RuntimeError("boom")
        return SignalCard(company=r.company, role_title=r.role_title, track=r.track,
                          contact_name="Y", contact_title="", is_founder="", jd_mandate="m",
                          themes=[], signals=[])

    def strat(strategy, card_prompt, bank, names, n_bullets, n_signals):
        return {"chosen_signal": -1 if n_signals == 0 else 0, "problem_frame": "p",
                "chosen_proof": 0, "chosen_artifact": names[0], "bridge_line": "b"}

    paths = run_draft(str(wl), "tests/fixtures/career_profile_sample.yaml",
                      "4-note-framework.md", "4-strategy.md", str(tmp_path),
                      build_card=flaky_card, strategize_fn=strat,
                      generate=lambda framework, brief: {"subject": "S", "body": "B"})
    assert len(paths) == 1                       # BadCo skipped, GoodCo survived


def test_run_draft_default_gather_resolves_by_config(tmp_path, monkeypatch):
    import lib.draft as D
    # no APIFY_API_TOKEN (autouse guard scrubs it) -> default gather is the curated fallback
    from lib.enrich.signalcard import fallback_signals as fb
    captured = {}
    real_build = D.build_signalcard if hasattr(D, "build_signalcard") else None
    # spy on which gather_signals run_draft wires by faking build_signalcard
    import lib.enrich.signalcard as SC
    def spy_build(record, *, distill, derive_themes, gather_signals):
        captured["gather"] = gather_signals
        return SC.SignalCard(company=record.company, role_title=record.role_title,
                             track=record.track, contact_name="D", contact_title="", is_founder="",
                             jd_mandate="m", themes=[], signals=[])
    monkeypatch.setattr("lib.enrich.signalcard.build_signalcard", spy_build)
    def strat(s, c, b, n, nb, ns): return {"chosen_signal": -1, "problem_frame": "p",
                                            "chosen_proof": 0, "chosen_artifact": "AgentTriage",
                                            "bridge_line": "b"}
    D.run_draft("tests/fixtures/worklist_sample.csv", "tests/fixtures/career_profile_sample.yaml",
                "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1,
                strategize_fn=strat, generate=lambda f, br: {"subject": "S", "body": "B"})
    assert captured["gather"] is fb          # fallback chosen when APIFY token absent


def test_run_draft_batch_prewarms_scrape_when_apify_set(tmp_path, monkeypatch):
    # with APIFY configured, run_draft pre-warms the post cache via ONE batch run per kind
    # (person/company) instead of scraping per contact.
    monkeypatch.setenv("APIFY_API_TOKEN", "t")
    import lib.enrich.scrape as SC
    seen = []
    monkeypatch.setattr(SC, "batch_scrape",
                        lambda handles, kind, **kw: seen.append((kind, kw.get("cache_dir"))) or {})
    monkeypatch.setattr(SC, "scrape_linkedin_posts", lambda *a, **k: [])
    monkeypatch.setattr("lib.llm.normalize.distill_jd_mandate", lambda jd: "m")
    monkeypatch.setattr("lib.llm.themes.derive_themes", lambda rec, m: ["t"])
    monkeypatch.setattr("lib.search.web_posts", lambda c, t, **k: [])
    monkeypatch.setattr("lib.llm.strategist.strategize",
                        lambda *a, **k: {"chosen_signal": -1, "problem_frame": "p", "chosen_proof": 0,
                                         "chosen_artifact": "AgentTriage", "bridge_line": "b"})
    monkeypatch.setattr("lib.llm.draft.generate_note", lambda f, b: {"subject": "S", "body": "B"})
    run_draft("tests/fixtures/worklist_sample.csv", "tests/fixtures/career_profile_sample.yaml",
              "4-note-framework.md", "4-strategy.md", str(tmp_path), cap=1)
    assert any(kind == "company" for kind, _ in seen)          # company batch pre-warm ran
    assert seen and all("_postcache" in (cd or "") for _, cd in seen)   # cache under out_dir
