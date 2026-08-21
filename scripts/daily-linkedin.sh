#!/bin/bash
# Daily sourcing -> Codex Layer-2 screen. Run by launchd every morning at 09:00.
# Three channels, each -> outputs/<source>/roles-<date>.xlsx (25-col schema, incl. the point of
# contact carried through for Stage 3):
#
#   LinkedIn : past-24h SF+remote roles (valig)                 -> outputs/linkedin/roles-<date>.xlsx
#   Ashby    : past-24h across all ATS boards (free)            -> outputs/ashby/roles-<date>.xlsx
#   YC       : new YC roles (yc_waas metadata -> JD backfill)   -> outputs/yc/roles-<date>.xlsx
#
# A final merge consolidates all three into ONE roster for the day:
#   outputs/daily/roles-<date>.xlsx  <- the single sheet to open each morning (source column marks the channel)
#
# --new-only keeps just roles newly captured this run, so each morning screens only what's new
# (no re-paying Codex for roles already seen).

set -u
export PATH="/opt/homebrew/bin:/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin"
PY="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
REPO="/Users/lizhenrong/ai-cold-email-campaign-kit"
LOG="$REPO/outputs/_cron.log"

cd "$REPO" || { echo "$(date) cannot cd to $REPO" >> "$LOG"; exit 1; }

screen () {  # $1 = source folder
  local cand="$REPO/outputs/$1/candidates.xlsx"
  if [ -f "$cand" ]; then "$PY" -m lib.layer2 "$cand"; else echo "[daily] no $1 candidates — skipping Layer 2"; fi
}

{
  echo ""
  echo "===== $(date '+%Y-%m-%d %H:%M:%S') daily sourcing run ====="

  # --- LinkedIn: past-24h (spends Apify credits) ---
  echo "--- linkedin ---"
  "$PY" -m lib.sweep linkedin --hours-old 24 --new-only
  screen linkedin

  # --- Ashby: past-24h across all ATS boards (free; full JDs + dates already, no backfill) ---
  echo "--- ashby ---"
  "$PY" -m lib.sweep ashby --hours-old 24 --new-only
  screen ashby

  # --- YC: sweep = Layer 1a (metadata gate) -> JD backfill -> Layer 1b (JD re-screen), all inside
  #         `sweep waas` (finalize=True), so YC reaches Layer 2 as screened as every other source ---
  echo "--- yc ---"
  "$PY" -m lib.sweep waas --new-only
  screen yc

  # --- consolidate all three channels' Layer-2 survivors -> outputs/daily/roles-<date>.xlsx ---
  echo "--- daily merge ---"
  "$PY" -m lib.daily

  echo "===== done $(date '+%H:%M:%S') ====="
} >> "$LOG" 2>&1
