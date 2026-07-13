"""
find-roles — Stage 1+2 multi-source role finder. Sweeps enabled sources, applies the
deterministic gates (recency, location, Layer 1), and writes outputs/candidates.csv for the
agent to finish with a Layer-2 fit pass (see find-roles.md). No Stage 3/4.
"""
import argparse
import csv
from datetime import date
from pathlib import Path

from lib.contract import COLUMNS, DiscoveryQuery, to_row
from lib.discovery import run_discovery
from lib.filtering import SORT_RANK, load_signals
from lib.filters.layer1 import classify_layer1
from lib.filters.location import matches_location
from lib.filters.recency import within_hours
from lib.sources.registry import build_adapters

OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"
CANDIDATE_COLUMNS = COLUMNS + ["layer1_action", "layer1_label"]


def sweep(query, sources=None, broad=False, discover=run_discovery):
    """Run each enabled source adapter; each appends its new signals to signals.csv."""
    captured = date.today().isoformat()
    for adapter in build_adapters(query, sources, broad):
        discover(adapter, query, captured)


def gather_candidates(signals, hours_old, location_mode, now=None):
    """Apply recency + location + Layer 1 gates to role postings; return ranked rows."""
    rows = []
    for s in signals:
        if s.signal_type != "job_posting":
            continue
        if not within_hours(s.date_posted, hours_old, now=now):
            continue
        if not matches_location(s, location_mode):
            continue
        decision = classify_layer1(s)
        if decision.action == "reject":
            continue
        row = {c: "" for c in CANDIDATE_COLUMNS}
        row.update(to_row(s))
        row["layer1_action"] = decision.action
        row["layer1_label"] = decision.label
        rows.append(row)
    rows.sort(key=lambda r: r.get("date_posted", ""), reverse=True)          # freshest first
    rows.sort(key=lambda r: SORT_RANK.get(r["layer1_action"], 9))            # boost->neutral->demote
    return rows


def write_candidates(rows, out_dir=OUT):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "candidates.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CANDIDATE_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path


def run_find_roles(sources=None, hours_old=168, location_mode="both", tracks=None,
                   limit=200, broad=False, signals_path=SIGNALS, out_dir=OUT,
                   discover=run_discovery):
    tracks = tracks or ["ai_eng", "gtm_eng"]
    query = DiscoveryQuery(tracks=tracks, locations=[], hours_old=hours_old, limit=limit)
    sweep(query, sources, broad, discover=discover)
    signals = load_signals(signals_path)
    rows = gather_candidates(signals, hours_old, location_mode)
    return write_candidates(rows, out_dir), len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="find-roles: sweep sources + gate -> outputs/candidates.csv (then agent Layer 2)"
    )
    ap.add_argument("--sources", default="", help="Comma list of sources; empty = all enabled.")
    ap.add_argument("--hours-old", type=int, default=168, help="Recency window (default 168 = 7d).")
    ap.add_argument("--location", choices=["both", "remote", "sf"], default="both")
    ap.add_argument("--track", choices=["ai_eng", "gtm_eng"], default=None,
                    help="Optional: narrow to one profile. Default sweeps both.")
    ap.add_argument("--limit", type=int, default=200, help="Freshest N candidates per source.")
    ap.add_argument("--broad", action="store_true", help="Widen the title net (more recall).")
    args = ap.parse_args()

    sources = [s.strip() for s in args.sources.split(",") if s.strip()] or None
    tracks = [args.track] if args.track else ["ai_eng", "gtm_eng"]
    path, n = run_find_roles(
        sources=sources, hours_old=args.hours_old, location_mode=args.location,
        tracks=tracks, limit=args.limit, broad=args.broad,
    )
    print(f"[find-roles] {n} candidates -> {path}")
    print("Next: agent applies Layer 2 per find-roles.md -> outputs/roles-<date>.md")
