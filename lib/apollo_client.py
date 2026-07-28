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


def route_default(role_title="", track="", jd_text="", department=""):
    """Deterministic router fallback (same 4-arg signature as route_contact): function straight from
    the track, no JD-named reporting line."""
    return {"target_function": track, "target_titles": [], "seniority_hint": "", "confidence": "low"}


def _first_person_name(row):
    """The already-attached contact: contact_name, else the first founder in `people`."""
    if (row.get("contact_name") or "").strip():
        return row["contact_name"].strip()
    people = (row.get("people") or "").strip()
    if people:
        return people.split(";")[0].split("(")[0].strip()   # "Name (CEO); Other" -> "Name"
    return ""


def _is_founder_flag(row, bucket, person):
    if (row.get("contact_role") or "").lower() == "founder" or bucket == "founder":
        return "yes"
    return "yes" if "found" in (person.get("title") or "").lower() else ""


def _dept_from_raw_notes(row):
    """Ashby buries 'slug | department | team | ...' in raw_notes; return the department, best-effort."""
    if row.get("source") != "ashby_jobs":
        return ""
    parts = [p.strip() for p in (row.get("raw_notes") or "").split("|")]
    return parts[1] if len(parts) > 1 else ""


def _email_ok(person):
    """A revealed person is usable only with a real email that Apollo did not mark Unavailable."""
    return bool(person.get("email")) and str(person.get("email_status", "")).lower() != "unavailable"


def enrich_row(row, *, post=None, get=None, route_fn=None, reveal=False):
    """Resolve ONE contact (+ email if reveal=True) for a survivor row. Returns a dict carrying
    `_person`, `_org`, `_bucket`, `_revealed`, or None to skip (ambiguous org / Unavailable email /
    too big). Named-contact rows reveal directly (0 search). All Apollo JSON stays here."""
    route_fn = route_fn or route_default
    name = _first_person_name(row)

    # --- Named-contact path: the person is already known -> reveal directly ---
    if name:
        bucket = "founder" if (row.get("contact_role") or "").lower() == "founder" else "function"
        if reveal:
            person = reveal_by_name(name, row.get("domain", ""), row.get("company", ""), post=post)
            if not _email_ok(person):
                return None
        else:
            person = {"first_name": name.split()[0], "last_name": " ".join(name.split()[1:]),
                      "title": "", "linkedin_url": row.get("contact_linkedin", "")}
        person["is_founder"] = _is_founder_flag(row, bucket, person)
        return {"_person": person, "_org": {}, "_bucket": bucket, "_revealed": bool(reveal)}

    # --- No-contact path: resolve org -> route -> search -> rank -> pick -> (reveal) ---
    orgs = search_org(row.get("company", ""), post=post)
    org = resolve_org(row.get("domain", ""), row.get("company", ""), orgs)
    if org is None:
        return None                                          # ambiguous / no match -> skip
    headcount = row.get("headcount") or org.get("estimated_num_employees")
    if emp_int(headcount) is None and org.get("primary_domain"):
        org = {**org, **enrich_org(org["primary_domain"], get=get)}   # free headcount top-up
        headcount = org.get("estimated_num_employees")
    bucket = route_target(headcount, row.get("title", ""))
    if bucket == "skip":
        return None

    hint = route_fn(row.get("title", ""), row.get("track", ""), row.get("description", ""),
                    _dept_from_raw_notes(row))
    titles = hint.get("target_titles") or function_titles(row.get("track", ""))
    people = search_people(org.get("id"), seniorities_for(bucket), titles, post=post)
    if not people:                                           # nothing at that function -> broaden once
        people = search_people(org.get("id"), seniorities_for(bucket), [], post=post)
    ranked = rank_people(people, row.get("track", ""), bucket)
    if not ranked:
        return None
    chosen = ranked[0]

    if reveal:
        person = reveal_by_id(chosen.get("id"), post=post)
        if not _email_ok(person):
            return None
    else:
        person = {"first_name": chosen.get("first_name", ""), "last_name": chosen.get("last_name", ""),
                  "title": chosen.get("title", ""), "linkedin_url": chosen.get("linkedin_url", "")}
    person.setdefault("title", chosen.get("title", ""))
    person["is_founder"] = _is_founder_flag(row, bucket, person)
    return {"_person": person, "_org": org, "_bucket": bucket, "_revealed": bool(reveal)}


from lib.exporters import read_rows, write_xlsx


def to_contact_row(row, result):
    """Merge a survivor row + an enrich_row result into exactly WORKLIST_COLUMNS (24)."""
    from lib.draft import WORKLIST_COLUMNS
    p, org = result["_person"], result.get("_org") or {}
    out = {c: "" for c in WORKLIST_COLUMNS}
    out.update({
        "company": row.get("company", ""),
        "domain": row.get("domain", "") or org.get("primary_domain", ""),
        "role_title": row.get("title", ""),
        "apply_url": row.get("signal_url", "") or row.get("apply_url", ""),
        "track": row.get("track", ""),
        "fit_label": row.get("fit_label", ""),
        "dedupe_key": row.get("dedupe_key", ""),
        "team_size": row.get("headcount", "") or org.get("estimated_num_employees", "") or "",
        "jd_text": row.get("description", "") or row.get("jd_text", ""),
        "latest_funding": org.get("latest_funding_stage", ""),
        "last_raised_at": org.get("latest_funding_round_date", ""),
        "first_name": p.get("first_name", ""),
        "last_name": p.get("last_name", ""),
        "person_title": p.get("title", ""),
        "is_founder": p.get("is_founder", ""),
        "email": p.get("email", ""),
        "email_status": p.get("email_status", ""),
        "email_catchall": ("Catch-all" if p.get("email_domain_catchall") else
                           ("Not Catch-all" if p.get("email") else "")),
        "person_linkedin": p.get("linkedin_url", "") or row.get("contact_linkedin", ""),
        "apollo_contact_id": p.get("id", ""),
    })
    return out


def run_enrich(worklist_path, out_dir, cap=10, *, reveal=False, post=None, get=None, route_fn=None):
    """Enrich Layer-2 survivors -> outputs/<...>/contacts.csv. Dry-run by default (free picks, no
    credit); reveal=True spends 1 credit/kept row. Gates fit_label; per-row isolation."""
    from pathlib import Path
    import csv as _csv

    survivors = [r for r in read_rows(worklist_path)
                 if (r.get("fit_label") or "").strip().lower() in ("strong", "possible")][:cap]
    if reveal:
        print(f"[3] REVEAL MODE: up to {len(survivors)} reveals = up to {len(survivors)} Apollo credits.")
    else:
        print(f"[3] DRY RUN (free): picking a contact for {len(survivors)} survivor(s); no credit spent.")

    out_rows = []
    for r in survivors:
        try:
            result = enrich_row(r, post=post, get=get, route_fn=route_fn, reveal=reveal)
        except Exception as e:                               # per-row isolation
            print(f"[3] SKIP {r.get('company','?')}: {type(e).__name__}: {e}")
            continue
        if result is None:
            print(f"[3] SKIP {r.get('company','?')}: no confident contact")
            continue
        crow = to_contact_row(r, result)
        out_rows.append(crow)
        mark = crow["email"] or "(dry-run: no email)"
        print(f"[3] {crow['company']}: {crow['first_name']} {crow['last_name']} "
              f"— {crow['person_title']} — {mark}")

    from lib.draft import WORKLIST_COLUMNS
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    path = Path(out_dir) / "contacts.csv"
    with open(path, "w", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=WORKLIST_COLUMNS)
        w.writeheader()
        w.writerows(out_rows)
    write_xlsx(out_rows, path.with_suffix(".xlsx"), WORKLIST_COLUMNS, sheet="contacts")
    print(f"[3] ENRICH: wrote {len(out_rows)} contact(s) -> {path} "
          f"[{'REVEALED' if reveal else 'DRY RUN — rerun with --reveal to fetch emails'}]")
    return out_rows


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(
        description="Stage 3 ENRICH: Layer-2 survivors -> contacts.csv (Apollo, enrichment-only). "
                    "DRY-RUN by default (free); --reveal spends 1 credit per kept row.")
    ap.add_argument("--worklist", required=True, help="Layer-2 survivor file (.csv/.xlsx)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cap", type=int, default=10)
    ap.add_argument("--reveal", action="store_true",
                    help="SPEND CREDITS: reveal a verified email per kept row (else dry-run).")
    args = ap.parse_args()
    route = None
    try:
        from lib.llm.contact_router import route_contact as route
    except Exception:
        route = None                                         # deterministic default if LLM absent
    run_enrich(args.worklist, args.out_dir, cap=args.cap, reveal=args.reveal, route_fn=route)
