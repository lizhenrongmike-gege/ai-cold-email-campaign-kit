from lib.contract import HiringSignal
from lib.filters.location import matches_location


def _sig(location="", is_remote=""):
    return HiringSignal(
        source="ashby_jobs", signal_type="job_posting", company="acme",
        signal_url="u", captured_date="2026-07-13",
        location=location, is_remote=is_remote,
    )


def test_remote_mode():
    assert matches_location(_sig(is_remote="true"), "remote") is True
    assert matches_location(_sig(location="San Francisco", is_remote="false"), "remote") is False


def test_sf_mode():
    assert matches_location(_sig(location="San Francisco, CA"), "sf") is True
    assert matches_location(_sig(location="Bay Area"), "sf") is True
    assert matches_location(_sig(location="Berlin", is_remote="true"), "sf") is False


def test_both_mode():
    assert matches_location(_sig(is_remote="true", location="Berlin"), "both") is True   # remote
    assert matches_location(_sig(location="San Francisco"), "both") is True              # sf
    assert matches_location(_sig(location="London", is_remote="false"), "both") is False
    assert matches_location(_sig(location="", is_remote=""), "both") is False
