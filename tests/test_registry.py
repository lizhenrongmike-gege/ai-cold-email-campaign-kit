import pytest

from lib.contract import DiscoveryQuery
from lib.sources.registry import build_adapters, ENABLED_SOURCES


def _q(tracks):
    return DiscoveryQuery(tracks=tracks, locations=[], hours_old=168, limit=50)


def test_build_adapters_defaults_to_enabled_sources():
    adapters = build_adapters(_q(["ai_eng", "gtm_eng"]))
    assert [a.name for a in adapters] == ENABLED_SOURCES


def test_ashby_adapter_gets_both_track_union_keyword():
    adapters = build_adapters(_q(["ai_eng", "gtm_eng"]), sources=["ashby_jobs"])
    pat = adapters[0].pattern
    assert pat.search("Growth Engineer") and pat.search("Applied AI Engineer")


def test_unknown_source_raises():
    with pytest.raises(ValueError):
        build_adapters(_q(["ai_eng"]), sources=["linkedin"])
