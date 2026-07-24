"""Phase-B enrichment orchestrator: scrape company + person LinkedIn posts + role-scoped web, then
Filter to <=4 flat Signals. On an empty haul (or unconfigured), degrade to the curated fallback so
run_draft always has a runnable card."""
from lib.enrich.signalcard import fallback_signals

HAUL_CAP = 24


def _company_linkedin(record):
    """Best-effort company LinkedIn page from the record. company_linkedin if present; else derive
    from the company name. (Calibration B9 confirms what the post actor accepts as a company handle.)"""
    handle = getattr(record, "company_linkedin", "") or ""
    if handle.strip():
        return handle.strip()
    name = (record.company or "").strip().lower().replace(" ", "-")
    return f"https://www.linkedin.com/company/{name}" if name else ""


def gather_signals(record, jd_mandate, themes, *, scrape=None, web=None, filt=None):
    if scrape is None:
        from lib.enrich.scrape import scrape_linkedin_posts as scrape
    if web is None:
        from lib.search import web_posts as web
    if filt is None:
        from lib.enrich.filter import filter_signals as filt

    posts = []
    person_url = (record.person_linkedin or "").strip()
    if person_url:
        posts += scrape(person_url, "person", limit=10)
    company_url = _company_linkedin(record)
    if company_url:
        posts += scrape(company_url, "company", limit=10)
    posts += web(record.company, themes)
    posts = posts[:HAUL_CAP]

    signals = filt(record.role_title, jd_mandate, themes, posts) if posts else []
    return signals or fallback_signals(record, jd_mandate, themes)
