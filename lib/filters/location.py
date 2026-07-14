"""
Deterministic, source-agnostic location gate for the role finder. Coarse by design;
Layer 2 refines fuzzy cases (e.g. non-US remote).
"""
import re

_SF_RE = re.compile(
    r"san francisco|\bsf\b|bay area|palo alto|south bay|mountain view|"
    r"menlo park|sunnyvale|santa clara|san jose|cupertino|redwood city|"
    r"san mateo|los altos|foster city|"
    # East Bay + remaining peninsula hubs within the 50mi bay_area fetch radius
    r"oakland|berkeley|emeryville|alameda|fremont|hayward|milpitas|"
    r"daly city|san bruno|millbrae|burlingame|campbell|los gatos",
    re.I,
)


def _is_remote(signal):
    return (signal.is_remote or "").strip().lower() == "true"


def _is_sf(signal):
    return bool(_SF_RE.search(signal.location or ""))


def matches_location(signal, mode="both"):
    """True if the signal passes the location gate for `mode` (both|remote|sf)."""
    if mode == "remote":
        return _is_remote(signal)
    if mode == "sf":
        return _is_sf(signal)
    return _is_remote(signal) or _is_sf(signal)  # both
