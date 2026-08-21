from datetime import datetime, timedelta, timezone

from lib.filters.recency import published_after, within_hours


def _iso_days_ago(n):
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat()


def test_published_after():
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    assert published_after(_iso_days_ago(1), cutoff) is True
    assert published_after(_iso_days_ago(30), cutoff) is False
    assert published_after("", cutoff) is False
    assert published_after("not-a-date", cutoff) is False


def test_published_after_handles_date_only_and_naive():
    cutoff = datetime.now(timezone.utc) - timedelta(days=3650)
    assert published_after("2026-07-07", cutoff) is True  # date-only counted as end-of-day


def test_within_hours():
    now = datetime(2026, 7, 13, tzinfo=timezone.utc)
    assert within_hours("2026-07-13", 24, now=now) is True
    assert within_hours("2026-07-11", 24, now=now) is False
    assert within_hours("", 24, now=now) is False


def test_date_only_stamp_survives_a_24h_window_mid_day():
    """Regression: a job dated *today* must pass a 24h window even when `now` is well past
    midnight UTC. A date-only stamp is end-of-day, not midnight, so it isn't aged out."""
    now = datetime(2026, 7, 27, 0, 16, tzinfo=timezone.utc)   # daily run, past midnight UTC
    assert within_hours("2026-07-26", 24, now=now) is True    # today -> in-window (was False: the bug)
    assert within_hours("2026-07-25", 24, now=now) is False   # genuinely >24h old at this hour
    # an explicit midnight TIME is honored literally, not bumped to end-of-day
    assert within_hours("2026-07-26T00:00:00", 24, now=now) is False
