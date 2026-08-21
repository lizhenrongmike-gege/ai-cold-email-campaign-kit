from lib import yc_jd
from lib.exporters import write_xlsx, read_rows

# columns a candidates row needs for Layer-1b re-screen (from_row reads these; extras default "")
_L1B_COLS = ["source", "signal_type", "company", "title", "description", "raw_notes",
             "date_posted", "layer1_action", "layer1_label"]


def _cand(company, title, description, action=""):
    return {"source": "yc_waas", "signal_type": "job_posting", "company": company,
            "title": title, "description": description, "raw_notes": "",
            "date_posted": "", "layer1_action": action, "layer1_label": action}


def test_backfill_fills_only_yc_rows_missing_jd(tmp_path, monkeypatch):
    cand = tmp_path / "candidates.xlsx"
    cols = ["source", "company", "title", "signal_url", "description"]
    write_xlsx([
        {"source": "yc_waas", "company": "A", "title": "AI Eng",
         "signal_url": "https://www.workatastartup.com/jobs/12345", "description": ""},
        {"source": "yc_waas", "company": "B", "title": "GTM",
         "signal_url": "https://www.workatastartup.com/jobs/67890", "description": "already has JD"},
        {"source": "apify_linkedin", "company": "C", "title": "SWE",
         "signal_url": "https://linkedin.com/jobs/view/1", "description": ""},
    ], cand, cols)

    calls = []

    def fake_fetch(job_id, session):
        calls.append(job_id)
        return f"JD for {job_id}", f"https://apply/{job_id}"

    monkeypatch.setattr(yc_jd, "fetch_job_jd", fake_fetch)
    total, filled = yc_jd.backfill_jds(cand)

    assert calls == ["12345"]                              # only the yc_waas row missing a JD
    assert total == 1 and filled == 1
    out = {r["company"]: r for r in read_rows(cand)}
    assert out["A"]["description"] == "JD for 12345"
    assert out["A"]["signal_url"] == "https://apply/12345"  # refreshed to the real apply URL
    assert out["B"]["description"] == "already has JD"       # untouched
    assert out["C"]["description"] == ""                     # non-YC untouched


def test_rescreen_layer1_drops_jd_floors_that_metadata_missed(tmp_path):
    """Layer-1b: with the JD now present, a prose experience floor that 1a couldn't see is
    rejected; an early-career JD survives and is re-tagged."""
    path = tmp_path / "candidates.xlsx"
    write_xlsx([
        _cand("Floored", "AI Engineer",
              "Requirements: you must have 5+ years of experience shipping ML systems.",
              action="neutral"),          # passed 1a (empty JD) as neutral; 1b must now reject it
        _cand("EarlyCo", "Founding AI Engineer",
              "New grads welcome. 0-2 years of experience. Build agentic workflows.",
              action="neutral"),
    ], path, _L1B_COLS)

    kept = yc_jd.rescreen_layer1(path)

    assert kept == 1
    rows = read_rows(path)
    assert [r["company"] for r in rows] == ["EarlyCo"]        # floored row dropped
    assert rows[0]["layer1_action"] == "boost"               # re-tagged from JD early-career language
