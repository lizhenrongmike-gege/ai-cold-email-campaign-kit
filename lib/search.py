"""Web-search adapters. noop_search is the default (no live calls); vertex_search is added later."""


def noop_search(company, person):
    """Best-effort enrichment with no provider wired yet. Person/product fields stay empty."""
    return {}
