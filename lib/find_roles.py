"""
find-roles — Stage 1+2 multi-source role finder. Sweeps enabled sources, applies the
deterministic gates (recency, location, Layer 1), and writes outputs/candidates.csv for the
agent to finish with a Layer-2 fit pass (see find-roles.md). No Stage 3/4.
"""
import argparse
import csv
import time
from datetime import date, datetime
from pathlib import Path

from lib.contract import COLUMNS, DiscoveryQuery, to_row
from lib.discovery import run_discovery, load_seen_map
from lib.exporters import write_xlsx
from lib.filtering import SORT_RANK, load_signals
from lib.filters.layer1 import classify_layer1
from lib.filters.location import matches_location
from lib.filters.recency import within_hours
from lib.filters.role_category import matches_role_category
from lib.sources.registry import build_adapters

OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"
CANDIDATE_COLUMNS = COLUMNS + ["layer1_action", "layer1_label", "first_seen"]


def sweep(query, sources=None, broad=False, discover=run_discovery, captured=None):
    """Run each source adapter, ISOLATING failures. One source raising (bad token, board
    down) must not abort the sweep. Returns {source_name: n_new | None(=failed)}."""
    captured = captured or datetime.now().isoformat(timespec="seconds")
    results = {}
    adapters = build_adapters(query, sources, broad)
    for i, adapter in enumerate(adapters, 1):
        print(f"[sweep] ({i}/{len(adapters)}) {adapter.name}: fetching…", flush=True)
        t0 = time.perf_counter()
        try:
            new = discover(adapter, query, captured)
            n = len(new) if new is not None else 0
            results[adapter.name] = n
            print(f"[sweep] {adapter.name}: {n} new ({time.perf_counter() - t0:.0f}s)", flush=True)
        except Exception as e:
            print(f"[sweep] {adapter.name}: FAILED after {time.perf_counter() - t0:.0f}s "
                  f"({type(e).__name__}: {e})", flush=True)
            results[adapter.name] = None
    return results


def gather_candidates(signals, hours_old, location_mode, now=None, seen_map=None, since=None,
                      sources=None):
    """Apply source + recency + location + role-function + Layer 1 gates; return ranked rows.

    `sources` (when given) restricts candidates to those swept sources — the fix for a preset
    like `yc` that must return only its own source, not every row in the shared signals.csv.

    Each row is tagged with `first_seen` (capture time, from `seen_map`). Dateless sources
    (YC exposes no `date_posted`) fall back to `first_seen`/`captured_date` for recency, so a
    postless-but-freshly-captured row still passes. When `since` is set, only rows first
    captured at/after that ISO time survive — this is how Layer 2 targets the newest batch.
    """
    seen_map = seen_map or {}
    allowed_sources = set(sources) if sources else None
    rows = []
    for s in signals:
        if s.signal_type != "job_posting":
            continue
        if allowed_sources is not None and s.source not in allowed_sources:
            continue                                                          # only the swept sources
        first_seen = seen_map.get(s.dedupe_key, "")
        effective_date = s.date_posted or first_seen or s.captured_date       # dateless (YC) → capture time
        if not within_hours(effective_date, hours_old, now=now):
            continue
        if not matches_location(s, location_mode):
            continue
        if not matches_role_category(s):                                       # off-function → drop (YC only; no-op for untagged sources)
            continue
        if since and (not first_seen or first_seen < since):
            continue                                                          # not in the target batch
        decision = classify_layer1(s)
        if decision.action == "reject":
            continue
        row = {c: "" for c in CANDIDATE_COLUMNS}
        row.update(to_row(s))
        row["layer1_action"] = decision.action
        row["layer1_label"] = decision.label
        row["first_seen"] = first_seen
        rows.append(row)
    rows.sort(key=lambda r: r.get("date_posted", ""), reverse=True)          # freshest first
    rows.sort(key=lambda r: SORT_RANK.get(r["layer1_action"], 9))            # boost->neutral->demote
    return rows


def write_candidates(rows, out_dir=OUT):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "candidates.xlsx"                              # XLSX-only (no CSV twin)
    write_xlsx(rows, path, CANDIDATE_COLUMNS)
    return path


def run_find_roles(sources=None, hours_old=168, location_mode="both", tracks=None,
                   limit=200, broad=False, signals_path=SIGNALS, out_dir=OUT,
                   discover=run_discovery, since=None, new_only=False, seen_path=None):
    tracks = tracks or ["ai_eng", "gtm_eng"]
    run_start = datetime.now().isoformat(timespec="seconds")
    query = DiscoveryQuery(tracks=tracks, locations=[], hours_old=hours_old, limit=limit)
    results = sweep(query, sources, broad, discover=discover, captured=run_start)

    ok = " · ".join(f"{k}:{v}" for k, v in results.items() if v is not None)
    failed = [k for k, v in results.items() if v is None]
    print(f"[sweep] {ok or '(no sources)'}"
          + (f" · FAILED: {', '.join(failed)}" if failed else ""))

    if new_only:                                   # only what THIS sweep newly captured
        since = run_start
    signals = load_signals(signals_path)
    seen_map = load_seen_map(seen_path)
    rows = gather_candidates(signals, hours_old, location_mode, seen_map=seen_map, since=since,
                             sources=sources)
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
    ap.add_argument("--since", default=None,
                    help="Only candidates first captured at/after this ISO time "
                         "(e.g. 2026-07-19 or 2026-07-19T14:00:00).")
    ap.add_argument("--new-only", action="store_true",
                    help="Only roles newly captured in THIS sweep (shorthand for --since <run start>).")
    args = ap.parse_args()

    sources = [s.strip() for s in args.sources.split(",") if s.strip()] or None
    tracks = [args.track] if args.track else ["ai_eng", "gtm_eng"]
    path, n = run_find_roles(
        sources=sources, hours_old=args.hours_old, location_mode=args.location,
        tracks=tracks, limit=args.limit, broad=args.broad,
        since=args.since, new_only=args.new_only,
    )
    print(f"[find-roles] {n} candidates -> {path}")
    print("Next: agent applies Layer 2 per find-roles.md -> outputs/roles-<date>.md")
