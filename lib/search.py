"""Web-search adapters. noop_search is the default (no live calls); vertex_search wires Vertex AI
Search + Haiku extraction (config-gated on VERTEX_* env vars)."""
import os


def noop_search(company, person):
    """Best-effort enrichment with no provider wired yet. Person/product fields stay empty."""
    return {}


def resolve_search():
    """Pick the live founder-research adapter when Vertex is configured; else the offline noop."""
    if os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID"):
        return vertex_search
    return noop_search


def _founder_queries(company, person):
    """Targeted founder-research queries: the founder's OWN recent public voice first, then company
    events. X/LinkedIn come through the public-web engine via site-scoped terms — no dedicated
    scraper (Phase 2). The person query is skipped when no person is known."""
    company, person = company.strip(), person.strip()
    queries = []
    if person:
        queries.append(
            f'"{person}" {company} (site:x.com OR site:twitter.com OR site:linkedin.com '
            f'OR podcast OR interview OR blog) recent post OR thread'
        )
    queries.append(
        f'"{company}" (launch OR announcement OR funding OR "now hiring" OR changelog '
        f'OR incident OR outage) recent'
    )
    return queries


def _raw_vertex_search(query):
    """Query Vertex AI Search; return a list of {title, snippet, url}. Thin adapter."""
    from google.cloud import discoveryengine_v1 as de
    project = os.environ["VERTEX_PROJECT_ID"]
    location = os.environ.get("VERTEX_LOCATION", "global")
    engine = os.environ["VERTEX_ENGINE_ID"]
    client = de.SearchServiceClient()
    serving_config = (f"projects/{project}/locations/{location}/collections/default_collection/"
                      f"engines/{engine}/servingConfigs/default_config")
    resp = client.search(de.SearchRequest(serving_config=serving_config, query=query, page_size=5))
    hits = []
    for r in resp.results:
        doc = r.document.derived_struct_data
        hits.append({
            "title": doc.get("title", ""),
            "snippet": " ".join(s.get("snippet", "") for s in doc.get("snippets", [])),
            "url": doc.get("link", ""),
        })
    return hits


def web_posts(company, themes, *, search=None):
    """Role-scoped web retrieval as Post items (source='web'). Empty when Vertex is unconfigured."""
    from lib.enrich.posts import Post
    if not (os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID")):
        return []
    if search is None:
        search = _raw_vertex_search
    seen, posts = set(), []
    for theme in (themes or [])[:2]:
        for hit in search(f'"{company}" {theme}'):
            url = hit.get("url", "")
            if url in seen:
                continue
            seen.add(url)
            posts.append(Post(text=hit.get("snippet", "") or hit.get("title", ""),
                              url=url, source="web"))
            if len(posts) >= 6:
                return posts
    return posts


def _search_founder(company, person, raw_search):
    """Run each founder-research query through raw_search, merge hits, de-dupe by URL (then title),
    cap the merged list at 8 to bound cost/prompt size."""
    seen, merged = set(), []
    for query in _founder_queries(company, person):
        for hit in raw_search(query):
            key = hit.get("url") or hit.get("title", "")
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(hit)
            if len(merged) >= 8:
                return merged
    return merged


def _extract_enrichment(company, person, hits, client=None):
    """Haiku: turn raw search hits into best-effort card fields. Never fabricate — empty if nothing
    genuine is found."""
    from lib.llm.normalize import extract_enrichment
    return extract_enrichment(company, person, hits, client=client)


def vertex_search(company, person):
    """Founder research via Vertex AI Search + Haiku extraction. Returns {} when Vertex is not
    configured or nothing genuine is found — never fabricates."""
    if not (os.environ.get("VERTEX_PROJECT_ID") and os.environ.get("VERTEX_ENGINE_ID")):
        return {}
    hits = _search_founder(company, person, _raw_vertex_search)
    if not hits:
        return {}
    return _extract_enrichment(company, person, hits)
