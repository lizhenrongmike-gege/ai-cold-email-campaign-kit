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
    assert published_after("2026-07-07", cutoff) is True  # date-only -> midnight UTC


def test_within_hours():
    now = datetime(2026, 7, 13, tzinfo=timezone.utc)
    assert within_hours("2026-07-13", 24, now=now) is True
    assert within_hours("2026-07-11", 24, now=now) is False
    assert within_hours("", 24, now=now) is False
