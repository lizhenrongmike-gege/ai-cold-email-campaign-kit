"""
Role-function gate (deterministic, pre-Layer-1). YC/Apify rows carry a structured role
category inside `raw_notes` (e.g. "Engineering / Full stack", "Sales", "Design / UI / UX").
This gate keeps only the functions we source for and drops clearly off-function rows before
they reach the agent's JD read.

Scoped to sources with a **reliable** structured role taxonomy (YC's Work-at-a-Startup
categories). Other sources are left untouched: Ashby's `raw_notes` carries a *department*
field with different semantics (e.g. an Engineering role filed under a "Product" department)
that would false-reject, and it is already function-scoped by keyword at fetch time; JobSpy
carries no category at all. The gate runs on every sweep — consistently — but only acts on
rows whose source is known to tag function reliably.
"""

# Functions we source for. Both tracks live here: ai_eng under Engineering; gtm_eng is
# spread across Sales / Marketing / Operations (and some Engineering) on YC, so all four stay.
ALLOWED_ROLE_CATEGORIES = {"engineering", "marketing", "operations", "sales"}

# Sources whose rows carry a reliable structured role category. Extend this only when a new
# source's taxonomy is verified — an unreliable lookalike field (Ashby departments) does not
# qualify.
ROLE_TAGGED_SOURCES = {"apify_yc_jobs"}

# The fixed YC role-category vocabulary we recognize (head term before any "/ subcategory").
# A head must be listed here to be judged at all; an *unrecognized* head is treated as
# untagged and passes — the gate rejects only recognized-but-not-allowed functions, so the
# failure mode is lenient (never a silent false reject of an unknown category).
_KNOWN_HEADS = ALLOWED_ROLE_CATEGORIES | {
    "product", "design", "support", "recruiting", "science",
}


def extract_role_category(signal):
    """Return the lowercased head role-category for a signal, or None if none is tagged.

    The category is one pipe-delimited field in `raw_notes`; a sub-category
    ("Engineering / Full stack") is reduced to its head ("engineering"). Matching against
    the known vocabulary avoids mistaking a tagline word ("Agentic Marketing Platform") for
    a category.
    """
    raw = getattr(signal, "raw_notes", "") or ""
    for field in (p.strip() for p in raw.split("|")):
        head = field.split("/")[0].strip().lower()
        if head in _KNOWN_HEADS:
            return head
    return None


def matches_role_category(signal, allowed=ALLOWED_ROLE_CATEGORIES):
    """True if the signal's role function is allowed. Rows from sources without a reliable
    role taxonomy pass untouched, as do function-tagged rows whose category can't be read —
    so the gate only ever *rejects* a recognized, disallowed function on a trusted source."""
    if getattr(signal, "source", "") not in ROLE_TAGGED_SOURCES:
        return True
    category = extract_role_category(signal)
    return category is None or category in allowed
