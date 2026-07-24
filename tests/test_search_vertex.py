from lib import search


def test_vertex_search_normalizes_hits(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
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


def test_vertex_search_returns_empty_when_unconfigured(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    called = []
    monkeypatch.setattr(search, "_raw_vertex_search", lambda q: called.append(q) or [])
    assert search.vertex_search("Acme AI", "Dana Lee") == {}
    assert called == []      # no live search attempted without creds


def test_founder_queries_person_and_company():
    qs = search._founder_queries("Acme AI", "Dana Lee")
    assert len(qs) == 2
    person_q, company_q = qs
    assert "Dana Lee" in person_q
    assert "x.com" in person_q and "linkedin" in person_q      # web/X targeting, no scraper
    assert "Acme AI" in company_q
    assert "funding" in company_q or "launch" in company_q      # company-event targeting


def test_founder_queries_skips_person_when_absent():
    qs = search._founder_queries("Acme AI", "")
    assert len(qs) == 1
    assert "Acme AI" in qs[0]


def test_search_founder_merges_and_dedupes():
    calls = []

    def fake_raw(query):
        calls.append(query)
        # person query returns a post; company query repeats it + adds one new hit
        if "x.com" in query:
            return [{"title": "Dana on evals", "snippet": "evals are broken",
                     "url": "https://x.com/dana/1"}]
        return [{"title": "Dana on evals", "snippet": "dup", "url": "https://x.com/dana/1"},
                {"title": "Acme raises seed", "snippet": "", "url": "https://tc.com/acme"}]

    hits = search._search_founder("Acme AI", "Dana Lee", fake_raw)
    assert len(calls) == 2                                   # both queries ran
    urls = [h["url"] for h in hits]
    assert urls == ["https://x.com/dana/1", "https://tc.com/acme"]   # deduped, order preserved


def test_search_founder_caps_at_eight():
    def fake_raw(query):
        return [{"title": f"t{i}", "snippet": "", "url": f"https://e/{query[:3]}/{i}"}
                for i in range(6)]

    hits = search._search_founder("Acme", "Dana", fake_raw)   # 2 queries * 6 = 12 unique
    assert len(hits) == 8


def test_resolve_search_picks_vertex_when_configured(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    assert search.resolve_search() is search.vertex_search


def test_resolve_search_falls_back_to_noop(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    assert search.resolve_search() is search.noop_search


def test_resolve_search_offline_by_default_in_tests():
    # No env management here on purpose: the autouse _no_vertex_creds guard (tests/conftest.py) must
    # make the baseline creds-free, so resolve_search() is offline even when the developer's .env
    # holds VERTEX_* creds. This test fails if that guard is removed and creds leak in.
    assert search.resolve_search() is search.noop_search


def test_web_posts_role_scoped_and_mapped(monkeypatch):
    monkeypatch.setenv("VERTEX_PROJECT_ID", "p")
    monkeypatch.setenv("VERTEX_ENGINE_ID", "e")
    seen = []
    def fake_raw(q):
        seen.append(q)
        return [{"title": "t", "snippet": f"snippet for {q[:12]}", "url": f"https://e/{len(seen)}"}]
    from lib.enrich.posts import Post
    posts = search.web_posts("Acme AI", ["outbound scaling", "lead routing"], search=fake_raw)
    assert all(isinstance(p, Post) and p.source == "web" for p in posts)
    assert any("outbound scaling" in q for q in seen)         # themes scope the queries
    assert len({p.url for p in posts}) == len(posts)          # deduped by url


def test_web_posts_unconfigured_returns_empty(monkeypatch):
    monkeypatch.delenv("VERTEX_PROJECT_ID", raising=False)
    monkeypatch.delenv("VERTEX_ENGINE_ID", raising=False)
    called = []
    assert search.web_posts("Acme", ["t"], search=lambda q: called.append(q) or []) == []
    assert called == []
