"""
Consolidate a day's per-channel Layer-2 survivors into ONE daily roster.

The daily job runs each channel (LinkedIn / Ashby / YC) through Layer 2 into its own
`outputs/<source>/roles-<date>.xlsx`. This gathers those same-schema files into a single
`outputs/daily/roles-<date>.xlsx` — the one sheet to open each morning, with the `source`
column telling you which channel each row came from. Missing channels (nothing new that day)
are simply skipped, so one quiet source never blocks the merge.

    python3 -m lib.daily                 # merge today's channels -> outputs/daily/roles-<today>.xlsx
    python3 -m lib.daily --date 2026-07-26
"""
import argparse
from datetime import date
from pathlib import Path

from lib.exporters import read_rows, write_xlsx

OUT_ROOT = Path("outputs")
DAILY_SOURCES = ["linkedin", "ashby", "yc"]   # the channels the daily job sweeps


def merge_daily(day=None, sources=DAILY_SOURCES, out_root=OUT_ROOT):
    """Concatenate each `<out_root>/<source>/roles-<day>.xlsx` into
    `<out_root>/daily/roles-<day>.xlsx`. Returns (out_path_or_None, per_source_counts)."""
    day = day or date.today().isoformat()
    out_root = Path(out_root)

    columns, merged, counts = [], [], {}
    for src in sources:
        path = out_root / src / f"roles-{day}.xlsx"
        if not path.exists():
            counts[src] = None                       # channel didn't run / produced no roles file
            continue
        rows = read_rows(path)
        counts[src] = len(rows)
        for r in rows:
            for c in r:                              # keep first-seen column order, union any extras
                if c not in columns:
                    columns.append(c)
        merged.extend(rows)

    if not merged:
        return None, counts

    out_path = out_root / "daily" / f"roles-{day}.xlsx"
    write_xlsx(merged, out_path, columns)
    return out_path, counts


def main():
    ap = argparse.ArgumentParser(
        description="Merge a day's per-channel Layer-2 rosters -> outputs/daily/roles-<date>.xlsx")
    ap.add_argument("--date", default=None, help="ISO day to merge (default today).")
    ap.add_argument("--sources", nargs="*", default=DAILY_SOURCES,
                    help="Channel folders to merge (default: linkedin ashby yc).")
    args = ap.parse_args()
    out_path, counts = merge_daily(day=args.date, sources=args.sources)
    summary = ", ".join(f"{s}={'-' if n is None else n}" for s, n in counts.items())
    if out_path:
        print(f"[daily] merged {sum(n for n in counts.values() if n)} roles ({summary}) -> {out_path}")
    else:
        print(f"[daily] no per-channel roles found ({summary}) — nothing merged")


if __name__ == "__main__":
    main()
