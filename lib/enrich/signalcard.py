"""SignalCard v2 — a flat list of role-relevant signals (facts + implication), the sole input the
Strategist sees. Enrichment (themes, signals) is injected so this is testable without live calls;
an empty signal list is a normal, honestly-rendered state.
"""
from dataclasses import dataclass, field


@dataclass
class Signal:
    source_type: str                 # company_post | person_post | web
    theme: str
    signal: str
    implication: str
    author: str = ""
    date: str = ""
    cite_quote: str = ""
    cite_url: str = ""
    corroboration: int = 1


@dataclass
class SignalCard:
    company: str
    role_title: str
    track: str
    contact_name: str
    contact_title: str
    is_founder: str
    jd_mandate: str
    themes: list = field(default_factory=list)
    signals: list = field(default_factory=list)

    def to_prompt(self):
        lines = [
            f"SIGNALCARD - {self.company} - {self.role_title} ({self.track})",
            f"CONTACT: {self.contact_name} - {self.contact_title} (founder: {self.is_founder or 'no'})",
            f"ROLE MANDATE: {self.jd_mandate or self.role_title}",
            f"ROLE THEMES: {' - '.join(self.themes) if self.themes else '(none derived)'}",
            "",
            "CANDIDATE SIGNALS  (role-relevant, flat - pick ONE angle):",
        ]
        if not self.signals:
            lines.append("  (no signals gathered)")
        for i, s in enumerate(self.signals):
            meta = f"{s.source_type} - theme: {s.theme}"
            if s.author:
                meta += f" - {s.author}"
            if s.corroboration and s.corroboration > 1:
                meta += f" - corroborated x{s.corroboration}"
            if s.date:
                meta += f" - {s.date}"
            lines.append(f"  [{i}] {meta}")
            lines.append(f"      SIGNAL -> {s.signal}")
            lines.append(f"      IMPLICATION -> {s.implication}")
            cite = s.cite_quote or "(no direct quote)"
            if s.cite_url:
                cite += f" - {s.cite_url}"
            lines.append(f"      CITE -> {cite}")
        return "\n".join(lines)


def fallback_signals(record, jd_mandate="", themes=None):
    """Phase-A enrichment stub: build signals ONLY from curated contacts.csv facts. Never fabricates;
    an empty list is valid (the card then leans on the role mandate)."""
    r = record
    out = []
    funding = r.latest_funding.strip()
    if funding:
        when = f" ({r.last_raised_at.strip()})" if r.last_raised_at.strip() else ""
        out.append(Signal(
            source_type="web", theme="funding/scale",
            signal=f"{r.company} raised {funding}{when}".strip(),
            implication="a recent raise usually means the team is scaling and this function is being "
                        "built out now",
            cite_url=r.hook_source_url.strip(), date=r.last_raised_at.strip()))
    build = r.what_they_build.strip()
    if build:
        out.append(Signal(
            source_type="web", theme="role mandate",
            signal=f"{r.company} builds {build}",
            implication=(jd_mandate or r.role_title)))
    return out


def _stage(r):
    bits = []
    if r.team_size.strip():
        bits.append(f"team {r.team_size.strip()}")
    if r.batch.strip():
        bits.append(r.batch.strip())
    if r.latest_funding.strip():
        bits.append(r.latest_funding.strip())
    return ", ".join(bits)


def _funding_whynow(r):
    if r.latest_funding.strip() and r.last_raised_at.strip():
        return f"{r.latest_funding.strip()} ({r.last_raised_at.strip()})"
    return r.latest_funding.strip() or r.recent_hook.strip()


def build_signalcard(record, *, distill, search):
    r = record
    enr = search(r.company, f"{r.first_name} {r.last_name}".strip()) or {}
    jd = r.jd_text.strip()
    return SignalCard(
        company=r.company,
        role_title=r.role_title,
        track=r.track,
        value_prop=r.what_they_build.strip(),
        stage=_stage(r),
        why_now=(enr.get("why_now") or _funding_whynow(r)).strip(),
        jd_mandate=(distill(jd) if jd else r.role_title).strip(),
        product_friction=(enr.get("product_friction") or "").strip(),
        person_recent_signal=(enr.get("person_recent_signal") or "").strip(),
        person_built=(enr.get("person_built") or "").strip(),
        sources=enr.get("sources") or {},
    )
