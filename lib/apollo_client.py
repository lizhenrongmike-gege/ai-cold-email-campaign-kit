"""
Apollo client — builds the TiltIt lead list.
Flow: companies first, then one decision-maker per company, verified emails only.
TEST MODE: capped at 5 leads.

Usage:
    python lib/apollo_client.py --companies --limit 5
    python lib/apollo_client.py --contacts  --limit 5
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("APOLLO_API_KEY")
BASE = "https://api.apollo.io"
OUT = Path(__file__).resolve().parent.parent / "outputs"
OUT.mkdir(exist_ok=True)

HEADERS = {
    "Content-Type": "application/json",
    "Cache-Control": "no-cache",
    "X-Api-Key": API_KEY or "",
}

# TiltIt ICP filters
EMPLOYEE_RANGES = ["6,15", "16,50", "51,100"]
COMPANY_KEYWORDS = [
    "video editing", "post production", "content creation",
    "saas demo", "motion graphics", "tutorials",
]
# Apollo's api_search ignores strict person_titles (over-filters to 0 on small
# agencies). person_seniorities is the reliable decision-maker gate. Include
# "manager" — half the real decision-makers at small post houses are Ops/Broadcast Managers.
DECISION_MAKER_SENIORITIES = ["owner", "founder", "c_suite", "partner", "vp", "head", "director", "manager"]

# Soft client-side ranking on title keywords (higher = more senior).
TITLE_RANK = [
    ("owner", 100), ("founder", 100), ("ceo", 95), ("chief", 90), ("president", 88),
    ("partner", 80), ("vp", 75), ("vice president", 75), ("head of", 70),
    ("director", 60), ("creative", 58), ("producer", 50), ("manager", 45),
]


def _title_score(title):
    t = (title or "").lower()
    for kw, score in TITLE_RANK:
        if kw in t:
            return score
    return 10


def _rank_decision_makers(people):
    return sorted(people, key=lambda p: _title_score(p.get("title")), reverse=True)


def _require_key():
    if not API_KEY:
        sys.exit("ERROR: APOLLO_API_KEY missing. Add it to .env")


def _post(path, payload):
    for attempt in range(3):
        r = requests.post(f"{BASE}{path}", headers=HEADERS, json=payload, timeout=30)
        if r.status_code == 429:
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def search_companies(limit=5):
    """[1] Company-level search → companies-scored.csv (unscored shell; scoring is Claude's job)."""
    _require_key()
    data = _post("/api/v1/mixed_companies/search", {
        "organization_num_employees_ranges": EMPLOYEE_RANGES,
        "q_organization_keyword_tags": COMPANY_KEYWORDS,
        "page": 1,
        "per_page": limit,
    })
    orgs = data.get("organizations", [])[:limit]
    path = OUT / "companies.csv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["apollo_org_id", "company", "domain", "employee_count", "industry", "keywords", "linkedin_url"])
        for o in orgs:
            w.writerow([
                o.get("id", ""),
                o.get("name", ""),
                o.get("primary_domain") or o.get("website_url", ""),
                o.get("estimated_num_employees", ""),
                o.get("industry", ""),
                "|".join(o.get("keywords", [])[:6]),
                o.get("linkedin_url", ""),
            ])
    print(f"[1] SCORE: wrote {len(orgs)} companies → {path}")
    return orgs


def find_contacts(limit=5):
    """[2] People-level search per company → reveal verified email → contacts.csv."""
    _require_key()
    companies_csv = OUT / "companies.csv"
    if not companies_csv.exists():
        sys.exit("Run --companies first (need outputs/companies.csv).")

    with open(companies_csv) as f:
        companies = list(csv.DictReader(f))

    rows = []
    for c in companies[:limit]:
        org_id = c["apollo_org_id"]
        # api_search masks name + email_status and won't return emails. Gate on
        # seniority (titles over-filter to 0), rank locally, enrich top candidates.
        people = _post("/api/v1/mixed_people/api_search", {
            "organization_ids": [org_id],
            "person_seniorities": DECISION_MAKER_SENIORITIES,
            "page": 1,
            "per_page": 10,
        }).get("people", [])
        if not people:
            # no senior staff in Apollo for this org — fall back to everyone
            people = _post("/api/v1/mixed_people/api_search", {
                "organization_ids": [org_id],
                "page": 1,
                "per_page": 10,
            }).get("people", [])
        people = _rank_decision_makers(people)
        if not people:
            continue

        # enrich top candidates; prefer verified, else keep best-available email
        chosen = None
        for p in people[:5]:
            enriched = _post("/api/v1/people/match", {
                "id": p["id"],
                "reveal_personal_emails": True,
            }).get("person", {})
            email = enriched.get("email")
            status = enriched.get("email_status")
            if email and status == "verified":
                chosen = (p, enriched)
                break  # verified wins immediately
            if email and chosen is None:
                chosen = (p, enriched)  # remember best-available, keep looking for verified
        if not chosen:
            continue
        p, enriched = chosen
        rows.append({
            "first_name": enriched.get("first_name") or p.get("first_name", ""),
            "last_name": enriched.get("last_name") or p.get("last_name", ""),
            "title": p.get("title") or enriched.get("title", ""),
            "company": c["company"],
            "domain": c["domain"],
            "employee_count": c["employee_count"],
            "industry": c["industry"],
            "linkedin_url": enriched.get("linkedin_url") or p.get("linkedin_url", ""),
            "email": enriched.get("email", ""),
            "email_status": enriched.get("email_status", ""),
        })

    path = OUT / "contacts.csv"
    cols = ["first_name", "last_name", "title", "company", "domain",
            "employee_count", "industry", "linkedin_url", "email", "email_status"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    verified = sum(1 for r in rows if r["email_status"] == "verified")
    print(f"[2] FIND CONTACTS: wrote {len(rows)} decision-makers ({verified} verified) → {path}")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--companies", action="store_true", help="[1] company-level search")
    ap.add_argument("--contacts", action="store_true", help="[2] decision-maker search + enrich")
    ap.add_argument("--limit", type=int, default=5, help="test cap (default 5)")
    args = ap.parse_args()

    if args.companies:
        search_companies(args.limit)
    elif args.contacts:
        find_contacts(args.limit)
    else:
        ap.print_help()
