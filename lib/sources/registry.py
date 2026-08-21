"""
Source registry for the multi-source sweep. Adding a source is: write its adapter, then
add one entry to _FACTORIES. The orchestrator and gates never change.
"""
from lib.sources.ashby_jobs import AshbyJobsAdapter, union_keyword
from lib.sources.jobspy import JobSpyAdapter, search_term_for, DEFAULT_TRACKS
from lib.sources.apify_yc_jobs import ApifyYCJobsAdapter
from lib.sources.yc_waas import WaaSAdapter
from lib.sources.apify_linkedin import LinkedInApifyAdapter, SEARCH_TERMS_BY_TRACK, EXPERIENCE

# YC scrapes via Algolia, which AND-matches query words and honors no boolean operators, so
# the old "A OR B OR C" string mis-fired as one big AND bag and gutted recall. YC exposes no
# per-job date and no sort, so we can't page "newest" either. Recall now comes from LOCATION
# scope with an empty query ("discover ALL"); precision is fully downstream (role-category
# gate → Layer 1 → Layer 2). See docs and the registry factory below.
APIFY_YC_LOCATION = "San Francisco"


def _ashby_factory(query, broad=False):
    return AshbyJobsAdapter(
        keyword=union_keyword(getattr(query, "tracks", []) or [], broad),
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        track_hint="",  # both-track sweep; Layer 2 assigns the track
    )


def _jobspy_factory(query, broad=False):
    tracks = getattr(query, "tracks", []) or DEFAULT_TRACKS
    return JobSpyAdapter(
        search_terms=[search_term_for(t, broad) for t in tracks],
        title_regex=None,                       # recall-first: precision is downstream
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        linkedin_fetch_description=True,        # sweep default: LinkedIn rows carry a JD so
                                                # Layer 1/2 can judge them (slower; block-prone)
    )


def _apify_yc_factory(query, broad=False):
    # Location-only broad pull: empty search_query = discover ALL SF YC jobs; all categories.
    # Precision is downstream (role-category gate → Layer 1 → Layer 2), not at the scrape.
    return ApifyYCJobsAdapter(
        role="",                                 # all categories; role-category gate scopes function
        search_query="",                         # broad: no keyword gate
        location=APIFY_YC_LOCATION,
        max_pages=60,                            # enough pages to reach ~800 results
        max_results=getattr(query, "limit", None),
        track_hint="",                           # both-track sweep; Layer 2 assigns the track
    )


def _waas_factory(query, broad=False):
    # Full-coverage YC discovery: yc-oss/api hiring list + public company-page JSON. No actor,
    # no search cap, no auth. `limit` caps hiring companies scanned (omit for all ~1,500).
    return WaaSAdapter(max_companies=getattr(query, "limit", None))


def _apify_linkedin_factory(query, broad=False):
    # LinkedIn via the valig Apify actor: full JD, up to 1,000/term-run. Per-track term lists;
    # early-career experience levels at the source (Layer 1 would cut senior anyway).
    tracks = getattr(query, "tracks", []) or list(SEARCH_TERMS_BY_TRACK)
    terms = [t for tr in tracks for t in SEARCH_TERMS_BY_TRACK.get(tr, [])]
    return LinkedInApifyAdapter(
        search_terms=terms,
        location_specs=[
            {"location": "San Francisco Bay Area", "remote": None},   # SF: on-site + hybrid + remote
            {"location": "United States", "remote": ["2"]},           # remote-anywhere (US)
        ],
        experience_levels=[EXPERIENCE["internship"], EXPERIENCE["entry"], EXPERIENCE["associate"]],
        hours_old=getattr(query, "hours_old", 168),
        limit=getattr(query, "limit", 200),
        track_hint="",
    )


_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    "jobspy": _jobspy_factory,
    "apify_yc_jobs": _apify_yc_factory,
    "yc_waas": _waas_factory,
    "apify_linkedin": _apify_linkedin_factory,
    # add future sources here: "greenhouse": _greenhouse_factory, ...
}

ENABLED_SOURCES = ["ashby_jobs"]  # jobspy is registered but prove-first: run via --sources jobspy


def build_adapters(query, sources=None, broad=False):
    """Return configured adapter instances for the requested sources (default: enabled)."""
    names = sources or ENABLED_SOURCES
    unknown = [n for n in names if n not in _FACTORIES]
    if unknown:
        raise ValueError(f"unknown source(s): {unknown}; known: {sorted(_FACTORIES)}")
    return [_FACTORIES[n](query, broad) for n in names]
