import csv

from lib.contract import COLUMNS
from lib.filtering import FILTER_COLUMNS, run_filtering


def _row(**overrides):
    base = {c: "" for c in COLUMNS}
    base.update({
        "source": "apify_yc_jobs",
        "signal_type": "job_posting",
        "company": "Acme",
        "signal_url": "https://example.com/job",
        "captured_date": "2026-06-20",
        "domain": "example.com",
        "title": "AI Engineer",
        "track_hint": "ai_eng",
        "location": "Remote (US)",
        "description": "Recent grads encouraged. Build agent workflows.",
        "dedupe_key": "acme::ai engineer",
    })
    base.update(overrides)
    return base


def _write_signals(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_run_filtering_writes_track_survivors_and_rejects(tmp_path):
    signals = tmp_path / "signals.csv"
    out = tmp_path / "outputs"
    _write_signals(signals, [
        _row(company="EarlyAI", title="AI Engineer", dedupe_key="earlyai::ai engineer"),
        _row(
            company="SeniorAI",
            title="Senior Backend Engineer",
            description="Build APIs.",
            dedupe_key="seniorai::senior backend engineer",
        ),
        _row(
            company="GTMCo",
            title="Sales Engineer",
            track_hint="gtm_eng",
            dedupe_key="gtmco::sales engineer",
        ),
        _row(
            source="yc",
            signal_type="yc_batch_listing",
            company="ScoutCo",
            title="",
            track_hint="",
            description="AI GTM workflow platform",
            dedupe_key="scout.co",
        ),
    ])

    result = run_filtering(signals, out, "ai_eng")

    filtered = _read(out / "ai_eng" / "signals-filtered.csv")
    rejected = _read(out / "rejected.csv")

    assert result.filtered_path == out / "ai_eng" / "signals-filtered.csv"
    assert result.rejected_path == out / "rejected.csv"
    assert [r["company"] for r in filtered] == ["EarlyAI", "ScoutCo"]
    assert filtered[0]["kept"] == "true"
    assert filtered[0]["layer1_action"] == "boost"
    assert filtered[0]["evidence_level"] == "role_text"
    assert filtered[0]["outreach_readiness"] == "agent_review"
    assert filtered[0]["fit_label"] == ""
    assert filtered[1]["layer1_action"] == "bypass"
    assert filtered[1]["evidence_level"] == "company_only"
    assert filtered[1]["outreach_readiness"] == "research_more"
    assert [r["company"] for r in rejected] == ["SeniorAI"]
    assert rejected[0]["kept"] == "false"
    assert rejected[0]["layer1_label"] == "senior_title"
    assert "seniority token" in rejected[0]["cut_reason"]


def test_filter_columns_keep_signal_fields_first():
    assert FILTER_COLUMNS[:len(COLUMNS)] == COLUMNS
    assert "track" in FILTER_COLUMNS
    assert "outreach_readiness" in FILTER_COLUMNS
    assert "artifact_angle" in FILTER_COLUMNS
