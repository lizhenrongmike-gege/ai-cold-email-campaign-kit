"""
Recency helpers shared by source adapters (fetch-time filtering) and the find-roles
orchestrator (uniform post-discovery gate). Works on ISO datetimes or date-only strings.
"""
from datetime import datetime, timedelta, timezone


def published_after(published_at, cutoff):
    """True if the ISO date/datetime string is >= cutoff (tz-aware).

    Missing or unparseable input returns False. Naive datetimes are assumed UTC.
    """
    if not published_at:
        return False
    try:
        dt = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
    except ValueError:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt >= cutoff


def within_hours(published_at, hours_old, now=None):
    """True if published_at falls within the last `hours_old` hours from `now` (UTC)."""
    now = now or datetime.now(timezone.utc)
    return published_after(published_at, now - timedelta(hours=hours_old))
