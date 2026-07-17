"""
JobSpy multi-board source adapter. Runs the maintained `python-jobspy` library across
LinkedIn / Indeed / Google / ZipRecruiter and emits role-level HiringSignal records.

Recall-first: a comprehensive board search term per track, no client-side title filter by
default (the two-layer filter downstream is the precision layer). `python-jobspy` is
lazy-imported so a missing package never breaks the registry / other sources.

CLI:
    python3 -m lib.sources.jobspy --track ai_eng --limit 50
    python3 -m lib.sources.jobspy --sites indeed,google --limit 25
    python3 -m lib.sources.jobspy --track ai_eng --title-filter --limit 25
"""
import argparse
import re
from dataclasses import dataclass
from datetime import date

from dotenv import load_dotenv

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery
from lib.sources.ashby_jobs import union_keyword

load_dotenv()

DEFAULT_SITES = ["indeed", "google", "zip_recruiter", "linkedin"]
DEFAULT_TRACKS = ["ai_eng", "gtm_eng"]

SEARCH_TERM_BY_TRACK = {
    "ai_eng": ('"AI engineer" OR "machine learning" OR "applied AI" OR LLM OR '
               '"generative AI" OR agentic OR "AI agent" OR "forward deployed"'),
    "gtm_eng": ('"go to market" OR "growth engineer" OR "revenue operations" OR revops OR '
                '"sales engineer" OR "solutions engineer" OR "developer relations" OR '
                '"developer advocate" OR "demand generation"'),
}
BROAD_SUFFIX = {
    "ai_eng": (' OR "founding engineer" OR "member of technical staff" OR '
               '"software engineer" OR "full stack"'),
    "gtm_eng": ' OR "product manager" OR marketing OR "business development" OR BDR OR SDR',
}


@dataclass(frozen=True)
class LocationSpec:
    label: str
    location: str
    distance: int | None
    is_remote: bool | None


DEFAULT_LOCATION_SPECS = [
    LocationSpec("bay_area", "San Francisco, CA", 50, None),
    LocationSpec("remote", "United States", None, True),
]


def search_term_for(track, broad=False):
    """Resolve the comprehensive board search term for a track (+broad vocabulary)."""
    base = SEARCH_TERM_BY_TRACK.get(track or "", "")
    if broad:
        base += BROAD_SUFFIX.get(track or "", "")
    return base


def _default_scraper():
    """Lazily load python-jobspy so a missing package never breaks module import."""
    try:
        from jobspy import scrape_jobs
    except ImportError:
        raise RuntimeError(
            "python-jobspy not installed; run: pip install python-jobspy"
        ) from None
    return scrape_jobs


def _is_missing(value):
    """True for None and pandas missing markers (NaN/NaT are not equal to themselves)."""
    if value is None:
        return True
    try:
        return bool(value != value)
    except Exception:
        return False


def _clean_row(row):
    """JobSpy returns a DataFrame; to_dict fills empty cells with float('nan')/NaT, which
    are truthy and break the `.get() or ...` logic and _str below. Coerce them to None."""
    return {k: (None if _is_missing(v) else v) for k, v in row.items()}


_MD_ESCAPE_RE = re.compile(r"\\([-+*_.#()\[\]!`~>])")


def _demarkdown(text):
    """LinkedIn JDs arrive as escaped markdown (e.g. '3\\+ years', '2\\-5 yrs'). The backslash
    breaks Layer 1's experience-floor regex, so 3+/5+ YOE roles slip past the deterministic
    reject. Unescape punctuation so the gates (and the drafter) see clean text."""
    return _MD_ESCAPE_RE.sub(r"\1", text or "")


def _str(value):
    return "" if value is None else str(value)


def _date_prefix(value):
    return _str(value)[:10] if value else ""


def _salary(row):
    lo, hi = row.get("min_amount"), row.get("max_amount")
    cur = row.get("currency") or "USD"
    interval = row.get("interval")
    if lo and hi:
        base = f"{cur} {lo}-{hi}"
        return f"{base} / {interval}" if interval else base
    if lo:
        return f"{cur} {lo}+"
    return ""


class JobSpyAdapter:
    name = "jobspy"

    def __init__(self, search_terms, location_specs=None, sites=None,
                 hours_old=168, results_per_query=25, max_results=None,
                 title_regex=None, captured_date=None, track_hint="",
                 country_indeed="usa", linkedin_fetch_description=False, scraper=None):
        self.search_terms = list(search_terms)
        self.location_specs = location_specs or DEFAULT_LOCATION_SPECS
        self.sites = sites or list(DEFAULT_SITES)
        self.hours_old = hours_old
        self.results_per_query = results_per_query
        self.max_results = max_results
        self.title_pattern = re.compile(title_regex, re.I) if title_regex else None
        self.captured_date = captured_date or date.today().isoformat()
        self.track_hint = track_hint
        self.country_indeed = country_indeed
        # LinkedIn's list view has no description/date; opt into a per-job page fetch to
        # populate them (slower, more block-prone) so Layer 1/2 + recency can judge the row.
        self.linkedin_fetch_description = linkedin_fetch_description
        self._scraper = scraper  # None -> lazy scrape_jobs

    @staticmethod
    def normalize(row, captured_date, track_hint=""):
        is_remote_val = row.get("is_remote")
        is_remote = (
            "true" if is_remote_val is True
            else ("false" if is_remote_val is False else "")
        )
        raw_notes = " | ".join(_str(p) for p in [
            row.get("site"), row.get("company_industry"), row.get("id"),
        ] if p)
        return HiringSignal(
            source="jobspy",
            signal_type="job_posting",
            company=_str(row.get("company")),
            signal_url=_str(row.get("job_url_direct") or row.get("job_url")),
            captured_date=captured_date,
            domain=registrable_domain(
                row.get("company_url_direct") or row.get("company_url") or ""),
            title=_str(row.get("title")),
            track_hint=track_hint,
            location=_str(row.get("location")),
            is_remote=is_remote,
            # LinkedIn (and some boards) omit a per-row date, but scrape_jobs already
            # constrained results to `hours_old` server-side — the row IS recent. Fall back
            # to the capture date so the downstream recency gate doesn't drop a known-recent row.
            date_posted=_date_prefix(row.get("date_posted")) or captured_date,
            job_type=_str(row.get("job_type")),
            salary=_salary(row),
            description=_demarkdown(_str(row.get("description"))),
            headcount=_str(row.get("company_num_employees")),
            raw_notes=raw_notes,
        )

    def _scrape(self, **call):
        scraper = self._scraper or _default_scraper()
        return scraper(**call)

    def _scrape_combo(self, term, spec, hours_old):
        google_term = f"{term} jobs near {spec.location}" if spec.location else term
        call = dict(
            site_name=self.sites, search_term=term, google_search_term=google_term,
            location=spec.location, results_wanted=self.results_per_query,
            hours_old=hours_old, country_indeed=self.country_indeed,
            description_format="markdown",
            linkedin_fetch_description=self.linkedin_fetch_description,
        )
        if spec.distance is not None:
            call["distance"] = spec.distance
        if spec.is_remote is not None:
            call["is_remote"] = spec.is_remote
        try:
            result = self._scrape(**call)
        except Exception as e:                               # one board/combo must not fail the sweep
            print(f"[jobspy] combo failed ({spec.label}, {term[:24]}...): {e}")
            return []
        rows = result.to_dict("records") if hasattr(result, "to_dict") else list(result)
        return [_clean_row(r) for r in rows]

    def fetch(self, query):
        hours_old = getattr(query, "hours_old", self.hours_old)
        limit = self.max_results or getattr(query, "limit", 100)
        collected = []
        for term in self.search_terms:
            for spec in self.location_specs:
                collected.extend(self._scrape_combo(term, spec, hours_old))
        seen, rows = set(), []
        for r in collected:
            key = r.get("job_url") or r.get("job_url_direct") or ""
            if key and key in seen:
                continue
            seen.add(key)
            rows.append(r)
        signals = [self.normalize(r, self.captured_date, self.track_hint) for r in rows]
        if self.title_pattern:
            signals = [s for s in signals if self.title_pattern.search(s.title or "")]
        signals.sort(key=lambda s: s.date_posted, reverse=True)  # freshest first
        return signals[:limit]


def build_cli_adapter(args):
    """Wire parsed CLI args into a JobSpyAdapter (unit-testable, no network)."""
    tracks = [args.track] if args.track else DEFAULT_TRACKS
    if args.search_term:
        search_terms = [args.search_term]
    else:
        search_terms = [search_term_for(t, args.broad) for t in tracks]
    title_regex = union_keyword(tracks, args.broad) if args.title_filter else None
    sites = [s.strip() for s in args.sites.split(",") if s.strip()]
    specs = [
        LocationSpec("bay_area", "San Francisco, CA", args.distance, None),
        LocationSpec("remote", "United States", None, True),
    ]
    return JobSpyAdapter(
        search_terms=search_terms, location_specs=specs, sites=sites,
        hours_old=args.hours_old, results_per_query=args.results_per_query,
        max_results=args.limit, title_regex=title_regex,
        track_hint=args.track or "",
        linkedin_fetch_description=args.linkedin_fetch_description,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull jobs across boards via JobSpy -> outputs/signals.csv"
    )
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"], default=None,
                    help="Narrow to one profile; sets its search term + track_hint. "
                         "Omit to sweep both tracks.")
    ap.add_argument("--search-term", default=None,
                    help="Override the per-track search term(s) with a single term.")
    ap.add_argument("--sites", default=",".join(DEFAULT_SITES),
                    help="Comma list of boards (default: indeed,google,zip_recruiter,linkedin).")
    ap.add_argument("--hours-old", type=int, default=168, help="Recency window (default 168 = 7d).")
    ap.add_argument("--distance", type=int, default=50, help="Radius (mi) for the bay_area sweep.")
    ap.add_argument("--results-per-query", type=int, default=25, help="Per-quadrant recall.")
    ap.add_argument("--limit", type=int, default=50, help="Source-total cap on freshest rows.")
    ap.add_argument("--broad", action="store_true", help="Widen the board search term (Tier-B vocab).")
    ap.add_argument("--title-filter", action="store_true",
                    help="Opt into the client-side title regex net (off by default).")
    ap.add_argument("--linkedin-fetch-description", action="store_true",
                    help="Fetch each LinkedIn job page for its description + date "
                         "(slower, more block-prone). Off by default; needed for LinkedIn "
                         "rows to survive Layer 1/2 and the recency gate.")
    args = ap.parse_args()

    adapter = build_cli_adapter(args)
    query = DiscoveryQuery(
        tracks=[args.track] if args.track else [], locations=[],
        hours_old=args.hours_old, limit=args.limit,
    )
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (jobspy): {len(new)} new signals -> outputs/signals.csv")
