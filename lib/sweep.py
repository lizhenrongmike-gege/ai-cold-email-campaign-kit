"""
Stage-1 sweep CLI — run a named preset with the recency window as the only knob.

    python3 -m lib.sweep all  --hours-old 72     # every source, last 72h  -> outputs/candidates.csv
    python3 -m lib.sweep yc   --hours-old 168    # YC only, last 7 days
    python3 -m lib.sweep ashby                   # Ashby only, default 168h

All search parameters (sources, tracks, boards, locations, keywords) are baked into the
preset (see lib/presets.py). Only --hours-old is tunable. For ad-hoc/power runs with full
control, use the per-source adapter CLIs (e.g. `python3 -m lib.sources.jobspy --sites ...`).
"""
import argparse

from lib.presets import PRESETS, run_preset


def main():
    ap = argparse.ArgumentParser(
        description="Run a named Stage-1 sweep preset -> outputs/candidates.csv (then Layer 2)."
    )
    ap.add_argument("preset", choices=sorted(PRESETS),
                    help="preset: " + ", ".join(sorted(PRESETS)))
    ap.add_argument("--hours-old", type=int, default=168,
                    help="Recency window in hours (default 168 = 7 days). The main tunable.")
    ap.add_argument("--new-only", action="store_true",
                    help="Candidates = only roles newly captured in THIS sweep (fresh Layer-2 batch).")
    ap.add_argument("--since", default=None,
                    help="Candidates = only roles first captured at/after this ISO time.")
    args = ap.parse_args()

    path, n = run_preset(args.preset, hours_old=args.hours_old,
                         since=args.since, new_only=args.new_only)
    scope = " [new-only]" if args.new_only else (f" [since {args.since}]" if args.since else "")
    print(f"[sweep:{args.preset}] {n} candidates (last {args.hours_old}h){scope} -> {path}")
    print("Next: Layer 2 — dispatch the layer2-filter subagent (or per find-roles.md) "
          "-> outputs/roles-<date>.md")


if __name__ == "__main__":
    main()
