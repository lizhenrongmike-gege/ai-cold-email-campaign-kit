"""
Source registry for the multi-source sweep. Adding a source is: write its adapter, then
add one entry to _FACTORIES. The orchestrator and gates never change.
"""
from lib.sources.ashby_jobs import AshbyJobsAdapter, union_keyword
from lib.sources.jobspy import JobSpyAdapter, search_term_for, DEFAULT_TRACKS
from lib.sources.apify_yc_jobs import ApifyYCJobsAdapter

# Both-track YC keyword sweep (recall-first): a wide relevance search across all YC
# categories; Layer 1/2 do the precision. Tune on a live calibration run (costs Apify credits).
APIFY_YC_SWEEP_QUERY = "AI agent OR machine learning OR growth OR go to market"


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
    return ApifyYCJobsAdapter(
        role="",                                 # all YC categories; search_query drives relevance
        search_query=APIFY_YC_SWEEP_QUERY,
        max_results=getattr(query, "limit", None),
        track_hint="",                           # both-track sweep; Layer 2 assigns the track
    )


_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    "jobspy": _jobspy_factory,
    "apify_yc_jobs": _apify_yc_factory,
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
