"""
Source-agnostic discovery contract. Every adapter emits HiringSignal records; the
core pipeline (dedupe, filter, enrich, draft) only ever touches this shape. No
source-specific fields leak past here.
"""
import re
from dataclasses import dataclass, asdict, fields
from typing import Protocol
from urllib.parse import urlparse

_SUFFIXES = {"inc", "llc", "ltd", "co", "corp", "incorporated", "company"}


@dataclass
class HiringSignal:
    # required — every adapter sets these
    source: str
    signal_type: str
    company: str
    signal_url: str
    captured_date: str
    # optional — adapters fill what they have, else ""
    domain: str = ""
    title: str = ""
    track_hint: str = ""
    location: str = ""
    is_remote: str = ""
    date_posted: str = ""
    job_type: str = ""
    salary: str = ""
    description: str = ""
    headcount: str = ""
    founded: str = ""
    people: str = ""
    # Point of contact carried from sourcing straight to Stage-3 enrichment, so Stage 3 doesn't
    # have to research WHO to contact — it already has the person and can go to email enrichment.
    contact_name: str = ""          # founder (YC) or recruiter/job-poster (LinkedIn)
    contact_linkedin: str = ""      # their LinkedIn profile URL
    contact_role: str = ""          # "founder" | "recruiter"
    raw_notes: str = ""
    dedupe_key: str = ""


COLUMNS = [f.name for f in fields(HiringSignal)]


@dataclass
class DiscoveryQuery:
    tracks: list
    locations: list
    remote: bool = True
    hours_old: int = 168
    limit: int = 100


class SourceAdapter(Protocol):
    name: str
    def fetch(self, query: "DiscoveryQuery") -> list: ...


def registrable_domain(url):
    if not url:
        return ""
    s = url.strip().lower()
    if "//" not in s:
        s = "//" + s
    host = (urlparse(s).netloc or "").split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def normalize_text(value):
    cleaned = re.sub(r"[^a-z0-9 ]", " ", (value or "").lower())
    return " ".join(t for t in cleaned.split() if t not in _SUFFIXES)


def compute_dedupe_key(signal):
    """Source-aware (spec section 2.3)."""
    if signal.signal_type == "job_posting":
        return f"{normalize_text(signal.company)}::{normalize_text(signal.title)}"
    return signal.domain or normalize_text(signal.company)


def to_row(signal):
    return asdict(signal)


def from_row(row):
    return HiringSignal(**{k: row.get(k, "") for k in COLUMNS})
