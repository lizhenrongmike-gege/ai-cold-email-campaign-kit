"""
YC source adapter. Reads YC company data from the maintained yc-oss/api static JSON
(no auth/key, updated daily), filters to small and (optionally) actively-hiring
companies, and emits HiringSignal records (signal_type="yc_batch_listing").
Discovery only.

CLI:
    python3 -m lib.sources.yc --batch summer-2025 --max-team-size 15 --limit 50
    python3 -m lib.sources.yc --batch summer-2025 --hiring-only --max-team-size 15
"""
import argparse
from datetime import date

import requests

from lib.contract import HiringSignal, DiscoveryQuery, registrable_domain
from lib.discovery import run_discovery

YC_OSS_BATCH_URL = "https://yc-oss.github.io/api/batches/{batch}.json"


class YCAdapter:
    name = "yc"

    def __init__(self, batch, max_team_size=15, hiring_only=False, captured_date=None):
        self.batch = batch
        self.max_team_size = max_team_size
        self.hiring_only = hiring_only
        self.captured_date = captured_date or date.today().isoformat()

    @staticmethod
    def normalize(rec, captured_date):
        slug = rec.get("slug", "")
        tags = rec.get("tags") if isinstance(rec.get("tags"), list) else []
        return HiringSignal(
            source="yc",
            signal_type="yc_batch_listing",
            company=rec.get("name", ""),
            signal_url=rec.get("url")
            or (f"https://www.ycombinator.com/companies/{slug}" if slug else ""),
            captured_date=captured_date,
            domain=registrable_domain(rec.get("website", "")),
            location=rec.get("all_locations", ""),
            headcount=str(rec.get("team_size", "")),
            description=rec.get("long_description", "") or rec.get("one_liner", ""),
            raw_notes=" | ".join(p for p in [
                rec.get("batch", ""),
                rec.get("one_liner", ""),
                "hiring" if rec.get("isHiring") else "",
                "|".join(tags[:6]),
            ] if p),
        )

    def _fetch_raw(self):
        r = requests.get(YC_OSS_BATCH_URL.format(batch=self.batch), timeout=30)
        r.raise_for_status()
        return r.json()

    def fetch(self, query):
        out = []
        for rec in self._fetch_raw():
            ts = rec.get("team_size") or 0
            if self.max_team_size and isinstance(ts, int) and ts > self.max_team_size:
                continue
            if self.hiring_only and not rec.get("isHiring"):
                continue
            out.append(self.normalize(rec, self.captured_date))
            if len(out) >= query.limit:
                break
        return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Pull YC companies from yc-oss/api -> signals.csv")
    ap.add_argument("--batch", required=True, help="batch slug, e.g. summer-2025")
    ap.add_argument("--max-team-size", type=int, default=15)
    ap.add_argument("--hiring-only", action="store_true")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    adapter = YCAdapter(args.batch, args.max_team_size, args.hiring_only)
    query = DiscoveryQuery(tracks=[], locations=[], limit=args.limit)
    new = run_discovery(adapter, query, adapter.captured_date)
    print(f"[1] DISCOVER (yc): {len(new)} new signals -> outputs/signals.csv")
