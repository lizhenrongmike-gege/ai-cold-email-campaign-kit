"""Apify LinkedIn post scraper (company + person profiles), built on the shared async run_actor.

Field mapping is locked to harvestapi~linkedin-profile-posts (B8 calibration): text=content,
author=author.name, url=linkedinUrl, date=postedAt.date. Two Phase-B scaling features:
- batch_scrape() sends ALL profile/company URLs to the actor's `targetUrls` in ONE run (the actor
  paces its own scraping) and groups the posts back to each source URL — instead of one rapid run
  per profile, which is what trips LinkedIn's burst throttle at scale.
- an on-disk post cache (gated on a cache_dir; only non-empty results cached) so re-runs don't
  re-scrape — saving credits and avoiding re-throttling.
Config-gated on APIFY_API_TOKEN; the token is sent only in run_actor's Authorization header.
"""
import hashlib
import json
import os
import re
import time
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv

from lib.enrich.posts import Post
from lib.sources._apify import run_actor

load_dotenv()

ACTOR_ENV = "APIFY_LINKEDIN_POSTS_ACTOR"
_TEXT_KEYS = ("text", "postText", "content", "commentary")   # single source of truth for post text
_BACKOFF = (8, 20)                                           # empty-run retry waits (seconds)
_SLUG_RE = re.compile(r"/(?:in|company|posts|school)/([A-Za-z0-9\-_%.]+)")


def _first(rec, *keys):
    for k in keys:
        v = rec.get(k)
        if isinstance(v, dict):
            v = v.get("name") or v.get("text") or v.get("date")
        if v:
            return str(v)
    return ""


def _to_post(rec, kind):
    return Post(
        text=_first(rec, *_TEXT_KEYS).strip(),
        author=_first(rec, "authorName", "author", "authorFullName", "actorName"),
        url=_first(rec, "linkedinUrl", "url", "postUrl", "postLink", "link"),
        date=_first(rec, "postedAtISO", "postedAt", "date", "publishedAt", "postedDate")[:10],
        source=f"{kind}_linkedin",
    )


def _slugs(*texts):
    """Identifying slugs in LinkedIn URLs (/in/x, /company/x, /posts/x_...). A post permalink's
    author slug precedes the first underscore."""
    out = set()
    for t in texts:
        for m in _SLUG_RE.finditer(t or ""):
            out.add(m.group(1).lower().split("_")[0])
    return out


def _handle_slug(handle):
    return next(iter(_slugs(handle)), (handle or "").strip().lower())


def _run_input(handles, limit):
    # harvestapi schema; reposts/quote-posts off -> the profile's OWN posts only.
    return {"targetUrls": list(handles), "maxPosts": limit,
            "includeReposts": False, "includeQuotePosts": False}


def _run_with_backoff(run, actor_id, run_input, token):
    """A transient empty run is LinkedIn throttling (bursty) — an immediate retry stays in the same
    window, so back off before retrying."""
    items = run(actor_id, run_input, token)
    if not items:
        for delay in _BACKOFF:
            time.sleep(delay)
            items = run(actor_id, run_input, token)
            if items:
                break
    return items


# ---- on-disk post cache (gated on cache_dir; only non-empty results are cached) ----
def _cache_path(cache_dir, handle):
    key = hashlib.sha1((handle or "").strip().lower().encode()).hexdigest()[:16]
    return Path(cache_dir) / f"{key}.json"


def _cache_read(cache_dir, handle, ttl=86400):
    p = _cache_path(cache_dir, handle)
    if not p.exists() or time.time() - p.stat().st_mtime > ttl:
        return None
    try:
        return [Post(**d) for d in json.loads(p.read_text())]
    except Exception:
        return None


def _cache_write(cache_dir, handle, posts):
    if not posts:                      # never cache an empty (transient) result
        return
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    _cache_path(cache_dir, handle).write_text(json.dumps([asdict(p) for p in posts]))


def scrape_linkedin_posts(handle, kind, *, token=None, actor_id=None, run=None, limit=10,
                          cache_dir=None):
    """Scrape one profile/company URL. Reads the cache first when cache_dir is set (a batch pre-warm
    populates it), so per-contact calls avoid a live run."""
    if cache_dir and handle:
        cached = _cache_read(cache_dir, handle)
        if cached is not None:
            return cached[:limit]
    token = token if token is not None else os.getenv("APIFY_API_TOKEN", "")
    if not token or not handle:
        return []
    actor_id = actor_id or os.getenv(ACTOR_ENV, "")
    run = run or run_actor
    items = _run_with_backoff(run, actor_id, _run_input([handle], limit), token)
    posts = [_to_post(r, kind) for r in items if _first(r, *_TEXT_KEYS)][:limit]
    if cache_dir:
        _cache_write(cache_dir, handle, posts)
    return posts


def _match_handle(rec, post, handle_by_slug):
    author = rec.get("author") if isinstance(rec.get("author"), dict) else {}
    cands = _slugs(str(rec.get("query", "")), post.url, str(author.get("linkedinUrl", "")))
    pid = str(author.get("publicIdentifier", "")).lower()
    if pid:
        cands.add(pid)
    for s in cands:
        if s in handle_by_slug:
            return handle_by_slug[s]
    return None


def batch_scrape(handles, kind, *, token=None, actor_id=None, run=None, limit=10, cache_dir=None):
    """Scrape MANY profile/company URLs in ONE actor run (targetUrls list) and group the posts back
    to each source URL — the actor paces itself, avoiding the per-profile burst that trips LinkedIn
    throttling. Returns {handle: [Post,...]}; caches each non-empty result when cache_dir is set."""
    token = token if token is not None else os.getenv("APIFY_API_TOKEN", "")
    handles = [h for h in (handles or []) if h and h.strip()]
    if not token or not handles:
        return {}
    actor_id = actor_id or os.getenv(ACTOR_ENV, "")
    run = run or run_actor
    items = _run_with_backoff(run, actor_id, _run_input(handles, limit), token)
    handle_by_slug = {_handle_slug(h): h for h in handles}
    out = {h: [] for h in handles}
    for rec in items:
        if not _first(rec, *_TEXT_KEYS):
            continue
        post = _to_post(rec, kind)
        h = _match_handle(rec, post, handle_by_slug)
        if h is None and len(handles) == 1:
            h = handles[0]
        if h is not None:
            out[h].append(post)
    for h in handles:
        out[h] = out[h][:limit]
        if cache_dir:
            _cache_write(cache_dir, h, out[h])
    return out
