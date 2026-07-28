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


import re

_FOUNDER_SENIORITIES = ["owner", "founder", "c_suite"]
_FUNCTION_SENIORITIES = ["c_suite", "vp", "head", "director", "manager"]

# Function -> Apollo person_titles filter (partial-match keywords). ai_eng = engineering leaders;
# gtm_eng = growth/marketing/sales leaders. Proven (2026-07-27 probe) to fix the ai_eng->sales pick.
_TRACK_TITLES = {
    "ai_eng": ["engineering", "engineer", "cto", "technical", "ai", "machine learning", "software"],
    "gtm_eng": ["growth", "marketing", "revenue", "gtm", "sales", "demand", "lifecycle"],
}

# Title-fit scoring per (track, bucket). Positive = fits; negative = wrong function (down-rank).
_RANK_FUNCTION = {
    "ai_eng": [("cto", 100), ("chief tech", 100), ("vp eng", 92), ("head of eng", 90),
               ("head of ai", 88), ("director of eng", 82), ("engineering manager", 76),
               ("head of engineering", 90), ("principal eng", 70), ("staff eng", 60),
               ("engineer", 55), ("sales", -40), ("growth", -30), ("marketing", -30),
               ("customer success", -40)],
    "gtm_eng": [("head of growth", 100), ("vp growth", 98), ("head of gtm", 96),
                ("founding gtm", 94), ("head of marketing", 90), ("vp marketing", 90),
                ("head of revenue", 88), ("cro", 88), ("head of sales", 84), ("vp sales", 82),
                ("growth", 72), ("marketing", 66), ("gtm", 80), ("sales", 60),
                ("engineer", -25)],
}
_RANK_FOUNDER = {
    "ai_eng": [("cto", 100), ("chief tech", 100), ("co-founder", 92), ("cofounder", 92),
               ("founder", 90), ("ceo", 80), ("chief", 76)],
    "gtm_eng": [("ceo", 100), ("founder", 96), ("co-founder", 94), ("cofounder", 94),
                ("chief", 78)],
}


def emp_int(value):
    """First integer in an employee-count value ('1,001 to 5,000' -> 1001); '' / None -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    m = re.search(r"\d[\d,]*", str(value))
    return int(m.group(0).replace(",", "")) if m else None


def route_target(headcount, title):
    """Size x function routing (judgment table in 3-enrichment.md). 'Founding' in the title always
    means the founder; then size buckets; unknown size -> function head (c_suite covers founders)."""
    if re.search(r"\bfounding\b", (title or "").lower()):
        return "founder"
    emp = emp_int(headcount)
    if emp is None:
        return "function"
    if emp <= 20:
        return "founder"
    if emp <= 100:
        return "function"
    return "skip"


def seniorities_for(bucket):
    return _FOUNDER_SENIORITIES if bucket == "founder" else _FUNCTION_SENIORITIES


def function_titles(track):
    return list(_TRACK_TITLES.get(track, []))


def _kw_matches(kw, t):
    # Multi-word keywords are deliberate prefixes ("chief tech" -> "chief technology"): left-anchor.
    # Single keywords match a whole word (+ a common suffix) so "cro"/"sales" don't match
    # "Cross-functional"/"Salesforce", while "engineer" still matches "engineering".
    if " " in kw:
        return re.search(r"\b" + re.escape(kw), t) is not None
    return re.search(r"\b" + re.escape(kw) + r"(?:ing|ers|er|s)?\b", t) is not None


def _score(title, table):
    t = (title or "").lower()
    return max((s for kw, s in table if _kw_matches(kw, t)), default=0)


def rank_people(people, track, bucket):
    table = (_RANK_FOUNDER if bucket == "founder" else _RANK_FUNCTION).get(track, [])
    return sorted(people, key=lambda p: _score(p.get("title"), table), reverse=True)


def _stem(domain):
    """Extract stem (first component) from domain. 'nooks.ai' -> 'nooks'."""
    return (domain or "").split(".")[0].strip().lower()


def _slugify(name):
    """Remove non-alphanumeric chars and lowercase. 'Nooks Investment' -> 'nooksinvestment'."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def resolve_org(row_domain, company, orgs):
    """Pick the org the survivor row refers to. Domain-match is reliable; slug-only (Ashby) uses a
    stem match with a profile-richness tie-break, and returns None when genuinely ambiguous so the
    caller skips rather than emails a wrong company."""
    orgs = [o for o in (orgs or []) if o]
    if not orgs:
        return None
    if row_domain:
        rd = row_domain.strip().lower()
        exact = [o for o in orgs if (o.get("primary_domain") or "").strip().lower() == rd]
        if exact:
            return exact[0]
    # slug-only: keep orgs whose domain stem equals the company slug
    slug = _slugify(company)
    stem_hits = [o for o in orgs if _slugify(_stem(o.get("primary_domain"))) == slug and o.get("primary_domain")]
    if not stem_hits:
        return None
    if len(stem_hits) == 1:
        # Lone stem hit: accepted on the name match (the caller's search_org is name-scoped) + the
        # stem match. Requiring more (headcount/linkedin) would reject sparse-profile tiny startups,
        # which are exactly our ICP.
        return stem_hits[0]
    # multiple same-stem real companies: only accept a clear richness winner, else skip
    # richness = employee count (the only signal that can decide a winner; a genuine tie -> skip)
    ranked = sorted(stem_hits, key=lambda o: emp_int(o.get("estimated_num_employees")) or 0, reverse=True)
    top, second = ranked[0], ranked[1]
    top_emp = emp_int(top.get("estimated_num_employees")) or 0
    second_emp = emp_int(second.get("estimated_num_employees")) or 0
    if top_emp >= max(2 * second_emp, second_emp + 10):     # decisively richer -> confident
        return top
    return None                                             # ambiguous -> skip


def search_org(name, *, post=None):
    """FREE org search by name. Returns the org candidate list (never writes companies anywhere —
    this is disambiguation for an already-chosen company, NOT discovery)."""
    data = _post("/api/v1/mixed_companies/search",
                 {"q_organization_name": name, "page": 1, "per_page": 5}, post=post)
    return (data or {}).get("organizations") or []


def enrich_org(domain, *, get=None):
    """FREE org enrich by domain -> the organization object (headcount + funding). '' -> {}."""
    if not domain:
        return {}
    data = _get("/api/v1/organizations/enrich", {"domain": domain}, get=get)
    return (data or {}).get("organization") or {}


def search_people(org_id, seniorities, titles, *, post=None):
    """FREE people search scoped to one org, filtered by seniority + function titles. Emails masked."""
    payload = {"organization_ids": [org_id], "person_seniorities": list(seniorities),
               "page": 1, "per_page": 10}
    if titles:
        payload["person_titles"] = list(titles)
    data = _post("/api/v1/mixed_people/api_search", payload, post=post)
    return (data or {}).get("people") or []


def reveal_by_id(person_id, *, post=None):
    """PAID (1 credit) reveal by Apollo person id. Work email only (no personal). -> person obj."""
    data = _post("/api/v1/people/match",
                 {"id": person_id, "reveal_personal_emails": False}, post=post)
    return (data or {}).get("person") or {}


def reveal_by_name(name, domain, org_name, *, post=None):
    """PAID (1 credit) reveal for an already-named contact (YC founder / LinkedIn recruiter)."""
    payload = {"name": name, "reveal_personal_emails": False}
    if domain:
        payload["domain"] = domain
    if org_name:
        payload["organization_name"] = org_name
    data = _post("/api/v1/people/match", payload, post=post)
    return (data or {}).get("person") or {}
