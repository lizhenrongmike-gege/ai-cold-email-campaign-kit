from lib.yc_roles import (
    floor_years, apply_filters, in_location, rounds_for, _md_table,
)


def _row(**kw):
    base = {"company": "Acme", "title": "Growth Intern", "job_type": "Internship",
            "min_experience": "", "sponsors_visa": "US citizen/visa only",
            "location": "San Francisco, CA, US / Remote (US)", "is_remote": "true",
            "batch": "Summer 2025", "team_size": "5", "apply_url": "u"}
    base.update(kw)
    return base


def test_floor_years():
    assert floor_years("3+ years") == 3
    assert floor_years("1+ years") == 1
    assert floor_years("Any (new grads ok)") == 0
    assert floor_years("") == 0 and floor_years(None) == 0


def test_job_type_filter():
    rows = [_row(job_type="Internship"), _row(job_type="Full-time")]
    assert [r["job_type"] for r in apply_filters(rows, job_type="internship")] == ["Internship"]


def test_max_experience_years_keeps_interns_and_juniors():
    rows = [_row(min_experience=""), _row(min_experience="1+ years"),
            _row(min_experience="3+ years"), _row(min_experience="6+ years")]
    kept = apply_filters(rows, max_experience_years=1)
    assert [floor_years(r["min_experience"]) for r in kept] == [0, 1]   # 3+/6+ dropped


def test_sponsorship_filter():
    rows = [_row(sponsors_visa="US citizen/visa only"),
            _row(sponsors_visa="Will sponsor"),
            _row(sponsors_visa="US citizenship/visa not required")]
    assert len(apply_filters(rows, sponsorship="sponsors")) == 2
    assert len(apply_filters(rows, sponsorship="no-citizen-only")) == 2


def test_location_modes():
    sf_remote = _row(location="San Francisco, CA, US / Remote (US)", is_remote="true")
    india = _row(location="IN / Remote (IN)", is_remote="true")
    assert in_location(sf_remote, "sf") is True
    assert in_location(sf_remote, "remote") is True
    assert in_location(sf_remote, "us-remote") is True
    assert in_location(india, "us-remote") is False       # remote, but not US
    assert in_location(india, "sf") is False


def test_rounds_both_splits_and_overlaps():
    rows = [_row(location="San Francisco, CA, US / Remote (US)", is_remote="true"),   # both
            _row(location="Remote (US)", is_remote="true"),                            # remote only
            _row(location="San Francisco, CA, US", is_remote="false")]                 # sf only
    rounds = rounds_for(rows, "both")
    assert len(rounds["remote"]) == 2 and len(rounds["sf"]) == 2                        # overlap by design


def test_md_table_has_header_and_rows():
    md = _md_table([_row(company="Acme"), _row(company="Beta")])
    assert md.startswith("| Company | Title |")
    assert "Acme" in md and "Beta" in md and "[apply](u)" in md
