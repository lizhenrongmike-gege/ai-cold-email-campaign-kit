"""
YC Work-at-a-Startup source — full-coverage, unauthenticated, no scraper actor.

Two maintained public sources compose to reach the WHOLE YC hiring set (~1,500 `isHiring`
companies), bypassing the parsebird Apify actor's ~29-company search cap:
  1. **yc-oss/api** (`companies/all.json`) — every YC company + `isHiring`, `slug`, `batch`…
  2. Each company's **public** page `https://www.workatastartup.com/companies/<slug>` — an
     Inertia app that server-renders the company's job list as JSON inside a `data-page`
     attribute. Per job: `title`, `jobType` (Internship/Full-time), `minExperience`
     ("Any (new grads ok)" / "1+ years" / "3+ years"), `location`, `salaryRange`, `sponsorsVisa`.

The full JD body is NOT here (job detail pages are auth-gated) — by design. Discovery + Layer 1
run on the structured metadata (`minExperience` IS the experience floor, mirrored into
`raw_notes` so Layer 1 reads it; `jobType` IS the commitment), and JDs are fetched later only
for the small Layer-2 shortlist (option B).
"""
import argparse
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import requests

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery

YC_OSS_ALL = "https://yc-oss.github.io/api/companies/all.json"
WAAS_COMPANY = "https://www.workatastartup.com/companies/{slug}"
WAAS_JOB = "https://www.workatastartup.com/jobs/{job_id}"
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120 Safari/537.36")
_DATA_PAGE = re.compile(r'data-page="([^"]+)"')
_TAG_RE = re.compile(r"<[^>]+>")


def _str(v):
    return "" if v is None else str(v)


def _founder_contact(founders):
    """Primary founder as the point of contact for Stage-3: (name, linkedin_url, 'founder')."""
    for f in founders or []:
        if isinstance(f, dict) and f.get("name"):
            return _str(f.get("name")), _str(f.get("linkedin")), "founder"
    return "", "", ""


def fetch_job_jd(job_id, session):
    """Full JD + real apply URL from a job's public page (Accept: text/html → Inertia data).
    Returns (jd_text, apply_url); ("","") on any failure."""
    if not job_id:
        return "", ""
    try:
        r = session.get(WAAS_JOB.format(job_id=job_id),
                        headers={"Accept": "text/html"}, timeout=25)
        if r.status_code != 200:
            return "", ""
        m = _DATA_PAGE.search(r.text)
        if not m:
            return "", ""
        props = json.loads(html.unescape(m.group(1))).get("props", {})
        job = props.get("job") or {}
        jd = _TAG_RE.sub(" ", job.get("descriptionHtml") or "") or _str(job.get("description"))
        return re.sub(r"\s+", " ", jd).strip(), _str(props.get("applyUrl"))
    except (requests.RequestException, ValueError):
        return "", ""


def fetch_hiring_companies(session=None):
    """All YC companies flagged `isHiring`, from yc-oss/api (maintained, daily-fresh)."""
    get = (session or requests).get
    r = get(YC_OSS_ALL, timeout=60)
    r.raise_for_status()
    return [c for c in r.json() if c.get("isHiring")]


def parse_company_page(html_text):
    """Extract the Inertia `props.company` object (which holds `.jobs`) from a company page,
    or None if the page has no `data-page` blob."""
    m = _DATA_PAGE.search(html_text or "")
    if not m:
        return None
    data = json.loads(html.unescape(m.group(1)))
    return data.get("props", {}).get("company")


def _people(founders):
    out = []
    for f in founders or []:
        if not isinstance(f, dict) or not f.get("name"):
            continue
        role = f.get("title") or f.get("role")
        out.append(f"{f['name']} ({role})" if role else _str(f["name"]))
    return "; ".join(out)


def normalize(job, company, captured_date, jd="", apply_url=""):
    """One WaaS job (+ its company object) → HiringSignal. `minExperience` and batch go into
    `raw_notes` in the same pipe layout the apify_yc source uses, so Layer 1's experience-floor
    and early-career parsers pick them up unchanged. `jd` (fetched from the job page) fills the
    description; the primary founder becomes the point of contact."""
    loc = _str(job.get("location"))
    cname, clink, crole = _founder_contact(company.get("founders"))
    raw_notes = " | ".join(p for p in [
        _str(company.get("batch")),
        _str(job.get("minExperience")),                 # "Any (new grads ok)" / "1+ years" / "3+ years"
        "Sponsors visa" if job.get("sponsorsVisa") else "",
        _str(job.get("equityRange")),
    ] if p)
    return HiringSignal(
        source="yc_waas",
        signal_type="job_posting",
        company=_str(company.get("name")),
        signal_url=apply_url or WAAS_JOB.format(job_id=job.get("id")),
        captured_date=captured_date,
        domain=registrable_domain(_str(company.get("website") or company.get("url"))),
        title=_str(job.get("title")),
        track_hint="",
        location=loc,
        is_remote="true" if "remote" in loc.lower() else ("false" if loc else ""),
        date_posted="",                                 # WaaS has no post date; recency falls back to capture time
        job_type=_str(job.get("jobType")),              # Internship / Full-time
        salary=_str(job.get("salaryRange")),
        description=jd,                                  # full JD fetched from the public job page
        headcount=_str(company.get("teamSize")),
        founded="",
        people=_people(company.get("founders")),
        contact_name=cname,                             # founder = ready point of contact
        contact_linkedin=clink,
        contact_role=crole,
        raw_notes=raw_notes,
    )


class WaaSAdapter:
    name = "yc_waas"

    def __init__(self, max_companies=None, max_workers=8, session=None, captured_date=None,
                 fetch_jd=False):
        self.max_companies = max_companies
        self.max_workers = max_workers
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", _UA)
        self.captured_date = captured_date or date.today().isoformat()
        # discovery default: metadata only (fast). JDs are backfilled for survivors (backfill_jds).
        self.fetch_jd = fetch_jd

    def _company_jobs(self, company_meta):
        """Fetch one company's public page → its normalized job signals (each enriched with the
        JD from its own job page). Failures (dead slug, 429, no data-page) yield [] so one bad
        company never aborts the sweep."""
        slug = company_meta.get("slug")
        if not slug:
            return []
        try:
            r = self.session.get(WAAS_COMPANY.format(slug=slug), timeout=30)
            if r.status_code != 200:
                return []
            company = parse_company_page(r.text)
        except (requests.RequestException, ValueError):
            return []
        if not company:
            return []
        out = []
        for j in (company.get("jobs") or []):
            jd, apply_url = fetch_job_jd(j.get("id"), self.session) if self.fetch_jd else ("", "")
            out.append(normalize(j, company, self.captured_date, jd=jd, apply_url=apply_url))
        return out

    def fetch(self, query):
        companies = fetch_hiring_companies(self.session)
        limit = self.max_companies or getattr(query, "limit", None)
        if limit:
            companies = companies[:limit]
        signals = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            for jobs in ex.map(self._company_jobs, companies):
                signals.extend(jobs)
        return signals


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Pull YC Work-at-a-Startup jobs (public, unauth, full coverage) -> outputs/signals.csv"
    )
    ap.add_argument("--max-companies", type=int, default=None,
                    help="Cap hiring companies scanned (omit for all ~1,500).")
    ap.add_argument("--max-workers", type=int, default=8, help="Concurrent company-page fetches.")
    args = ap.parse_args()
    adapter = WaaSAdapter(max_companies=args.max_companies, max_workers=args.max_workers)
    new = run_discovery(adapter, DiscoveryQuery(tracks=[], locations=[], limit=args.max_companies or 100000),
                        adapter.captured_date)
    print(f"[1] DISCOVER (yc_waas): {len(new)} new signals -> outputs/signals.csv")
