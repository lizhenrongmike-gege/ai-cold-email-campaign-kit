"""Backfill the full JD text into contacts.csv from the Stage-2 signals-filtered.csv.

Stage 2 keeps the full `description`; the contacts contract dropped it. This joins it back
by `dedupe_key` so Stage 4 can distill it to a role mandate.
"""
import csv

from lib.draft import WORKLIST_COLUMNS, load_worklist


def backfill_jd_text(contacts_path, signals_filtered_path, out_path):
    jd_by_key = {}
    with open(signals_filtered_path, newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("dedupe_key") or "").strip()
            if key:
                jd_by_key[key] = (row.get("description") or "").strip()

    records = load_worklist(contacts_path)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=WORKLIST_COLUMNS)
        w.writeheader()
        for r in records:
            if not r.jd_text.strip():
                r.jd_text = jd_by_key.get(r.dedupe_key.strip(), "")
            w.writerow({c: getattr(r, c) for c in WORKLIST_COLUMNS})
    return len(records)
