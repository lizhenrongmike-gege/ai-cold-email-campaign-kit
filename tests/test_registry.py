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


def test_jobspy_sweep_default_enriches_linkedin():
    [ad] = build_adapters(_q(["ai_eng"]), sources=["jobspy"])
    assert ad.linkedin_fetch_description is True   # sweep/preset default pulls LinkedIn JDs


def test_build_apify_yc_adapter():
    [ad] = build_adapters(_q(["ai_eng", "gtm_eng"]), sources=["apify_yc_jobs"])
    assert ad.name == "apify_yc_jobs"          # factory registered; builds without a live Apify call


def test_build_all_three_sources():
    names = [a.name for a in build_adapters(_q(["ai_eng"]),
                                            sources=["ashby_jobs", "jobspy", "apify_yc_jobs"])]
    assert names == ["ashby_jobs", "jobspy", "apify_yc_jobs"]


def test_build_jobspy_adapter_both_tracks_recall_first():
    [ad] = build_adapters(_q(["ai_eng", "gtm_eng"]), sources=["jobspy"])
    assert ad.name == "jobspy"
    assert len(ad.search_terms) == 2                         # both tracks resolved
    assert ad.title_pattern is None                          # title filter off by default


def test_jobspy_not_in_default_enabled_sources():
    assert "jobspy" not in ENABLED_SOURCES                   # prove-first


def test_registry_imports_without_python_jobspy():
    # Structural guarantee: importing the registry must not require the PyPI package.
    import importlib
    import lib.sources.registry as reg
    importlib.reload(reg)
    assert "jobspy" in reg._FACTORIES


def test_sweep_routes_to_jobspy_without_network():
    # Mirror test_find_roles: --sources jobspy builds + runs the adapter via the
    # registry through an injected discover (no scrape_jobs, no network).
    from lib.find_roles import sweep
    seen = []

    def fake_discover(adapter, query, captured_date):
        seen.append(adapter.name)
        return []

    sweep(_q(["ai_eng"]), sources=["jobspy"], broad=False, discover=fake_discover)
    assert seen == ["jobspy"]
