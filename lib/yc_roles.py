"""
Standardized YC role fetch + filter. Replaces ad-hoc "scan the hiring companies and grep"
scripts with one repeatable two-step procedure over the yc_waas source (public data only —
yc-oss/api + public company pages; no LLM, no Apify, no auth).

  1. FETCH (network, ~20s, once):
        python3 -m lib.yc_roles fetch
     Pulls every job at every `isHiring` YC company into a standardized cache
     `outputs/yc/yc-roles-cache.csv`.

  2. FILTER (offline, instant, repeatable):
        python3 -m lib.yc_roles filter --job-type internship --location both
        python3 -m lib.yc_roles filter --job-type full-time --max-experience-years 1 --location sf
     Reads the cache, applies deterministic filters, and writes a CSV + a readable markdown
     table (`outputs/yc/yc-roles-<label>.csv` / `.md`). `--location both` emits separate
     remote + SF rounds; a role listed as "SF / Remote" appears in both (overlap by design).
"""
import argparse
import csv
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from lib.contract import HiringSignal
from lib.exporters import write_xlsx
from lib.filters.location import matches_location
from lib.sources.yc_waas import (
    fetch_hiring_companies, parse_company_page, WAAS_COMPANY, WAAS_JOB, _UA,
)

OUT = Path(__file__).resolve().parent.parent / "outputs"
YC_DIR = OUT / "yc"                              # source-level folder: all YC outputs live here
CACHE = YC_DIR / "yc-roles-cache.csv"
CACHE_COLUMNS = ["company", "slug", "batch", "team_size", "industry", "title", "job_type",
                 "min_experience", "sponsors_visa", "equity", "location", "is_remote", "apply_url"]

_FLOOR_RE = re.compile(r"(\d+)\s*\+?\s*years?", re.I)
_US_RE = re.compile(r"\b(u\.?s\.?a?|united states)\b", re.I)
_VISA_SPONSORS = {"Will sponsor", "US citizenship/visa not required"}


def floor_years(min_experience):
    """Numeric experience floor from a WaaS `minExperience` string: '3+ years'->3, '1+ years'->1,
    'Any (new grads ok)' / '' / None -> 0 (internships carry no floor)."""
    m = _FLOOR_RE.search(min_experience or "")
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------- fetch (network) ----
def _company_rows(company, session):
    """One hiring company's public page → standardized job rows. Failures yield [] so one bad
    company never aborts the pull."""
    slug = company.get("slug")
    if not slug:
        return []
    try:
        r = session.get(WAAS_COMPANY.format(slug=slug), timeout=25)
        if r.status_code != 200:
            return []
        co = parse_company_page(r.text) or {}
    except (requests.RequestException, ValueError):
        return []
    rows = []
    for j in (co.get("jobs") or []):
        loc = j.get("location") or ""
        rows.append({
            "company": co.get("name") or "", "slug": co.get("slug") or "",
            "batch": co.get("batch") or "", "team_size": co.get("teamSize") or "",
            "industry": co.get("industry") or "", "title": j.get("title") or "",
            "job_type": j.get("jobType") or "", "min_experience": j.get("minExperience") or "",
            "sponsors_visa": j.get("sponsorsVisa") or "", "equity": j.get("equityRange") or "",
            "location": loc, "is_remote": "true" if "remote" in loc.lower() else "false",
            "apply_url": WAAS_JOB.format(job_id=j.get("id")),
        })
    return rows


def fetch_all(max_workers=12, session=None):
    session = session or requests.Session()
    session.headers.setdefault("User-Agent", _UA)
    companies = fetch_hiring_companies(session)
    rows = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for rs in ex.map(lambda c: _company_rows(c, session), companies):
            rows.extend(rs)
    return rows


def write_cache(rows, path=CACHE):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CACHE_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path


def load_cache(path=CACHE):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- filters (offline) ----
def apply_filters(rows, job_type="all", max_experience_years=None, sponsorship="all"):
    """Deterministic role filters. `job_type`: internship|full-time|contract|all.
    `max_experience_years`: drop roles whose floor exceeds N (None/Any/new-grads = 0 → kept).
    `sponsorship`: all | sponsors (only visa-friendly) | no-citizen-only."""
    out = []
    for r in rows:
        if job_type != "all" and (r.get("job_type") or "").lower() != job_type.lower():
            continue
        if max_experience_years is not None and floor_years(r.get("min_experience")) > max_experience_years:
            continue
        visa = r.get("sponsors_visa") or ""
        if sponsorship == "sponsors" and visa not in _VISA_SPONSORS:
            continue
        if sponsorship == "no-citizen-only" and visa == "US citizen/visa only":
            continue
        out.append(r)
    return out


def _sig(r):
    return HiringSignal(source="yc_waas", signal_type="job_posting", company=r.get("company", ""),
                        signal_url="u", captured_date="", location=r.get("location", ""),
                        is_remote=r.get("is_remote", ""))


def in_location(row, mode):
    """mode: all | remote | sf | us-remote."""
    if mode == "all":
        return True
    if mode == "us-remote":
        return matches_location(_sig(row), "remote") and bool(_US_RE.search(row.get("location") or ""))
    return matches_location(_sig(row), mode)          # remote | sf


def rounds_for(rows, location):
    """Return {round_name: rows}. `both` splits into separate remote + sf rounds."""
    if location == "both":
        return {"remote": [r for r in rows if in_location(r, "remote")],
                "sf": [r for r in rows if in_location(r, "sf")]}
    return {location: [r for r in rows if in_location(r, location)]}


# ---------------------------------------------------------------- output ----
_MD_COLS = [("company", "Company"), ("title", "Title"), ("job_type", "Type"),
            ("min_experience", "MinExp"), ("sponsors_visa", "Visa"),
            ("location", "Location"), ("batch", "Batch"), ("team_size", "Team")]


def _md_table(rows):
    head = "| " + " | ".join(h for _, h in _MD_COLS) + " | Apply |"
    sep = "|" + "|".join("---" for _ in range(len(_MD_COLS) + 1)) + "|"
    lines = [head, sep]
    for r in sorted(rows, key=lambda x: (x.get("company") or "").lower()):
        cells = [str(r.get(k) or "").replace("|", "/")[:40] for k, _ in _MD_COLS]
        cells.append(f"[apply]({r.get('apply_url')})")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_output(rounds, label, out_dir=YC_DIR):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    flat = [{"round": name, **{k: r.get(k, "") for k in CACHE_COLUMNS}}
            for name, rs in rounds.items() for r in rs]
    xlsx_path = out_dir / f"yc-roles-{label}.xlsx"                  # XLSX-only (no CSV)
    write_xlsx(flat, xlsx_path, ["round"] + CACHE_COLUMNS)
    md_path = out_dir / f"yc-roles-{label}.md"
    total = sum(len(rs) for rs in rounds.values())
    with open(md_path, "w") as f:
        f.write(f"# YC roles — {label} ({total} across {len(rounds)} round(s))\n\n")
        for name, rs in rounds.items():
            f.write(f"## {name} — {len(rs)}\n\n{_md_table(rs)}\n\n")
    return xlsx_path, md_path


# ---------------------------------------------------------------- CLI ----
def main():
    ap = argparse.ArgumentParser(description="Standardized YC role fetch + filter (public data).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pf = sub.add_parser("fetch", help="Pull all hiring-company jobs into the cache (~20s).")
    pf.add_argument("--max-workers", type=int, default=12)

    pq = sub.add_parser("filter", help="Filter the cache into a standardized CSV + markdown table.")
    pq.add_argument("--job-type", default="all",
                    choices=["all", "internship", "full-time", "contract"])
    pq.add_argument("--max-experience-years", type=int, default=None,
                    help="Drop roles requiring more than N years (interns/new-grads pass).")
    pq.add_argument("--location", default="all",
                    choices=["all", "remote", "sf", "us-remote", "both"],
                    help="`both` = separate remote + SF rounds.")
    pq.add_argument("--sponsorship", default="all",
                    choices=["all", "sponsors", "no-citizen-only"])
    pq.add_argument("--label", default=None, help="Output name (default derived from filters).")
    args = ap.parse_args()

    if args.cmd == "fetch":
        rows = fetch_all(max_workers=args.max_workers)
        path = write_cache(rows)
        print(f"[yc_roles] fetched {len(rows)} jobs from hiring companies -> {path}")
        return

    rows = apply_filters(load_cache(), job_type=args.job_type,
                         max_experience_years=args.max_experience_years,
                         sponsorship=args.sponsorship)
    rounds = rounds_for(rows, args.location)
    label = args.label or "-".join(p for p in [
        args.job_type if args.job_type != "all" else "",
        f"le{args.max_experience_years}yr" if args.max_experience_years is not None else "",
        args.location if args.location != "all" else "",
        args.sponsorship if args.sponsorship != "all" else "",
    ] if p) or "all"
    xlsx_path, md_path = write_output(rounds, label)
    counts = " · ".join(f"{n} {len(rs)}" for n, rs in rounds.items())
    print(f"[yc_roles] {sum(len(rs) for rs in rounds.values())} roles ({counts}) -> {xlsx_path} + {md_path}")


if __name__ == "__main__":
    main()
