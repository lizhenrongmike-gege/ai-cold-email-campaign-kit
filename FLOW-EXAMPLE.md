# Flow Example — TiltIt Outbound, Tier 1 (real run)

> A complete, repeatable walkthrough of the pipeline using one real run.
> Goal: find US video agencies (50+ employees), score them, keep only Tier 1,
> find verified decision-makers, write personalized copy, load into Saleshandy (no send).
> Test cap = 5 leads. Every command below was actually run and produced the outputs shown.

---

## The 4-step flow

```
[1] SCORE         → Apollo company search        → outputs/companies.csv
[2a] ICP SCORE    → apply scoring-criteria.md    → outputs/companies-scored.csv
[2b] FIND CONTACTS→ Apollo people + email reveal → outputs/contacts.csv  (Tier 1 only)
[3] WRITE COPY    → copy-frameworks.md           → outputs/email-sequences.md
[4] DEPLOY        → load into Saleshandy          → live in sequence (NOT activated)
```

---

## [1] SCORE — find target companies (US, 50+ employees)

```bash
python3 lib/apollo_client.py --companies --limit 5 \
  --locations "United States" --min-employees 50
```

Result (`outputs/companies.csv`):

| Company | Domain |
|---|---|
| Promo Video Lab | promovideolab.com |
| Vyond | vyond.com |
| Nebo Agency | neboagency.com |
| Caravan | wearecaravan.tv |
| CARTEL Editing & Post-Production | cartel.tv |

**Lesson learned (kept in the keyword filter):** loosening to 50+ employees with broad
keywords ("tutorials", "content") pulled in Amazon / Netflix / Apple. Fixed by using
agency-specific keywords ("video production agency", "post production studio", ...) and
capping company size at 1000 employees so results stay sellable agencies, not enterprises.

Override filters anytime:
```bash
# different country / tighter size band
python3 lib/apollo_client.py --companies --limit 10 --locations "United Kingdom" --min-employees 100
```

---

## [2a] ICP SCORE — apply the rubric

Enrich each company with Apollo first (real employee count / industry / revenue), then score
0-100 across the 6 factors in `scoring-criteria.md` and assign a tier. Written to
`outputs/companies-scored.csv`:

| Company | Emp | Score | Tier | Note |
|---|---|---|---|---|
| CARTEL Editing & Post-Production | 57 | 85 | 1 | Pure editing/post studio. Core ICP. |
| Caravan | 91 | 83 | 1 | Post + animation + finishing house. |
| Promo Video Lab | 280 | 69 | 2 | Right industry, 280 emp = slower adoption. |
| Nebo Agency | 140 | 62 | 2 | Marketing agency, video secondary. |
| Vyond | 280 | 60 | 2 | RISK: video-creation PLATFORM (competitor). DQ manually. |

**Judgment call:** Vyond scored Tier 2 on surface signals but is a competing product, so it
gets dropped. The rubric scores; a human still vets fit.

---

## [2b] FIND CONTACTS — decision-makers at Tier 1 only

```bash
python3 lib/apollo_client.py --contacts \
  --from companies-scored.csv --tier 1 --limit 5
```

Result (`outputs/contacts.csv`):

| Company | Decision-Maker | Title | Email | Status |
|---|---|---|---|---|
| CARTEL | Lauren Bleiweiss | Partner / Managing Director | lauren@cartel.tv | verified |
| Caravan | Bernardo Marentes | Head of Creative & Partner | bernardo@wearecaravan.tv | verified |

**How it works under the hood:** Apollo's `mixed_people/api_search` is gated on
`person_seniorities` (titles over-filter to 0 on small shops), candidates are ranked locally
by title keyword, then enriched via `people/match` (`reveal_personal_emails:true`). Verified
emails win; best-available is the fallback. Both Tier 1 picks were Partners (budget owners).

---

## [3] WRITE COPY — personalized Direct Value Prop sequences

Tier 1 → Direct Value Prop framework (from `copy-frameworks.md`). Claude writes
`outputs/email-sequences.md`: a 4-step sequence per contact (Day 1 / 3 / 7 / 12), each with a
merge-tag version (loads into Saleshandy) + a resolved preview (QA).

Personalization per studio:
- **Lauren / CARTEL** — "your editors spend real hours...", "client footage never leaves the machine" (privacy hook for a post house).
- **Bernardo / Caravan** — "across a full slate of branded work", "creative teams" (matches Head of Creative).

Copy rules enforced: no em-dashes, subjects under 50 chars, no "no X, no Y, no Z" tricolon.

---

## [4] DEPLOY — load into Saleshandy (do NOT send)

```bash
# see sequences + step ids
python3 lib/saleshandy_client.py --list

# preview payload, send nothing
python3 lib/saleshandy_client.py --deploy --sequence 4bwbDdvdaE --step Y8aLp66raN --dry-run

# load prospects only, never activate
python3 lib/saleshandy_client.py --deploy --sequence 4bwbDdvdaE --step Y8aLp66raN --no-activate
```

Result:
```
Import queued (2 prospects) requestId=...
  import completed (2 prospects in sequence)
✅ Loaded 2 prospects into sequence 4bwbDdvdaE. NOT activated (load-only). Nothing will send.
```

Prospects are tagged `tiltit-tier1`. To go fully live later: connect an active sending inbox
to the sequence in the Saleshandy UI, then re-run `--deploy` WITHOUT `--no-activate` (import is
idempotent via `conflictAction:overwrite`). To undo a load: `--remove --sequence <id>`.

---

## Full flow in one block

```bash
cd ~/Desktop/ai-cold-email-campaign

# 1. companies (US, 50+)
python3 lib/apollo_client.py --companies --limit 5 --locations "United States" --min-employees 50
# 2a. score → companies-scored.csv (Claude applies scoring-criteria.md)
# 2b. contacts at Tier 1 only
python3 lib/apollo_client.py --contacts --from companies-scored.csv --tier 1 --limit 5
# 3. copy → email-sequences.md (Claude applies copy-frameworks.md)
# 4. load into Saleshandy, no send
python3 lib/saleshandy_client.py --deploy --sequence <SEQ_ID> --step <STEP_ID> --no-activate
```

## CLI flag reference

| Flag | Step | Purpose |
|---|---|---|
| `--companies` / `--contacts` | 1 / 2 | which Apollo search to run |
| `--limit N` | 1 / 2 | cap leads (default 5, the test cap) |
| `--locations "United States"` | 1 | company HQ filter |
| `--min-employees 50` | 1 | size floor (50 / 100 / 200, capped at 1000) |
| `--from companies-scored.csv` | 2 | read companies from the scored file |
| `--tier 1` | 2 | only target this tier |
| `--list` | 4 | show sequences + step ids |
| `--dry-run` | 4 | print payload, send nothing |
| `--no-activate` | 4 | load prospects only, never send |
| `--remove --sequence <id>` | 4 | undo a load |
