# yc-roles — standardized YC role fetch + filter

The repeatable way to pull and slice YC roles. Replaces one-off scripts. Public data only
(`yc-oss/api` for the hiring-company list + each company's public Work-at-a-Startup page) —
**no LLM, no Apify, no auth, no credits.** Reaches the *entire* YC hiring set (~1,500 companies /
~5,300 jobs), not the ~29-company slice the parsebird Apify actor was capped at.

## Two steps

```bash
# 1. FETCH (network, ~20s) — refresh the cache of every hiring-company job. Run when you want
#    fresh data (e.g. daily). Writes outputs/yc-roles-cache.csv.
python3 -m lib.yc_roles fetch

# 2. FILTER (offline, instant, repeatable) — slice the cache into a CSV + markdown table.
python3 -m lib.yc_roles filter --job-type internship --location both --label internships
python3 -m lib.yc_roles filter --job-type full-time --max-experience-years 1 --location sf
python3 -m lib.yc_roles filter --location us-remote --sponsorship sponsors
```

Fetch once, filter as many times as you like — filtering never touches the network.

## Filter flags

| flag | values | meaning |
|---|---|---|
| `--job-type` | `all` · `internship` · `full-time` · `contract` | commitment (internships carry no experience floor) |
| `--max-experience-years N` | integer | drop roles requiring **> N** years; interns/`Any (new grads ok)`/`1+` all pass at `N>=1` |
| `--location` | `all` · `remote` · `sf` · `us-remote` · `both` | `both` = separate **remote** and **SF Bay** rounds (a "SF / Remote" role appears in both) |
| `--sponsorship` | `all` · `sponsors` · `no-citizen-only` | `sponsors` = `Will sponsor` or `visa not required`; `no-citizen-only` drops US-citizen-only |
| `--label NAME` | string | output filename stem (default derived from the filters) |

## Output

All YC outputs live under **`outputs/yc/`** (the source-level folder; see the scheme below):

- `outputs/yc/yc-roles-cache.csv` — the fetched cache of every hiring-company job.
- `outputs/yc/yc-roles-<label>.csv` — a `round` column plus the standardized fields:
  `company, slug, batch, team_size, industry, title, job_type, min_experience, sponsors_visa,
  equity, location, is_remote, apply_url`.
- `outputs/yc/yc-roles-<label>.md` — a readable markdown table per round, with apply links.

## outputs/ folder scheme

`outputs/` is organized by **source**, so runs don't pile up in one messy directory:

| path | holds |
|---|---|
| `outputs/signals.csv`, `outputs/seen.csv` | shared cross-source master store + dedupe ledger (stay at root) |
| `outputs/yc/` | everything YC (this tool's cache + tables, YC candidates/roles) |
| `outputs/jobspy/` | JobSpy sweep outputs |
| `outputs/full/` | the `all` (full multi-source) sweep — candidates, rejected, mixed-source roles |
| `outputs/ashby/` | Ashby-only sweep outputs |
| `outputs/_archive/` | old/legacy run artifacts |

Sweep presets route their `candidates.csv` into the matching folder automatically
(`lib/presets.py` → `Preset.folder`).

## Notes on the data

- **`min_experience`** is structured (`Any (new grads ok)` / `1+ years` / `3+ years` …) and is the
  experience floor — no JD parsing needed. **Internships have no floor** (it's blank), so filter
  them by `--job-type internship`, not by experience.
- **`sponsors_visa`** — ~68% of YC roles are `US citizen/visa only`; use `--sponsorship` to cut.
- **Role/function is NOT a field** here (unlike the Apify source) — derive it from the title if
  needed. `--job-type`, experience, location, and visa are the reliable structured cuts.
- **JD body is not included** (job detail pages are auth-gated). Discovery + these filters run on
  the metadata; fetch JDs only for a final shortlist (Stage 3/4).
