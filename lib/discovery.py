"""
Source-agnostic discovery core. Runs any SourceAdapter, dedupes against the shared
seen-store, and appends new signals (never clobbers).
"""
import csv
from pathlib import Path

from lib.contract import COLUMNS, compute_dedupe_key, to_row

OUT = Path(__file__).resolve().parent.parent / "outputs"
SIGNALS = OUT / "signals.csv"
SEEN = OUT / "seen.csv"
SEEN_COLUMNS = ["dedupe_key", "company", "source", "first_seen"]


def load_seen(path=None):
    path = Path(path or SEEN)
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        return {r["dedupe_key"] for r in csv.DictReader(f)}


def load_seen_map(path=None):
    """dedupe_key -> first_seen (ISO capture time). Lets the gate tag/filter by capture batch."""
    path = Path(path or SEEN)
    if not path.exists():
        return {}
    with open(path, newline="") as f:
        return {r["dedupe_key"]: r.get("first_seen", "") for r in csv.DictReader(f)}


def filter_new(signals, seen_keys):
    new, batch = [], set()
    for s in signals:
        k = s.dedupe_key
        if k and k not in seen_keys and k not in batch:
            new.append(s)
            batch.add(k)
    return new


def append_signals(signals, path=None):
    path = Path(path or SIGNALS)
    path.parent.mkdir(exist_ok=True)
    exists = path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if not exists:
            w.writeheader()
        for s in signals:
            w.writerow(to_row(s))
    return path


def record_seen(signals, captured_date, path=None):
    path = Path(path or SEEN)
    path.parent.mkdir(exist_ok=True)
    exists = path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SEEN_COLUMNS)
        if not exists:
            w.writeheader()
        for s in signals:
            w.writerow({"dedupe_key": s.dedupe_key, "company": s.company,
                        "source": s.source, "first_seen": captured_date})


def run_discovery(adapter, query, captured_date):
    signals = adapter.fetch(query)
    for s in signals:
        s.dedupe_key = compute_dedupe_key(s)
    new = filter_new(signals, load_seen())
    append_signals(new)
    record_seen(new, captured_date)
    return new
