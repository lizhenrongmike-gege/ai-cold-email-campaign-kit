from lib import search


def test_vertex_search_normalizes_hits(monkeypatch):
    # Fake the discoveryengine search + the Haiku extractor so no live calls happen.
    def _fake_raw_search(query):
        return [{"title": "Dana on evals", "snippet": "flaky agent evals are hard",
                 "url": "https://x.com/danalee/status/1"}]

    def _fake_extract(company, person, hits, client=None):
        return {"person_recent_signal": "posted on flaky agent evals",
                "sources": {"person_recent_signal": hits[0]["url"]}}

    monkeypatch.setattr(search, "_raw_vertex_search", _fake_raw_search)
    monkeypatch.setattr(search, "_extract_enrichment", _fake_extract)
    out = search.vertex_search("Acme AI", "Dana Lee")
    assert out["person_recent_signal"] == "posted on flaky agent evals"
    assert out["sources"]["person_recent_signal"].startswith("https://x.com")
