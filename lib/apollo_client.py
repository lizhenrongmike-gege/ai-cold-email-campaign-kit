"""Stage 3 Apollo thin client (direct HTTP). Resolves ONE contact + verified email per Layer-2
survivor, 1 credit/company; all Apollo JSON stays in Python. Enrichment-only, never discovery,
never send. Dry-run by default — revealing (1 credit each) requires an explicit opt-in.

Judgment (size x function routing, read-the-JD) lives in 3-enrichment.md. This module is mechanics:
free org/people search + a deterministic pick + one paid reveal + contacts.csv assembly.
"""
import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "https://api.apollo.io"
_RETRY = 3


class RateLimited(Exception):
    """Apollo 429 — retried with backoff before giving up."""


def _require_key():
    key = os.getenv("APOLLO_API_KEY")
    if not key:
        sys.exit("ERROR: APOLLO_API_KEY missing. Add it to .env")
    return key


def _headers():
    # Key read at call time (never logged, never returned to the caller).
    return {"Content-Type": "application/json", "Cache-Control": "no-cache",
            "X-Api-Key": os.getenv("APOLLO_API_KEY", "")}


def _live_post(path, payload, token):
    r = requests.post(f"{BASE}{path}", headers=_headers(), json=payload, timeout=30)
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    return r.json()


def _live_get(path, params, token):
    r = requests.get(f"{BASE}{path}", headers=_headers(), params=params, timeout=30)
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    return r.json()


def _post(path, payload, *, post=None):
    """POST with 429 backoff. `post` injected in tests; live path guards the key."""
    fn = post or _live_post
    token = "" if post else _require_key()
    for attempt in range(_RETRY):
        try:
            return fn(path, payload, token)
        except RateLimited:
            if attempt == _RETRY - 1:
                raise
            time.sleep(2 ** attempt)


def _get(path, params, *, get=None):
    fn = get or _live_get
    token = "" if get else _require_key()
    for attempt in range(_RETRY):
        try:
            return fn(path, params, token)
        except RateLimited:
            if attempt == _RETRY - 1:
                raise
            time.sleep(2 ** attempt)
