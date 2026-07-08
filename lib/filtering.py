"""
Stage 2 filtering mechanics.

This module is intentionally deterministic. It applies Layer 1 to role-level
postings, writes reviewable per-track CSVs, and leaves Layer-2 fit judgment
columns blank for the in-session agent to fill from 2-filtering.md.
"""
import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

from lib.contract import COLUMNS, from_row, to_row
from lib.filters.layer1 import classify_layer1


OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"

EXTRA_COLUMNS = [
    "track",
    "kept",
    "cut_reason",
    "layer1_action",
    "layer1_label",
    "layer1_reason",
    "fit_label",
    "matched_anchor",
    "fit_reason",
    "evidence_level",
    "outreach_readiness",
    "why_now",
    "why_me",
    "artifact_angle",
    "missing_evidence",
    "next_action",
]
FILTER_COLUMNS = COLUMNS + EXTRA_COLUMNS
SORT_RANK = {
    "boost": 0,
    "neutral": 1,
    "demote": 2,
    "bypass": 3,
}


@dataclass(frozen=True)
class FilteringResult:
    filtered_path: Path
    rejected_path: Path
    filtered_count: int
    rejected_count: int


def load_signals(path):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return [from_row(r) for r in csv.DictReader(f)]


def in_track_scope(signal, track):
    hint = (signal.track_hint or "").strip()
    return not hint or hint == track


def evidence_level(signal):
    if signal.signal_type == "job_posting":
        return "role_text"
    if signal.signal_type == "yc_batch_listing":
        return "company_only"
    return "unknown"


def default_readiness(signal, kept):
    if not kept:
        return "rejected"
    if signal.signal_type == "yc_batch_listing":
        return "research_more"
    if signal.signal_type == "job_posting":
        return "agent_review"
    return "agent_review"


def default_next_action(signal, kept):
    if not kept:
        return "do_not_enrich"
    if signal.signal_type == "yc_batch_listing":
        return "find explicit role or artifact hook before enrichment"
    return "apply Layer 2 anchor classification"


def output_row(signal, track, decision, kept):
    row = {c: "" for c in FILTER_COLUMNS}
    row.update(to_row(signal))
    cut_reason = "" if kept else decision.reason
    row.update({
        "track": track,
        "kept": "true" if kept else "false",
        "cut_reason": cut_reason,
        "layer1_action": decision.action,
        "layer1_label": decision.label,
        "layer1_reason": decision.reason,
        "fit_label": "",
        "matched_anchor": "",
        "fit_reason": "",
        "evidence_level": evidence_level(signal),
        "outreach_readiness": default_readiness(signal, kept),
        "why_now": "",
        "why_me": "",
        "artifact_angle": "",
        "missing_evidence": "",
        "next_action": default_next_action(signal, kept),
    })
    return row


def filter_for_track(signals, track):
    survivors, rejects = [], []
    for signal in signals:
        if not in_track_scope(signal, track):
            continue
        decision = classify_layer1(signal)
        kept = decision.action != "reject"
        row = output_row(signal, track, decision, kept)
        if kept:
            survivors.append(row)
        else:
            rejects.append(row)
    survivors.sort(key=lambda r: (
        SORT_RANK.get(r["layer1_action"], 9),
        (r.get("company") or "").lower(),
        (r.get("title") or "").lower(),
    ))
    return survivors, rejects


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FILTER_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def run_filtering(signals_path=SIGNALS, out_dir=OUT, track="ai_eng"):
    signals = load_signals(signals_path)
    filtered, rejected = filter_for_track(signals, track)
    out_dir = Path(out_dir)
    filtered_path = write_csv(out_dir / track / "signals-filtered.csv", filtered)
    rejected_path = write_csv(out_dir / "rejected.csv", rejected)
    return FilteringResult(
        filtered_path=filtered_path,
        rejected_path=rejected_path,
        filtered_count=len(filtered),
        rejected_count=len(rejected),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Stage 2 FILTER: signals.csv -> per-track signals-filtered.csv"
    )
    ap.add_argument("--track", required=True, choices=["ai_eng", "gtm_eng"])
    ap.add_argument("--signals", default=str(SIGNALS), help="Input signals.csv path.")
    ap.add_argument("--out-dir", default=str(OUT), help="Output directory, default outputs/.")
    args = ap.parse_args()

    result = run_filtering(args.signals, args.out_dir, args.track)
    print(
        f"[2] FILTER ({args.track}): {result.filtered_count} kept -> {result.filtered_path}; "
        f"{result.rejected_count} rejected -> {result.rejected_path}"
    )
