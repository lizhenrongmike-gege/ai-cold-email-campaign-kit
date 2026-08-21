"""
Recency helpers shared by source adapters (fetch-time filtering) and the find-roles
orchestrator (uniform post-discovery gate). Works on ISO datetimes or date-only strings.
"""
from datetime import datetime, timedelta, timezone


def published_after(published_at, cutoff):
    """True if the ISO date/datetime string is >= cutoff (tz-aware).

    Missing or unparseable input returns False. Naive datetimes are assumed UTC.

    A **date-only** stamp (e.g. LinkedIn/Ashby's "2026-07-26", no time-of-day) is counted as
    the END of that day. Otherwise a coarse date parses to midnight and is aged up to ~24h,
    which silently drops a job dated *today* from a 24h window it plainly belongs to.
    """
    if not published_at:
        return False
    s = str(published_at)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return False
    if dt.tzinfo is None:
        if "T" not in s and ":" not in s:                 # date-only -> give it the whole day
            dt = dt.replace(hour=23, minute=59, second=59)
        dt = dt.replace(tzinfo=timezone.utc)
    return dt >= cutoff


def within_hours(published_at, hours_old, now=None):
    """True if published_at falls within the last `hours_old` hours from `now` (UTC)."""
    now = now or datetime.now(timezone.utc)
    return published_after(published_at, now - timedelta(hours=hours_old))
