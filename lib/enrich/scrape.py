"""Apify LinkedIn post scraper (company + person profiles), built on the shared async run_actor.
Defensive field mapping — LinkedIn-post actors disagree on field names; the exact actor id and its
real field shape are LOCKED in the Phase-B live calibration. Config-gated on APIFY_API_TOKEN."""
import os

from dotenv import load_dotenv

from lib.enrich.posts import Post
from lib.sources._apify import run_actor

load_dotenv()

ACTOR_ENV = "APIFY_LINKEDIN_POSTS_ACTOR"
_TEXT_KEYS = ("text", "postText", "content", "commentary")   # single source of truth for post text


def _first(rec, *keys):
    for k in keys:
        v = rec.get(k)
        if isinstance(v, dict):
            v = v.get("name") or v.get("text")
        if v:
            return str(v)
    return ""


def _to_post(rec, kind):
    return Post(
        text=_first(rec, *_TEXT_KEYS).strip(),
        author=_first(rec, "authorName", "author", "authorFullName", "actorName"),
        url=_first(rec, "url", "postUrl", "postLink", "link"),
        date=_first(rec, "postedAtISO", "postedAt", "date", "publishedAt", "postedDate")[:10],
        source=f"{kind}_linkedin",
    )


def scrape_linkedin_posts(handle, kind, *, token=None, actor_id=None, run=None, limit=10):
    token = token if token is not None else os.getenv("APIFY_API_TOKEN", "")
    if not token or not handle:
        return []
    actor_id = actor_id or os.getenv(ACTOR_ENV, "")
    run = run or run_actor
    run_input = {"urls": [handle], "limit": limit}   # calibration (B9) locks the real input schema
    items = run(actor_id, run_input, token)
    posts = [_to_post(r, kind) for r in items if _first(r, *_TEXT_KEYS)]
    return posts[:limit]
