"""
Source registry for the multi-source sweep. Adding a source is: write its adapter, then
add one entry to _FACTORIES. The orchestrator and gates never change.
"""
from lib.sources.ashby_jobs import AshbyJobsAdapter, union_keyword


def _ashby_factory(query, broad=False):
    return AshbyJobsAdapter(
        keyword=union_keyword(getattr(query, "tracks", []) or [], broad),
        hours_old=getattr(query, "hours_old", 168),
        max_results=getattr(query, "limit", None),
        track_hint="",  # both-track sweep; Layer 2 assigns the track
    )


_FACTORIES = {
    "ashby_jobs": _ashby_factory,
    # add future sources here: "jobspy": _jobspy_factory, "linkedin": _linkedin_factory, ...
}

ENABLED_SOURCES = ["ashby_jobs"]


def build_adapters(query, sources=None, broad=False):
    """Return configured adapter instances for the requested sources (default: enabled)."""
    names = sources or ENABLED_SOURCES
    unknown = [n for n in names if n not in _FACTORIES]
    if unknown:
        raise ValueError(f"unknown source(s): {unknown}; known: {sorted(_FACTORIES)}")
    return [_FACTORIES[n](query, broad) for n in names]
