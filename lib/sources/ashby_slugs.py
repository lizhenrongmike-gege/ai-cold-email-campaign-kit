"""
Ashby company-slug universe. Fetches a maintained OSS list of Ashby board slugs — the
replacement for the (now-dead) per-actor discovery feed — so the direct-API adapter can
pull every Ashby board itself.
"""
import requests

SLUGS_URL = (
    "https://raw.githubusercontent.com/Feashliaa/job-board-aggregator/"
    "main/data/ashby_companies.json"
)
# Small bundled fallback so a source outage never zeroes discovery.
_FALLBACK = ["ramp", "linear", "vanta", "posthog", "notion"]


def load_slugs(url=SLUGS_URL, timeout=30):
    """Return Ashby board slugs (lowercased, unique, non-empty).

    Falls back to a small bundled list on any fetch/parse failure.
    """
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        raw = data if isinstance(data, list) else data.get("companies", [])
    except Exception:
        return list(_FALLBACK)
    seen, out = set(), []
    for s in raw:
        s = str(s).strip().lower()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out or list(_FALLBACK)
