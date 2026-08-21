import csv
import time

from lib import layer2
from lib.layer2 import chunk, reconcile, run, _run_bounded


def test_codex_chunk_retries_once_then_succeeds(tmp_path, monkeypatch):
    """A stalled chunk (group-killed, no output) is retried once; the retry's keepers are used."""
    out = str(tmp_path / "roles.csv")
    calls = []

    def fake_run_bounded(cmd, input_text, timeout, stderr_path=None):
        calls.append(1)
        if len(calls) == 1:
            return False                              # first attempt stalls -> killed, no output
        with open(out, "w") as f:                     # retry succeeds
            f.write("fit_label,track,company,role_title,location,apply_url,why\n"
                    "strong,ai_eng,A,Eng,SF,http://x,ok\n")
        return True

    monkeypatch.setattr(layer2, "_run_bounded", fake_run_bounded)
    got = layer2._codex_judge_chunk("chunk.csv", out, "m", "medium", "p")
    assert len(calls) == 2                            # retried exactly once
    assert [r["company"] for r in got] == ["A"]


def test_codex_chunk_skips_after_exhausting_retries(tmp_path, monkeypatch):
    """If every attempt stalls, the chunk is skipped (empty) so the run continues — no hang."""
    out = str(tmp_path / "roles.csv")
    monkeypatch.setattr(layer2, "_run_bounded", lambda *a, **k: False)     # always stalls
    assert layer2._codex_judge_chunk("chunk.csv", out, "m", "medium", "p") == []


def test_codex_chunk_does_not_retry_a_clean_zero_keeper_run(tmp_path, monkeypatch):
    """A clean exit that keeps nothing is a legitimate 0-keeper chunk — must NOT be retried."""
    out = str(tmp_path / "roles.csv")
    calls = []
    monkeypatch.setattr(layer2, "_run_bounded",
                        lambda *a, **k: calls.append(1) or True)           # clean exit, writes nothing
    assert layer2._codex_judge_chunk("chunk.csv", out, "m", "medium", "p") == []
    assert len(calls) == 1                            # did not retry


def test_run_bounded_returns_true_on_clean_exit():
    assert _run_bounded(["bash", "-c", "cat >/dev/null"], "hello", timeout=10) is True


def test_run_bounded_group_kills_a_pipe_holding_grandchild_on_timeout():
    """Regression for the daily-run hang: a process that spawns a backgrounded grandchild (like
    `codex exec`) must be bounded — the whole group is killed, not left to hang past the deadline."""
    start = time.time()
    ok = _run_bounded(["bash", "-c", "sleep 30 & wait"], "", timeout=1)
    elapsed = time.time() - start
    assert ok is False                 # reported as killed-for-timeout
    assert elapsed < 10                # bounded promptly, not the full 30s the grandchild would sleep


def test_chunk():
    assert chunk(list(range(10)), 4) == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9]]


def _inp(company, title, url, **extra):
    return {"company": company, "title": title, "signal_url": url, **extra}


def test_reconcile_takes_full_input_row_not_llm_fields():
    inp = [_inp("NinjaTech AI", "Applied AI Engineer", "https://real/1",
                people="Jane Recruiter", layer1_label="early_career", description="JD text")]
    keepers = [{"company": "NinjaTech AI", "role_title": "Applied AI Engineer",
                "apply_url": "https://www.linkedin.com/jobs/view/HALLUCINATED-999",
                "fit_label": "strong", "track": "ai_eng", "why": "no YOE floor"}]
    merged, dropped = reconcile(keepers, inp)
    assert dropped == 0
    m = merged[0]
    assert m["signal_url"] == "https://real/1"                # real URL from input, not the LLM's
    assert m["people"] == "Jane Recruiter" and m["layer1_label"] == "early_career"   # full schema carried
    assert m["fit_label"] == "strong" and m["why"] == "no YOE floor"                  # judgment merged in


def test_reconcile_drops_fully_unmatched():
    inp = [_inp("Acme", "AI Engineer", "https://real/1")]
    keepers = [{"company": "Ghost Corp", "role_title": "Made Up Role", "apply_url": "https://x", "fit_label": "strong"}]
    merged, dropped = reconcile(keepers, inp)
    assert merged == [] and dropped == 1                       # no matching input row -> dropped


def test_reconcile_fuzzy_title_match():
    inp = [_inp("Dex", "Forward Deployed Engineer", "https://real/dex")]
    keepers = [{"company": "Dex", "role_title": "Forward Deployed Engineer (up to $220k)",
                "apply_url": "https://wrong", "fit_label": "edge"}]
    merged, dropped = reconcile(keepers, inp)
    assert dropped == 0 and merged[0]["signal_url"] == "https://real/dex"


def test_run_end_to_end_with_injected_judge(tmp_path):
    # candidates file
    cand = tmp_path / "candidates.csv"
    with open(cand, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["company", "title", "signal_url", "description"])
        w.writeheader()
        w.writerow({"company": "Acme", "title": "AI Engineer", "signal_url": "https://real/a", "description": "x"})
        w.writerow({"company": "Beta", "title": "Growth Engineer", "signal_url": "https://real/b", "description": "y"})

    def fake_judge(chunk_path, out_path, model, effort, prompt_text):
        # simulate codex keeping one row but hallucinating its url
        return [{"fit_label": "strong", "track": "ai_eng", "company": "Acme", "role_title": "AI Engineer",
                 "location": "SF", "apply_url": "https://LLM-MADE-UP", "why": "no YOE floor"}]

    out = run(str(cand), prompt_path=str(cand), chunk_size=2, judge=fake_judge)  # 1 chunk
    from lib.exporters import read_rows
    assert out.suffix == ".xlsx" and out.exists()             # XLSX-only output
    rows = read_rows(out)
    assert len(rows) == 1
    assert rows[0]["signal_url"] == "https://real/a"          # real url from input (not the LLM's)
    assert rows[0]["fit_label"] == "strong" and rows[0]["description"] == "x"   # judgment + full schema
    assert not (tmp_path / "_l2tmp").exists()                 # temp cleaned up
