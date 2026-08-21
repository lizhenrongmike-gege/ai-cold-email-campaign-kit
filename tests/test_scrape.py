from lib.enrich.posts import Post
from lib.enrich.scrape import scrape_linkedin_posts


def _fake_run(actor_id, run_input, token):
    # shape mirrors a typical LinkedIn-post actor dataset item; defensive mapping must handle it
    return [
        {"text": "we're wiring Salesforce + Ramp into one system", "authorName": "John Glasgow",
         "postedAtISO": "2026-01-10", "url": "https://linkedin.com/posts/jg_abc"},
        {"postText": "hiring a GTM engineer", "author": {"name": "John Glasgow"},
         "date": "2026-01-05", "postUrl": "https://linkedin.com/posts/jg_def"},
    ]


def test_scrape_maps_and_tags_source():
    posts = scrape_linkedin_posts("https://linkedin.com/company/campfire", "company",
                                  token="t", run=_fake_run, limit=10)
    assert len(posts) == 2 and all(isinstance(p, Post) for p in posts)
    assert posts[0].source == "company_linkedin"
    assert posts[0].text.startswith("we're wiring") and posts[0].author == "John Glasgow"
    assert posts[0].url.endswith("abc") and posts[0].date == "2026-01-10"
    # defensive fallbacks: second item used postText/author.name/postUrl/date
    assert posts[1].text == "hiring a GTM engineer" and posts[1].author == "John Glasgow"


def test_scrape_no_token_or_handle_returns_empty():
    assert scrape_linkedin_posts("", "person", token="t", run=_fake_run) == []
    assert scrape_linkedin_posts("https://x", "person", token="", run=_fake_run) == []


def test_scrape_caps_at_limit():
    many = lambda a, i, t: [{"text": f"p{n}", "url": f"u{n}"} for n in range(25)]
    assert len(scrape_linkedin_posts("https://x", "person", token="t", run=many, limit=10)) == 10


def test_scrape_keeps_commentary_only_and_drops_textless():
    # keep-filter and text mapping must share the SAME key set (incl. "commentary")
    def run(a, i, t):
        return [{"commentary": "posted about evals", "url": "u1"},   # only commentary -> KEPT
                {"authorName": "Someone", "url": "u2"}]              # no post text -> DROPPED
    posts = scrape_linkedin_posts("https://x", "person", token="t", run=run)
    assert [p.text for p in posts] == ["posted about evals"]


def test_batch_scrape_groups_by_query_and_caches(tmp_path):
    from lib.enrich.scrape import batch_scrape, scrape_linkedin_posts
    aaa = "https://www.linkedin.com/in/aaa"
    bbb = "https://www.linkedin.com/in/bbb"

    def run(actor_id, run_input, token):
        assert run_input["targetUrls"] == [aaa, bbb]      # one run for BOTH handles
        return [
            {"content": "aaa 1", "query": aaa, "author": {"name": "A", "publicIdentifier": "aaa"}, "linkedinUrl": "https://li/1"},
            {"content": "bbb 1", "query": bbb, "author": {"name": "B", "publicIdentifier": "bbb"}, "linkedinUrl": "https://li/2"},
            {"content": "aaa 2", "query": aaa, "author": {"name": "A", "publicIdentifier": "aaa"}, "linkedinUrl": "https://li/3"},
        ]

    out = batch_scrape([aaa, bbb], "person", token="t", run=run, cache_dir=str(tmp_path))
    assert [p.text for p in out[aaa]] == ["aaa 1", "aaa 2"]     # grouped back by query
    assert [p.text for p in out[bbb]] == ["bbb 1"]
    assert out[aaa][0].source == "person_linkedin"

    def boom(*a, **k):
        raise AssertionError("cache should be hit, not scraped")
    got = scrape_linkedin_posts(aaa, "person", token="t", run=boom, cache_dir=str(tmp_path))
    assert [p.text for p in got] == ["aaa 1", "aaa 2"]          # per-contact scrape reads the cache


def test_batch_scrape_empty_not_cached(tmp_path, monkeypatch):
    import lib.enrich.scrape as SC
    monkeypatch.setattr(SC, "_BACKOFF", ())                    # skip retry sleeps in the test
    url = "https://www.linkedin.com/in/x"
    assert SC.batch_scrape([url], "person", token="t", run=lambda *a: [], cache_dir=str(tmp_path)) == {url: []}
    called = []
    SC.scrape_linkedin_posts(url, "person", token="t",
                             run=lambda *a: called.append(1) or [], cache_dir=str(tmp_path))
    assert called == [1]                                       # empty was not cached -> live scrape ran
