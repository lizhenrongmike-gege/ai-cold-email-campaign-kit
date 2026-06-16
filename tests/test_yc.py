import json
from pathlib import Path
from lib.contract import compute_dedupe_key
from lib.sources.yc import YCAdapter

_FIX = Path(__file__).parent / "fixtures" / "yc_sample.json"


def test_normalize_maps_yc_oss_fields():
    rec = {"name": "Stormy", "slug": "stormy", "website": "https://stormy.ai",
           "batch": "Summer 2025", "team_size": 5, "all_locations": "San Francisco, CA, USA",
           "one_liner": "AI social marketing", "long_description": "Stormy builds ...",
           "isHiring": True, "url": "https://www.ycombinator.com/companies/stormy",
           "tags": ["AI", "Marketing"]}
    s = YCAdapter.normalize(rec, "2026-06-16")
    assert s.source == "yc" and s.signal_type == "yc_batch_listing"
    assert s.company == "Stormy" and s.domain == "stormy.ai"
    assert s.location == "San Francisco, CA, USA" and s.headcount == "5"
    assert s.signal_url == "https://www.ycombinator.com/companies/stormy"
    assert "Summer 2025" in s.raw_notes and "hiring" in s.raw_notes
    assert s.description.startswith("Stormy builds")


def test_fetch_filters_by_team_size_and_hiring(monkeypatch):
    recs = [{"name": "Small", "website": "small.ai", "team_size": 5, "isHiring": True, "slug": "small"},
            {"name": "Big", "website": "big.ai", "team_size": 80, "isHiring": True, "slug": "big"},
            {"name": "Quiet", "website": "quiet.ai", "team_size": 4, "isHiring": False, "slug": "quiet"}]
    adapter = YCAdapter("summer-2025", max_team_size=15, hiring_only=True)
    monkeypatch.setattr(adapter, "_fetch_raw", lambda: recs)

    class Q:
        limit = 50

    out = adapter.fetch(Q())
    assert [s.company for s in out] == ["Small"]


def test_normalize_over_fixture_yields_yc_signals():
    recs = json.loads(_FIX.read_text())
    sigs = [YCAdapter.normalize(r, "2026-06-16") for r in recs]
    assert sigs and all(s.signal_type == "yc_batch_listing" for s in sigs)
    for s in sigs:
        s.dedupe_key = compute_dedupe_key(s)
        assert s.dedupe_key
