"""
Ashby all-companies source adapter. Pulls Ashby's free public posting API directly over a
maintained slug list (lib/sources/ashby_slugs), keeps recent + title-matching postings, and
emits role-level HiringSignal records. No auth, no Apify.

CLI:
    python3 -m lib.sources.ashby_jobs --track ai_eng --limit 50
    python3 -m lib.sources.ashby_jobs --track gtm_eng --hours-old 336 --limit 50
    python3 -m lib.sources.ashby_jobs --track ai_eng --broad --max-slugs 100
    python3 -m lib.sources.ashby_jobs --title "forward deployed|applied ai" --limit 50
"""
import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery
from lib.discovery import run_discovery
from lib.filters.recency import published_after
from lib.sources.ashby_slugs import load_slugs

load_dotenv()

POSTING_API = "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"

TRACK_DEFAULT_KEYWORD = {
    "ai_eng": (
        r"\bAI\b|artificial intelligence|\bML\b|machine learning|\bLLM\b|"
        r"gen.?ai|agentic|\bagent\b|applied ai|forward deployed|\bFDE\b"
    ),
    "gtm_eng": (
        r"gtm|go.?to.?market|growth|growth engineer|marketing engineer|market engineer|"
        r"revops|rev ops|revenue operations|"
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
    """Resolve the title-match regex: --title overrides; else track default (+broad suffix)."""
    if title:
        return title
    base = TRACK_DEFAULT_KEYWORD.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


def union_keyword(tracks, broad=False):
    """OR-join the default title regex across tracks (all tracks if empty)."""
    tracks = tracks or list(TRACK_DEFAULT_KEYWORD)
    parts = []
    for t in tracks:
        base = TRACK_DEFAULT_KEYWORD.get(t, "")
        if broad:
            base += BROAD_SUFFIX.get(t, "")
        if base:
            parts.append(base)
    return "|".join(parts)


class AshbyJobsAdapter:
    name = "ashby_jobs"

    def __init__(self, keyword="", hours_old=168, max_results=None, captured_date=None,
                 track_hint="", slugs=None, max_slugs=0, concurrency=16, timeout=20):
        self.pattern = re.compile(keyword, re.I) if keyword else None
        self.hours_old = hours_old
        self.max_results = max_results
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.slugs = slugs           # injectable for tests; else loaded lazily
        self.max_slugs = max_slugs
        self.concurrency = concurrency
        self.timeout = timeout

    @staticmethod
    def normalize(rec, slug, captured_date, track_hint=""):
        comp = rec.get("compensation") or {}
        is_remote_val = rec.get("isRemote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            slug,
            rec.get("department"),
            rec.get("team"),
            rec.get("workplaceType"),
            rec.get("secondaryLocations"),
            rec.get("id"),
        ] if p)
        return HiringSignal(
            source="ashby_jobs",
            signal_type="job_posting",
            company=_str(slug),
            signal_url=_str(rec.get("jobUrl") or rec.get("applyUrl")),
            captured_date=captured_date,
            title=_str(rec.get("title")),
            track_hint=track_hint,
            location=_str(rec.get("location")),
            is_remote=is_remote,
            date_posted=_date_prefix(rec.get("publishedAt")),
            job_type=_str(rec.get("employmentType")),
            salary=_str(
                comp.get("compensationTierSummary")
                or comp.get("scrapeableCompensationSalarySummary")
            ),
            description=_str(rec.get("descriptionPlain")),
            raw_notes=raw_notes,
        )

    def _fetch_board(self, slug):
        """Return (slug, jobs_list). Any failure -> (slug, [])."""
        url = POSTING_API.format(slug=slug)
        try:
            r = requests.get(url, timeout=self.timeout)
            if r.status_code != 200:
                return slug, []
            return slug, (r.json().get("jobs") or [])
        except Exception:
            return slug, []

    def fetch(self, query):
        hours_old = getattr(query, "hours_old", self.hours_old)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_old)
        limit = self.max_results or getattr(query, "limit", 100)
        slugs = self.slugs if self.slugs is not None else load_slugs()
        if self.max_slugs:
            slugs = slugs[:self.max_slugs]
        with ThreadPoolExecutor(max_workers=self.concurrency) as ex:
            board_results = list(ex.map(self._fetch_board, slugs))
        out = []
        for slug, jobs in board_results:
            for rec in jobs:
                if not rec.get("isListed", True):
                    continue
                if not published_after(_str(rec.get("publishedAt")), cutoff):
                    continue
                if self.pattern and not self.pattern.search(_str(rec.get("title"))):
                    continue
                out.append(self.normalize(rec, slug, self.captured_date, self.track_hint))
        out.sort(key=lambda s: s.date_posted, reverse=True)  # freshest first, not alphabetical
        return out[:limit]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull Ashby jobs across all companies via the public API -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"],
                    help="Project track; sets the default title regex and track_hint.")
    ap.add_argument("--title", default=None,
                    help="Override regex matched against the job title (overrides the track default).")
    ap.add_argument("--broad", action="store_true",
                    help="Append the wider (noisier) title alternation to the track default.")
    ap.add_argument("--hours-old", type=int, default=168,
                    help="Recency window in hours (default 168 = 7 days).")
    ap.add_argument("--max-slugs", type=int, default=0,
                    help="Cap boards fetched (0 = all ~3,161); use for quick/test runs.")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    keyword = build_keyword(args.track, args.title, args.broad)
    if not keyword:
        ap.error("no keyword: pass --track ai_eng|gtm_eng or --title <regex>.")

    adapter = AshbyJobsAdapter(
        keyword=keyword,
        hours_old=args.hours_old,
        max_results=args.limit,
        track_hint=args.track or "",
        max_slugs=args.max_slugs,
    )
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [],
        locations=[],
        hours_old=args.hours_old,
        limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (ashby_jobs): {len(new)} new signals -> outputs/signals.csv")
