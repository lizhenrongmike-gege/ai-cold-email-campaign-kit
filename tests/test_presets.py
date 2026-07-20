import pytest

import lib.presets as presets
from lib.presets import PRESETS, run_preset, Preset


def test_all_preset_composes_every_source():
    assert PRESETS["all"].sources == ["ashby_jobs", "jobspy", "apify_yc_jobs"]


def test_single_source_presets_exist():
    assert PRESETS["ashby"].sources == ["ashby_jobs"]
    assert PRESETS["jobspy"].sources == ["jobspy"]
    assert PRESETS["yc"].sources == ["apify_yc_jobs"]


def test_every_preset_is_fully_specified():
    # a preset must bake sources + tracks; hours_old is the only thing left open
    for name, p in PRESETS.items():
        assert isinstance(p, Preset) and p.sources and p.tracks, name


def test_run_preset_maps_all_to_run_find_roles(monkeypatch):
    captured = {}
    monkeypatch.setattr(presets, "run_find_roles",
                        lambda **kw: captured.update(kw) or ("candidates.csv", 0))
    run_preset("all", hours_old=72)
    assert captured["sources"] == ["ashby_jobs", "jobspy", "apify_yc_jobs"]
    assert captured["tracks"] == ["ai_eng", "gtm_eng"]
    assert captured["hours_old"] == 72
    assert captured["location_mode"] == "both"


def test_run_preset_yc_only_and_hours_passthrough(monkeypatch):
    captured = {}
    monkeypatch.setattr(presets, "run_find_roles",
                        lambda **kw: captured.update(kw) or ("candidates.csv", 0))
    run_preset("yc", hours_old=168)
    assert captured["sources"] == ["apify_yc_jobs"] and captured["hours_old"] == 168


def test_run_preset_unknown_raises():
    with pytest.raises(ValueError):
        run_preset("nope", hours_old=24)


def test_run_preset_passes_since_and_new_only(monkeypatch):
    captured = {}
    monkeypatch.setattr(presets, "run_find_roles",
                        lambda **kw: captured.update(kw) or ("candidates.csv", 0))
    run_preset("all", hours_old=72, since="2026-07-19", new_only=True)
    assert captured["since"] == "2026-07-19"
    assert captured["new_only"] is True


def test_run_preset_routes_via_registry_without_network(tmp_path):
    # end-to-end through the real registry+sweep (builds all 3 real adapters), but with an
    # injected discover so no adapter.fetch / network / Apify call happens.
    import csv
    from lib.contract import COLUMNS
    sig = tmp_path / "signals.csv"
    with open(sig, "w", newline="") as f:
        csv.DictWriter(f, fieldnames=COLUMNS).writeheader()

    seen = []

    def fake_discover(adapter, query, captured_date):
        seen.append(adapter.name)
        return []

    run_preset("all", hours_old=72, discover=fake_discover,
               signals_path=str(sig), out_dir=str(tmp_path))
    assert seen == ["ashby_jobs", "jobspy", "apify_yc_jobs"]
