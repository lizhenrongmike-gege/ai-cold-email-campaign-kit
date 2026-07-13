"""
Ashby all-companies source adapter. Runs a maintained Apify actor that auto-discovers
every company using Ashby and title-searches across them, emitting role-level
HiringSignal records. Structural twin of lib/sources/apify_yc_jobs.py.

CLI:
    python3 -m lib.sources.ashby_jobs --track ai_eng --location "san francisco|remote" --limit 50
    python3 -m lib.sources.ashby_jobs --track gtm_eng --remote --limit 50
    python3 -m lib.sources.ashby_jobs --track ai_eng --broad --limit 100
    python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
"""
import argparse
import os
from datetime import date

from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery
from lib.discovery import run_discovery
from lib.sources._apify import run_actor

load_dotenv()

APIFY_ACTOR_ID = "deadlyaccurate~ashby-jobs-scraper"

TRACK_DEFAULT_KEYWORD = {
    "ai_eng": (
        r"\bAI\b|artificial intelligence|\bML\b|machine learning|\bLLM\b|"
        r"gen.?ai|agentic|\bagent\b|applied ai|forward deployed|\bFDE\b"
    ),
    "gtm_eng": (
        r"gtm|go.?to.?market|growth|revops|rev ops|revenue operations|"
        r"sales engineer|solutions engineer|developer relations|devrel|"
        r"developer advocate|lifecycle|demand gen"
    ),
}

BROAD_SUFFIX = {
    "ai_eng": (
        r"|founding engineer|member of technical staff|\bMTS\b|"
        r"solutions engineer|full.?stack|software engineer"
    ),
    "gtm_eng": (
        r"|product manager|\bPM\b|marketing|business development|\bBDR\b|\bSDR\b"
    ),
}


def _str(value):
    return "" if value is None else str(value)


def _date_prefix(value):
    return _str(value)[:10] if value else ""


def build_keyword(track, title, broad):
    """Resolve the actor keywordFilter regex.

    --title overrides everything. Otherwise use the track default, optionally
    appended with the broader (noisier) alternation when broad=True.
    """
    if title:
        return title
    base = TRACK_DEFAULT_KEYWORD.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


class AshbyJobsAdapter:
    name = "ashby_jobs"

    def __init__(self, keyword="", location="", remote_only=False, max_companies=0,
                 max_results=None, captured_date=None, track_hint="", token=None,
                 actor_id=APIFY_ACTOR_ID):
        self.keyword = keyword
        self.location = location
        self.remote_only = remote_only
        self.max_companies = max_companies
        self.max_results = max_results
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.token = token or os.getenv("APIFY_API_TOKEN", "")
        self.actor_id = actor_id

    @staticmethod
    def normalize(rec, captured_date, track_hint=""):
        location = _str(rec.get("location")) or ", ".join(
            p for p in [rec.get("city"), rec.get("region"), rec.get("country")] if p
        )
        is_remote_val = rec.get("isRemote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            rec.get("companySlug"),
            rec.get("department"),
            rec.get("team"),
            rec.get("workplaceType"),
            rec.get("secondaryLocations"),
            rec.get("jobId"),
        ] if p)
        return HiringSignal(
            source="ashby_jobs",
            signal_type="job_posting",
            company=_str(rec.get("company")),
            signal_url=_str(rec.get("jobUrl") or rec.get("applyUrl")),
            captured_date=captured_date,
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=location,
            is_remote=is_remote,
            date_posted=_date_prefix(rec.get("publishedAt")),
            job_type=_str(rec.get("employmentType")),
            salary=_str(rec.get("compensationTierSummary")),
            description=_str(rec.get("description")),
            raw_notes=raw_notes,
        )

    def _run_actor(self, run_input):
        return run_actor(self.actor_id, run_input, self.token)

    def fetch(self, query):
        limit = self.max_results or getattr(query, "limit", 100)
        run_input = {
            "mode": "search",
            "keywordFilter": self.keyword,
            "includeDescriptions": True,
            "includeCompensation": True,
            "outputFormat": "unified",
        }
        if self.location:
            run_input["locationFilter"] = self.location
        if self.remote_only:
            run_input["remoteOnly"] = True
        if self.max_companies:
            run_input["maxCompanies"] = self.max_companies
        rows = self._run_actor(run_input)
        return [
            self.normalize(r, self.captured_date, self.track_hint)
            for r in rows[:limit]
        ]
