"""
Saleshandy client — [4] DEPLOY.
Imports prospects from outputs/contacts.csv into a pre-created sequence, attaches the
sending inbox, and activates (resumes) the campaign.

Endpoints + auth verified against the Saleshandy OpenAPI spec
(https://open-api.saleshandy.com/api-doc-json). Auth header is x-api-key (NOT Bearer).

Usage:
    python lib/saleshandy_client.py --list
    python lib/saleshandy_client.py --deploy --sequence "<sequenceId>" [--inbox "<emailAccountId>"]
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("SALESHANDY_API_KEY")
BASE = "https://open-api.saleshandy.com/v1"
OUT = Path(__file__).resolve().parent.parent / "outputs"

HEADERS = {
    "Content-Type": "application/json",
    "x-api-key": API_KEY or "",
}


def _require_key():
    if not API_KEY or API_KEY == "your_saleshandy_key_here":
        sys.exit("ERROR: SALESHANDY_API_KEY missing/placeholder. Add it to .env")


def list_sequences():
    _require_key()
    r = requests.get(f"{BASE}/sequences", headers=HEADERS, timeout=30)
    r.raise_for_status()
    seqs = r.json().get("payload", [])
    if not seqs:
        print("No sequences found. Create one in the Saleshandy UI first.")
        return
    for s in seqs:
        steps = s.get("steps", [])
        first_step = steps[0]["id"] if steps else "(no steps)"
        print(f"seq {s.get('id')}  | {s.get('title')}  | active={s.get('active')}  | step1={first_step}")


def _get_first_step_id(sequence_id):
    r = requests.get(f"{BASE}/sequences", headers=HEADERS, timeout=90)
    r.raise_for_status()
    for s in r.json().get("payload", []):
        if str(s.get("id")) == str(sequence_id):
            steps = s.get("steps", [])
            if steps:
                return steps[0]["id"]
    sys.exit(f"Sequence {sequence_id} not found or has no steps. Create a step in the UI.")


def deploy(sequence_id, inbox_id=None, dry_run=False, step_id=None, no_activate=False):
    """Attach inbox → import contacts.csv prospects to step 1 → resume sequence.

    no_activate=True imports/loads only and never activates (nothing sends).
    """
    _require_key()
    contacts = OUT / "contacts.csv"
    if not contacts.exists():
        sys.exit("Run apollo_client.py --contacts first (need outputs/contacts.csv).")

    with open(contacts) as f:
        rows = [r for r in csv.DictReader(f) if r.get("email")]
    if not rows:
        sys.exit("No prospects with emails in contacts.csv.")

    if not step_id:
        step_id = _get_first_step_id(sequence_id)

    if dry_run:
        import json
        prospect_list = [{
            "First Name": r["first_name"], "Last Name": r["last_name"],
            "Email": r["email"], "Company": r["company"], "Job Title": r["title"],
        } for r in rows]
        print("DRY RUN — no API calls made. Would POST to "
              f"{BASE}/sequences/prospects/import-with-field-name:")
        print(json.dumps({
            "prospectList": prospect_list, "stepId": step_id,
            "conflictAction": "overwrite", "verifyProspects": False, "tags": ["tiltit-test"],
        }, indent=2))
        print(f"\nThen would resume sequence {sequence_id}. (skipped — dry run)")
        return

    # 1. attach sending inbox (optional — skip if already attached in UI)
    if inbox_id:
        att = requests.post(
            f"{BASE}/sequences/{sequence_id}/email-accounts/add",
            headers=HEADERS,
            json={"emailAccountIds": [inbox_id]},
            timeout=30,
        )
        att.raise_for_status()
        print(f"Attached inbox {inbox_id}")

    # 2. import prospects (Saleshandy uses display-name keys)
    prospect_list = [{
        "First Name": r["first_name"],
        "Last Name": r["last_name"],
        "Email": r["email"],
        "Company": r["company"],
        "Job Title": r["title"],
    } for r in rows]

    imp = requests.post(
        f"{BASE}/sequences/prospects/import-with-field-name",
        headers=HEADERS,
        json={
            "prospectList": prospect_list,
            "stepId": step_id,
            "conflictAction": "overwrite",
            "verifyProspects": False,
            "tags": ["tiltit-tier1"],
        },
        timeout=60,
    )
    imp.raise_for_status()
    request_id = imp.json().get("payload", {}).get("requestId")
    print(f"Import queued ({len(prospect_list)} prospects) requestId={request_id}")

    # 3. poll import status (Saleshandy reports payload.isCompleted: true)
    if request_id:
        for _ in range(15):
            st = requests.get(f"{BASE}/prospects/import-status/{request_id}", headers=HEADERS, timeout=30)
            if st.ok:
                payload = st.json().get("payload", {})
                if payload.get("isCompleted"):
                    print(f"  import completed ({len(prospect_list)} prospects in sequence)")
                    break
            time.sleep(2)

    # 4. activate (resume == launch) — SKIPPED when no_activate is set (load-only).
    if no_activate:
        print(f"\n✅ Loaded {len(prospect_list)} prospects into sequence {sequence_id}. "
              "NOT activated (load-only). Nothing will send.")
        return

    act = requests.post(
        f"{BASE}/sequences/status",
        headers=HEADERS,
        json={"sequenceIds": [sequence_id], "status": "resume"},
        timeout=30,
    )
    if act.status_code == 400:
        msg = act.json().get("message", act.text)
        print(f"\n⚠️  Prospects imported, but sequence NOT activated: {msg}")
        print("   Connect an active sending inbox to the sequence in the Saleshandy UI,")
        print("   then re-run --deploy (import is idempotent via conflictAction=overwrite).")
        return
    act.raise_for_status()
    print(f"Sequence {sequence_id} is LIVE 🚀")


def remove_prospects(sequence_id):
    """Undo a test import: mark contacts.csv prospects as 'finished' in the sequence.

    Saleshandy has no hard-delete; PATCH /v1/prospects/status with status=finished
    stops them. It needs prospect IDs, so we resolve emails -> ids first.
    """
    _require_key()
    contacts = OUT / "contacts.csv"
    with open(contacts) as f:
        emails = [r["email"] for r in csv.DictReader(f) if r.get("email")]

    # resolve prospect ids in this sequence by email
    pros = requests.post(
        f"{BASE}/sequences/{sequence_id}/prospects",
        headers=HEADERS,
        json={"page": 1, "pageSize": 100},
        timeout=30,
    )
    ids = []
    if pros.ok:
        for p in pros.json().get("payload", {}).get("prospects", pros.json().get("payload", [])):
            if isinstance(p, dict) and p.get("email") in emails:
                ids.append(p.get("id") or p.get("prospectId"))
    ids = [i for i in ids if i]
    if not ids:
        print("Could not resolve prospect ids via API. Remove the 2 test prospects "
              "in the Saleshandy UI prospect list (tag: tiltit-test).")
        return

    r = requests.patch(
        f"{BASE}/prospects/status",
        headers=HEADERS,
        json={"prospectIds": ids, "sequenceId": sequence_id, "status": "finished"},
        timeout=30,
    )
    if r.ok:
        print(f"Marked {len(ids)} test prospects as finished in {sequence_id}")
    else:
        print(f"Status update returned {r.status_code}: {r.text[:200]}")
        print("(Remove them in the Saleshandy UI prospect list, tag: tiltit-test.)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="list sequences + step ids")
    ap.add_argument("--deploy", action="store_true", help="import contacts + activate")
    ap.add_argument("--sequence", help="Saleshandy sequence id")
    ap.add_argument("--inbox", help="email account id to attach (optional)")
    ap.add_argument("--step", help="step id to import into (skips slow re-fetch)")
    ap.add_argument("--dry-run", action="store_true", help="print payload, send nothing")
    ap.add_argument("--no-activate", action="store_true", help="load prospects only, never activate/send")
    ap.add_argument("--remove", action="store_true", help="undo: remove contacts.csv prospects from sequence")
    args = ap.parse_args()

    if args.list:
        list_sequences()
    elif args.remove:
        if not args.sequence:
            sys.exit("--remove needs --sequence <id>")
        remove_prospects(args.sequence)
    elif args.deploy:
        if not args.sequence:
            sys.exit("--deploy needs --sequence <id>")
        deploy(args.sequence, args.inbox, args.dry_run, args.step, args.no_activate)
    else:
        ap.print_help()
