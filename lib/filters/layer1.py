import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Layer1Decision:
    action: str
    label: str
    reason: str = ""


SENIOR_TITLE_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|director|head of|vp|vice president)\b",
    re.I,
)
# Clear off-track FUNCTION titles (pure sales / account mgmt / PM / ops-admin) — reject on the
# title alone so obvious noise never reaches the agent's JD read. Conservative + guarded by
# KEEP_TITLE_RE below, which protects any builder / applied-AI / growth-eng title from the cut.
OFF_FUNCTION_TITLE_RE = re.compile(
    r"\b("
    r"account (manager|executive|director)|"
    r"(territory|regional|district|area)\b.{0,25}\b(sales|account|partner|alliance)|"
    r"(sales|partner|alliance|channel|partnerships?)\s+(manager|director|lead)|"
    r"business development (manager|director|representative)|"
    r"\b(bdr|sdr)\b|"
    r"provider enrollment|enrollment specialist|"
    r"customer success (manager|director|specialist)|\bcsm\b|"
    r"recruiter|talent (acquisition|partner|sourcer)|"
    r"consultant|product manager|"
    r"claims (specialist|analyst)|coordinator"
    r")\b",
    re.I,
)
KEEP_TITLE_RE = re.compile(
    r"\b(engineer|applied ai|ai|ml|machine learning|llm|forward deployed|developer|"
    r"growth engineer|gtm)\b",
    re.I,
)
MANAGER_TITLE_RE = re.compile(r"\bmanager\b", re.I)
LEAD_SENIORITY_RE = re.compile(r"\b(engineering lead|tech lead|team lead|lead engineer|lead)\b", re.I)
LEAD_GENERATION_RE = re.compile(r"\blead (generation|gen)\b", re.I)
EARLY_CAREER_RE = re.compile(
    r"\b(new grads?|new graduate|recent grads?|entry[- ]level|early career|"
    r"intern(ship)?|"
    r"0\s*[-–]\s*[12]\s*years?|1\s*[-–]\s*2\s*years?|"
    r"no experience required|university grad|college grad|junior|associate|students welcome)\b",
    re.I,
)
YEARS_RE = re.compile(
    r"\b(?P<floor>\d+)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\b",
    re.I,
)
PREFERRED_RE = re.compile(r"\b(preferred|nice to have|bonus|plus)\b", re.I)
EXPERIENCE_CONTEXT_RE = re.compile(r"experience|require|minimum|background|qualif", re.I)
NEW_GRAD_RANGE_RE = re.compile(r"\bnew grad(?:uate)?\s+to\s+\d+\s*years?\b", re.I)
# "7+" or "3-5" — a bounded requirement, almost always an experience floor even without
# the word "experience" nearby (e.g. "7+ years in Revenue Operations").
STRONG_FLOOR_RE = re.compile(r"\d+\s*\+|\d+\s*-\s*\d+")


def _first_year_floor(text, require_context=False):
    if NEW_GRAD_RANGE_RE.search(text):
        return None
    for match in YEARS_RE.finditer(text):
        # "3 years ago" / "5 years old" are company age, not an experience floor.
        if text[match.end():match.end() + 6].lstrip().lower().startswith(("ago", "old")):
            continue
        strong = bool(STRONG_FLOOR_RE.search(match.group(0)))
        window = text[max(0, match.start() - 60): match.end() + 60]
        # A bare "N years" (no "+"/range) needs an experience keyword to count as a floor,
        # so "founded 3 years ago" and "3 years of runway" don't false-reject.
        if not strong and require_context and not EXPERIENCE_CONTEXT_RE.search(window):
            continue
        floor = int(match.group("floor"))
        pref_window = text[match.start(): match.end() + 60]
        preferred = bool(PREFERRED_RE.search(pref_window))
        return floor, match.group(0), preferred
    return None


def _source_metadata_year_floor(raw_notes):
    if not raw_notes:
        return None
    parts = [p.strip() for p in raw_notes.split("|")]
    for part in parts:
        if not re.search(r"\byears?\b", part, re.I):
            continue
        years = _first_year_floor(part)
        if years:
            return years
    return None


def classify_layer1(signal):
    """Apply deterministic Stage-2 Layer 1 rules.

    Returns actions:
    - reject: hard cut before agent judgment
    - boost: front of review queue
    - demote: reviewable but lower priority
    - neutral: no deterministic signal
    - bypass: non-role signals, especially YC company scout rows
    """
    if signal.signal_type != "job_posting":
        return Layer1Decision("bypass", "company_only", "No role-level title/description.")

    title = signal.title or ""
    description = signal.description or ""
    raw_notes = signal.raw_notes or ""
    text = f"{title}\n{description}\n{raw_notes}"

    senior = SENIOR_TITLE_RE.search(title)
    if senior:
        return Layer1Decision(
            "reject",
            "senior_title",
            f"Title contains seniority token: {senior.group(0)}.",
        )

    off = OFF_FUNCTION_TITLE_RE.search(title)
    if off and not KEEP_TITLE_RE.search(title):
        return Layer1Decision(
            "reject",
            "off_function_title",
            f"Title is a clear off-track function (sales/account/PM/ops): {off.group(0)}.",
        )

    years = _source_metadata_year_floor(raw_notes) or _first_year_floor(text, require_context=True)
    if years:
        floor, phrase, preferred = years
        if floor >= 3 and not preferred:
            return Layer1Decision(
                "reject",
                "required_years_floor",
                f"Posting states required experience floor: {phrase}.",
            )

    if EARLY_CAREER_RE.search(text):
        return Layer1Decision(
            "boost",
            "early_career",
            "Posting contains early-career/new-grad language.",
        )

    if years:
        floor, phrase, preferred = years
        if floor >= 3 and preferred:
            return Layer1Decision(
                "demote",
                "preferred_years_floor",
                f"Posting states preferred experience floor: {phrase}.",
            )

    if MANAGER_TITLE_RE.search(title):
        return Layer1Decision(
            "demote",
            "manager_title",
            "Title contains Manager.",
        )

    if LEAD_SENIORITY_RE.search(title) and not LEAD_GENERATION_RE.search(text):
        return Layer1Decision(
            "demote",
            "lead_seniority",
            "Title uses Lead as seniority.",
        )

    return Layer1Decision("neutral", "neutral", "No deterministic Layer-1 signal.")
