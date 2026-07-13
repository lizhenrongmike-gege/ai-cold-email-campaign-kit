from lib.contract import compute_dedupe_key
from lib.sources.ashby_jobs import AshbyJobsAdapter


def _job(**overrides):
    base = {
        "company": "Sierra",
        "companySlug": "sierra",
        "jobId": "abc123",
        "title": "AI Innovation Associate",
        "department": "Go-To-Market",
        "team": "Applied AI",
        "employmentType": "FullTime",
        "location": "San Francisco, CA",
        "secondaryLocations": "Remote - US",
        "isRemote": False,
        "workplaceType": "Hybrid",
        "publishedAt": "2026-06-30T12:00:00Z",
        "jobUrl": "https://jobs.ashbyhq.com/sierra/abc123",
        "applyUrl": "https://jobs.ashbyhq.com/sierra/abc123/application",
        "compensationTierSummary": "$140K – $180K",
        "country": "United States",
        "region": "California",
        "city": "San Francisco",
        "description": "Build AI demos and agentic workflows for customers.",
    }
    base.update(overrides)
    return base


def test_normalize_maps_ashby_job_to_hiring_signal():
    signal = AshbyJobsAdapter.normalize(_job(), "2026-07-12", track_hint="ai_eng")

    assert signal.source == "ashby_jobs"
    assert signal.signal_type == "job_posting"
    assert signal.company == "Sierra"
    assert signal.title == "AI Innovation Associate"
    assert signal.track_hint == "ai_eng"
    assert signal.signal_url == "https://jobs.ashbyhq.com/sierra/abc123"
    assert signal.location == "San Francisco, CA"
    assert signal.is_remote == "false"
    assert signal.date_posted == "2026-06-30"
    assert signal.job_type == "FullTime"
    assert signal.salary == "$140K – $180K"
    assert signal.description.startswith("Build AI demos")
    # Ashby supplies no company metadata:
    assert signal.domain == ""
    assert signal.headcount == ""
    assert signal.founded == ""
    assert signal.people == ""
    # raw_notes carries the Ashby-specific context:
    assert "sierra" in signal.raw_notes
    assert "Applied AI" in signal.raw_notes

    signal.dedupe_key = compute_dedupe_key(signal)
    assert signal.dedupe_key == "sierra::ai innovation associate"


def test_normalize_marks_remote_true_and_falls_back_to_apply_url():
    signal = AshbyJobsAdapter.normalize(
        _job(isRemote=True, jobUrl="", location=""), "2026-07-12"
    )

    assert signal.is_remote == "true"
    # jobUrl empty -> use applyUrl
    assert signal.signal_url.endswith("/application")
    # location empty -> composed from city/region/country
    assert signal.location == "San Francisco, California, United States"


def test_normalize_blank_remote_when_field_absent():
    signal = AshbyJobsAdapter.normalize(_job(isRemote=None), "2026-07-12")
    assert signal.is_remote == ""
