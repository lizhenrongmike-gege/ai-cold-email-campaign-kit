"""Web-search adapters. noop_search is the default (no live calls); vertex_search wires Vertex AI
Search + Haiku extraction (config-gated on VERTEX_* env vars)."""
import os


def noop_search(company, person):
    """Best-effort enrichment with no provider wired yet. Person/product fields stay empty."""
    return {}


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


def _extract_enrichment(company, person, hits, client=None):
    """Haiku: turn raw search hits into best-effort card fields. Never fabricate — empty if nothing
    genuine is found."""
    from lib.llm.normalize import extract_enrichment
    return extract_enrichment(company, person, hits, client=client)


def vertex_search(company, person):
    query = f"{company} {person} recent announcement OR post OR launch OR funding".strip()
    hits = _raw_vertex_search(query)
    if not hits:
        return {}
    return _extract_enrichment(company, person, hits)
