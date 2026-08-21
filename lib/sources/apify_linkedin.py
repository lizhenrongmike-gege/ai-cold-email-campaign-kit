"""
Apify LinkedIn Jobs source adapter (valig/linkedin-jobs-scraper).

Why this over the JobSpy LinkedIn path: JobSpy scrapes LinkedIn's guest search ~25 rows per
query and is heavily throttled; this maintained actor returns up to **1,000 per run WITH the
full JD**, and filters by `experienceLevel` and `datePosted` at the source. Recall comes from a
per-track LIST of search terms — each term is its own run (its own 1,000), unioned + deduped —
the same many-shallow-searches strategy that beats one capped query.

Costs Apify credits (~$0.3 / 1,000 jobs); needs `APIFY_API_TOKEN`. Full JD means these rows need
no LinkedIn-guest backfill downstream.

CLI:
    python3 -m lib.sources.apify_linkedin --track ai_eng --location "San Francisco Bay Area" --limit 200
"""
import argparse
import os
import re
from datetime import date

from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery
from lib.sources._apify import run_actor

load_dotenv()

APIFY_ACTOR_ID = "valig~linkedin-jobs-scraper"

# Per-track search terms. Each is a SEPARATE run (its own up-to-1,000), unioned — so coverage is
# (#terms) x limit, not one capped query. `datePosted`/`experienceLevel` filter at the source.
SEARCH_TERMS_BY_TRACK = {
    # ai_eng pared to the one term the user is confident in — "AI automation". Dropped
    # "Agent Engineer" (was "AI engineer") and "applied AI": they heavily overlapped each
    # other (~56% intra-track dupes) and pulled LLM/RAG-core roles that aren't the target.
    "ai_eng": ["AI automation"],
    "gtm_eng": ["GTM engineer", "growth engineer", "revenue operations", "sales engineer"],
}
EXPERIENCE = {"internship": "1", "entry": "2", "associate": "3",
              "mid_senior": "4", "director": "5", "executive": "6"}
REMOTE = {"onsite": "1", "remote": "2", "hybrid": "3"}
_TAG_RE = re.compile(r"<[^>]+>")


def _str(value):
    return "" if value is None else str(value)


def date_posted_param(hours_old):
    """Map an hours window to the actor's datePosted enum (24h / week / month)."""
    if hours_old <= 24:
        return "r86400"
    if hours_old <= 168:
        return "r604800"
    return "r2592000"


def _description(rec):
    text = rec.get("description") or rec.get("descriptionText") or rec.get("jobDescription")
    if not text:
        html = rec.get("descriptionHtml") or rec.get("descriptionHTML") or ""
        text = _TAG_RE.sub(" ", html)
    return _str(text).strip()


class LinkedInApifyAdapter:
    name = "apify_linkedin"

    def __init__(self, search_terms, location_specs=None, experience_levels=None,
                 hours_old=168, limit=200, track_hint="", captured_date=None,
                 token=None, actor_id=APIFY_ACTOR_ID):
        self.search_terms = list(search_terms)
        # each spec = {"location": str, "remote": [REMOTE codes] or None}. Multiple specs are run
        # per term and unioned — e.g. SF (any workplace) + US-remote. Default: SF, any workplace.
        self.location_specs = location_specs or [{"location": "San Francisco Bay Area", "remote": None}]
        self.experience_levels = experience_levels  # list of EXPERIENCE codes, or None (any)
        self.hours_old = hours_old
        self.limit = min(limit or 200, 1000)        # actor caps at 1,000 per run
        self.track_hint = track_hint
        self.captured_date = captured_date or date.today().isoformat()
        self.token = token or os.getenv("APIFY_API_TOKEN", "")
        self.actor_id = actor_id

    @staticmethod
    def normalize(rec, captured_date, track_hint=""):
        location = _str(rec.get("location") or rec.get("companyLocation"))
        recruiter = _str(rec.get("recruiterName") or rec.get("jobPosterName"))
        raw_notes = " | ".join(p for p in [
            _str(rec.get("experienceLevel") or rec.get("seniorityLevel")),
            _str(rec.get("sector") or (", ".join(rec["industries"]) if isinstance(rec.get("industries"), list) else rec.get("industries"))),
            _str(rec.get("applicationsCount") or rec.get("applicantsCount")),
        ] if p)
        posted = _str(rec.get("postedAt") or rec.get("postedDate")
                      or rec.get("publishedAt") or rec.get("postedTime"))[:10]
        return HiringSignal(
            source="apify_linkedin",
            signal_type="job_posting",
            company=_str(rec.get("companyName") or rec.get("company")),
            signal_url=_str(rec.get("url") or rec.get("jobUrl") or rec.get("link") or rec.get("applyUrl")),
            captured_date=captured_date,
            # only a real company website is a usable domain; valig's companyUrl is a LinkedIn
            # URL, so leave domain blank (Apollo then enriches by company name, not linkedin.com).
            domain=registrable_domain(_str(rec.get("companyWebsite") or rec.get("website"))),
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=location,
            is_remote="true" if "remote" in location.lower() else ("false" if location else ""),
            # actor already constrained to the datePosted window, so a known-recent row with no
            # parseable date falls back to capture time (mirrors the jobspy adapter).
            date_posted=posted or captured_date,
            job_type=_str(rec.get("contractType") or rec.get("employmentType") or rec.get("workType")),
            salary=_str(rec.get("salary") or rec.get("salaryRange") or rec.get("salaryInfo")),
            description=_description(rec),
            headcount=_str(rec.get("companyEmployeesCount") or rec.get("companyNumEmployees")),
            people=recruiter,
            contact_name=recruiter,                         # recruiter/job-poster = ready contact
            contact_linkedin=_str(rec.get("recruiterUrl") or rec.get("jobPosterProfileUrl")),
            contact_role="recruiter" if recruiter else "",
            raw_notes=raw_notes,
        )

    def _run(self, term, spec):
        run_input = {"title": term, "limit": self.limit,
                     "datePosted": date_posted_param(self.hours_old)}
        if spec.get("location"):
            run_input["location"] = spec["location"]
        if spec.get("remote"):
            run_input["remote"] = list(spec["remote"])
        if self.experience_levels:
            run_input["experienceLevel"] = list(self.experience_levels)
        return run_actor(self.actor_id, run_input, self.token)

    def fetch(self, query):
        hours_old = getattr(query, "hours_old", self.hours_old)
        self.hours_old = hours_old
        seen, signals = set(), []
        for term in self.search_terms:
            for spec in self.location_specs:            # e.g. SF (any workplace) + US-remote
                remote_only = "2" in (spec.get("remote") or [])
                for rec in self._run(term, spec):
                    sig = self.normalize(rec, self.captured_date, self.track_hint)
                    if remote_only:                     # matched LinkedIn's Remote filter — flag it
                        sig.is_remote = "true"          # even when valig reports a city location
                    key = sig.signal_url or (sig.company, sig.title)
                    if key in seen:
                        continue
                    seen.add(key)
                    signals.append(sig)
        return signals


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull LinkedIn jobs via the valig Apify actor (full JD) -> outputs/signals.csv")
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"], default=None,
                    help="Per-track search terms + track_hint. Omit to sweep both tracks.")
    ap.add_argument("--search-term", default=None, help="Override with a single search term.")
    ap.add_argument("--location", default="San Francisco Bay Area", help="SF-pass location.")
    ap.add_argument("--sf-only", action="store_true", help="Skip the US-remote pass (SF only).")
    ap.add_argument("--experience", default="internship,entry,associate",
                    help="Comma list: internship,entry,associate,mid_senior,director,executive.")
    ap.add_argument("--hours-old", type=int, default=168)
    ap.add_argument("--limit", type=int, default=200, help="Max results per term-run (<=1000).")
    args = ap.parse_args()

    tracks = [args.track] if args.track else ["ai_eng", "gtm_eng"]
    terms = [args.search_term] if args.search_term else \
        [t for tr in tracks for t in SEARCH_TERMS_BY_TRACK.get(tr, [])]
    exp = [EXPERIENCE[x.strip()] for x in args.experience.split(",") if x.strip() in EXPERIENCE] or None
    # SF (any workplace) + US-remote, unioned — the default comprehensive LinkedIn footprint.
    specs = [{"location": args.location, "remote": None},
             {"location": "United States", "remote": [REMOTE["remote"]]}]
    if args.sf_only:
        specs = specs[:1]
    adapter = LinkedInApifyAdapter(
        search_terms=terms, location_specs=specs, experience_levels=exp,
        hours_old=args.hours_old, limit=args.limit, track_hint=args.track or "")
    query = DiscoveryQuery(tracks=tracks, locations=[], hours_old=args.hours_old, limit=args.limit)
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (apify_linkedin): {len(new)} new signals -> outputs/signals.csv")
