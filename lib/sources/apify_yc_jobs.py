"""
Apify YC Jobs source adapter. Runs a maintained Apify Actor for YC Work at a
Startup job postings and emits role-level HiringSignal records.

This is intentionally a parallel YC source, not a replacement for
lib/sources/yc.py. The yc.py adapter remains company-level scout data; this
adapter is job-posting data with full descriptions when the Apify actor returns
them.

CLI:
    python3 -m lib.sources.apify_yc_jobs --track ai_eng --location remote --limit 25
    python3 -m lib.sources.apify_yc_jobs --role software-engineer --location san-francisco --limit 25
"""
import argparse
import os
from datetime import date

import requests
from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery

load_dotenv()

APIFY_ACTOR_ID = "parsebird~yc-jobs-scraper"
APIFY_BASE = "https://api.apify.com/v2"
TRACK_DEFAULT_ROLE = {
    "ai_eng": "software-engineer",
    "gtm_eng": "sales",
}


def _str(value):
    return "" if value is None else str(value)


def _date_prefix(value):
    return _str(value)[:10] if value else ""


def _salary(rec):
    if rec.get("salaryRange"):
        return _str(rec.get("salaryRange"))
    lo, hi = rec.get("salaryMin"), rec.get("salaryMax")
    cur = rec.get("salaryCurrency") or "USD"
    if lo and hi:
        return f"{cur} {lo}-{hi}"
    if lo:
        return f"{cur} {lo}+"
    return ""


def _people(founders):
    if not isinstance(founders, list):
        return ""
    out = []
    for founder in founders:
        if not isinstance(founder, dict):
            continue
        name = founder.get("name", "")
        role = founder.get("role", "")
        if name and role:
            out.append(f"{name} ({role})")
        elif name:
            out.append(name)
    return "; ".join(out)


class ApifyYCJobsAdapter:
    name = "apify_yc_jobs"

    def __init__(self, role="software-engineer", location="", max_pages=10,
                 max_results=None, captured_date=None, track_hint="", token=None,
                 actor_id=APIFY_ACTOR_ID, search_query=""):
        self.role = role
        self.location = location
        self.max_pages = max_pages
        self.max_results = max_results
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.token = token or os.getenv("APIFY_API_TOKEN", "")
        self.actor_id = actor_id
        self.search_query = search_query

    @staticmethod
    def normalize(rec, captured_date, track_hint=""):
        location = _str(rec.get("location") or rec.get("companyLocation"))
        role_bits = " / ".join(
            p for p in [rec.get("roleCategory"), rec.get("roleSubcategory")] if p
        )
        raw_notes = " | ".join(p for p in [
            rec.get("ycBatch"),
            rec.get("companyTagline"),
            role_bits,
            rec.get("experience"),
            rec.get("visaSponsorship"),
            rec.get("equity"),
        ] if p)
        return HiringSignal(
            source="apify_yc_jobs",
            signal_type="job_posting",
            company=_str(rec.get("companyName")),
            signal_url=_str(rec.get("url") or rec.get("applyUrl") or rec.get("companyUrl")),
            captured_date=captured_date,
            domain=registrable_domain(rec.get("companyWebsite", "")),
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=location,
            is_remote="true" if "remote" in location.lower() else ("false" if location else ""),
            date_posted=_date_prefix(rec.get("datePosted")),
            job_type=_str(rec.get("jobType")),
            salary=_salary(rec),
            description=_str(
                rec.get("description")
                or rec.get("companyDescription")
                or rec.get("companyTagline")
            ),
            headcount=_str(rec.get("companyTeamSize")),
            founded=_str(rec.get("companyFounded")),
            people=_people(rec.get("founders")),
            raw_notes=raw_notes,
        )

    def _run_actor(self, run_input):
        if not self.token:
            raise RuntimeError("APIFY_API_TOKEN missing. Add it to .env.")
        url = f"{APIFY_BASE}/acts/{self.actor_id}/run-sync-get-dataset-items"
        r = requests.post(
            url,
            params={"clean": "true"},
            headers={"Authorization": f"Bearer {self.token}"},
            json=run_input,
            timeout=180,
        )
        try:
            r.raise_for_status()
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "unknown"
            detail = e.response.text[:300] if e.response is not None else str(e)
            raise RuntimeError(f"Apify actor run failed: HTTP {status}: {detail}") from None
        data = r.json()
        if isinstance(data, list):
            return data
        return data.get("items", [])

    def fetch(self, query):
        limit = self.max_results or getattr(query, "limit", 100)
        run_input = {
            "roleFilter": self.role,
            "maxPages": self.max_pages,
            "maxResults": limit,
        }
        if self.search_query:
            run_input["searchQuery"] = self.search_query
        if self.location:
            run_input["locationFilter"] = self.location
        rows = self._run_actor(run_input)
        return [
            self.normalize(r, self.captured_date, self.track_hint)
            for r in rows[:limit]
        ]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull YC job postings via Apify -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"],
                    help="Optional project track hint; also sets a default Apify role. "
                         "Omit for a track-agnostic pull (blank track_hint) that feeds both tracks.")
    ap.add_argument("--search-query", default="",
                    help="Keyword relevance search across the whole YC job ecosystem, e.g. "
                         "'AI agent'. Casts a wide net (fuzzy match); preferred over --role for recall.")
    ap.add_argument("--role", default=None,
                    help="Apify role category filter (software-engineer, sales, ...). "
                         "Pass '' for ALL categories (broad). Omit to use the track default.")
    ap.add_argument("--location", default="", help="Apify location filter, e.g. remote or san-francisco.")
    ap.add_argument("--max-pages", type=int, default=10)
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    # --role omitted (None) -> track default; --role "" -> broad/all categories.
    role = args.role if args.role is not None else TRACK_DEFAULT_ROLE.get(args.track or "", "software-engineer")
    adapter = ApifyYCJobsAdapter(
        role=role,
        location=args.location,
        max_pages=args.max_pages,
        max_results=args.limit,
        track_hint=args.track or "",
        search_query=args.search_query,
    )
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [],
        locations=[args.location] if args.location else [],
        limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (apify_yc_jobs): {len(new)} new signals -> outputs/signals.csv")
