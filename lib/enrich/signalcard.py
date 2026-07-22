"""SignalCard — observed facts per contact (no inference; that is the Strategist's job).

Web search and JD distillation are injected so this is testable without live calls. Person and
product fields are best-effort — empty is a normal, common state and is rendered honestly.
"""
from dataclasses import dataclass, field


@dataclass
class SignalCard:
    company: str
    role_title: str
    track: str
    value_prop: str
    stage: str
    why_now: str
    jd_mandate: str
    product_friction: str = ""
    person_recent_signal: str = ""
    person_built: str = ""
    sources: dict = field(default_factory=dict)

    def person_available(self):
        return bool(self.person_recent_signal.strip() or self.person_built.strip())

    def to_prompt(self):
        def val(x):
            return x.strip() if x and x.strip() else "(none observed)"
        lines = [
            f"COMPANY: {self.company} — {self.value_prop}",
            f"STAGE: {self.stage}",
            f"WHY-NOW: {val(self.why_now)}",
            f"ROLE MANDATE: {val(self.jd_mandate)}",
            f"PRODUCT FRICTION: {val(self.product_friction)}",
            f"PERSON — RECENT: {val(self.person_recent_signal)}",
            f"PERSON — BUILT: {val(self.person_built)}",
        ]
        if self.sources:
            lines.append(f"SOURCES: {', '.join(sorted(self.sources))}")
        return "\n".join(lines)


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
