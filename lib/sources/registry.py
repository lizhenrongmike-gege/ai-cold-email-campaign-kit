"""
Source registry for the multi-source sweep. Adding a source is: write its adapter, then
add one entry to _FACTORIES. The orchestrator and gates never change.
"""
from lib.sources.ashby_jobs import AshbyJobsAdapter, union_keyword
from lib.sources.jobspy import JobSpyAdapter, search_term_for, DEFAULT_TRACKS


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
    )


_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    "jobspy": _jobspy_factory,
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
