"""
YC Layer-1b — JD backfill + JD-aware re-screen. The second half of YC's split Layer 1.

YC discovery is metadata-only (fast, ~1,500 company pages), so `classify_layer1` first runs on
title + `minExperience` alone (**1a**) to decide which jobs are even worth a JD fetch. This module
then (1) backfills the full JD onto those survivors, and (2) **re-runs the exact same
`classify_layer1` gate with the JD now present (1b)** — dropping prose experience floors,
PhD/clearance, and other JD-only disqualifiers that 1a structurally could not see.

Net effect: a YC candidates file leaves this step screened by the SAME rules, on a populated JD,
as every other pipeline's — the uniform Layer-2-boundary contract. `sweep waas` runs this
automatically (see `lib/presets.py`), so YC is Layer-1-screened by default with no manual step;
Layer 2 stays a separate, explicit pass.

    python3 -m lib.yc_jd outputs/yc/candidates.xlsx      # backfill + 1b re-screen, in place
"""
import argparse
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from lib.contract import from_row
from lib.exporters import read_rows, write_xlsx
from lib.filters.layer1 import classify_layer1
from lib.filtering import SORT_RANK
from lib.sources.yc_waas import fetch_job_jd, _UA


def backfill_jds(path, max_workers=8, session=None):
    """Fill `description` (and refresh `signal_url` to the real apply URL) for yc_waas rows that
    lack a JD, in place. Returns (n_targets, n_filled)."""
    session = session or requests.Session()
    session.headers.setdefault("User-Agent", _UA)
    rows = read_rows(path)
    if not rows:
        return 0, 0
    targets = [r for r in rows
               if r.get("source") == "yc_waas" and not str(r.get("description") or "").strip()]

    def _one(r):
        m = re.search(r"(\d{5,})", str(r.get("signal_url") or ""))
        if not m:
            return
        jd, apply_url = fetch_job_jd(m.group(1), session)
        if jd:
            r["description"] = jd
            if apply_url:
                r["signal_url"] = apply_url

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        list(ex.map(_one, targets))

    filled = sum(1 for r in targets if str(r.get("description") or "").strip())
    write_xlsx(rows, path, list(rows[0].keys()))
    return len(targets), filled


def rescreen_layer1(path):
    """Layer-1b: re-run `classify_layer1` on each candidate now that the JD is populated, drop the
    new JD-based rejects, and re-tag `layer1_action`/`layer1_label` + re-sort (boost→neutral→
    demote). Idempotent for the metadata rules (survivors already passed 1a); the only new effect
    is JD-driven. Returns the surviving count."""
    rows = read_rows(path)
    if not rows:
        return 0
    cols = list(rows[0].keys())
    kept = []
    for r in rows:
        decision = classify_layer1(from_row(r))          # from_row rebuilds a signal from the xlsx row
        if decision.action == "reject":
            continue
        r["layer1_action"] = decision.action
        r["layer1_label"] = decision.label
        kept.append(r)
    kept.sort(key=lambda r: str(r.get("date_posted", "")), reverse=True)     # freshest first
    kept.sort(key=lambda r: SORT_RANK.get(r.get("layer1_action"), 9))        # boost→neutral→demote
    write_xlsx(kept, path, cols)
    return len(kept)


def finalize_yc_candidates(path, max_workers=8, session=None):
    """YC Layer-1b end to end: backfill JDs onto the 1a survivors, then JD-aware re-screen.
    Returns (path, kept_count) so callers (the `waas` preset) can report the post-1b total."""
    total, filled = backfill_jds(path, max_workers=max_workers, session=session)
    kept = rescreen_layer1(path)
    print(f"[yc_jd] backfilled {filled}/{total} JDs, Layer-1b kept {kept} -> {path}", flush=True)
    return path, kept


def main():
    ap = argparse.ArgumentParser(
        description="YC Layer-1b: backfill JDs + JD-aware re-screen a candidates xlsx (in place).")
    ap.add_argument("candidates", help="Path to outputs/yc/candidates.xlsx")
    ap.add_argument("--max-workers", type=int, default=8)
    args = ap.parse_args()
    finalize_yc_candidates(args.candidates, max_workers=args.max_workers)


if __name__ == "__main__":
    main()
