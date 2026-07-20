"""
Stage-1 sweep presets. A preset is a *frozen* find_roles configuration whose ONLY open
knob is `hours_old` (the recency window). Everything else — which sources, tracks, breadth,
cap — is baked in. Each preset is independently runnable (`run_preset(name, hours_old)`),
and `all` composes every source into one candidates.csv. The per-source adapter CLIs and
`find_roles` remain usable on their own; presets are a thin naming layer over the same engine.
"""
from dataclasses import dataclass, field

from lib.discovery import run_discovery
from lib.find_roles import run_find_roles

BOTH = ["ai_eng", "gtm_eng"]


@dataclass(frozen=True)
class Preset:
    sources: list                    # source names from the registry _FACTORIES
    tracks: list = field(default_factory=lambda: list(BOTH))
    broad: bool = False
    limit: int = 100                 # freshest-N cap per source


PRESETS = {
    # one-sweep-everything: Ashby + JobSpy (LinkedIn JDs enriched by default) + apify_yc
    "all":    Preset(sources=["ashby_jobs", "jobspy", "apify_yc_jobs"], limit=200),
    # single-source sweeps (same config, run one board family on its own)
    "ashby":  Preset(sources=["ashby_jobs"]),
    "jobspy": Preset(sources=["jobspy"]),
    "yc":     Preset(sources=["apify_yc_jobs"]),
}


def run_preset(name, hours_old=168, since=None, new_only=False,
               discover=run_discovery, signals_path=None, out_dir=None):
    """Run a named preset. `hours_old` is the recency window; `since`/`new_only` optionally
    restrict candidates to a capture batch (for a fresh Layer-2 pass). Returns (path, n).

    `signals_path`/`out_dir` are injectable for tests; production uses the defaults.
    """
    if name not in PRESETS:
        raise ValueError(f"unknown preset '{name}'; known: {sorted(PRESETS)}")
    p = PRESETS[name]
    kw = {}
    if signals_path is not None:
        kw["signals_path"] = signals_path
    if out_dir is not None:
        kw["out_dir"] = out_dir
    return run_find_roles(
        sources=list(p.sources), tracks=list(p.tracks), broad=p.broad,
        limit=p.limit, hours_old=hours_old, location_mode="both",
        since=since, new_only=new_only, discover=discover, **kw,
    )
