# AGENTS.md — Startup Role Sourcing Kit

Any coding agent (Codex, Claude Code, …) working in this repo: **start with
[`HANDOFF.md`](HANDOFF.md)** — it has the project context, the immediate next step
(Stage 2 / FILTER), and the key design choices. For full depth, read
`docs/superpowers/specs/2026-06-15-startup-role-sourcing-design.md` (the v2 design).

## Non-negotiables while you work here
- **No LLM API calls in the pipeline.** Mechanics = deterministic `python3` scripts;
  judgment = tool-neutral markdown you apply in-session (e.g. `2-filtering.md`). This kit
  is meant to run under any signed-in coding agent without metered API.
- **Draft-only, always** — no client sends email until the user explicitly changes it.
  Hard cap 25 drafts/run.
- **Keys from `.env` only**, never printed. `outputs/`, `GTM.docx`, `career_profile.yaml`
  stay gitignored.
- **Use maintained data sources, not hand-rolled scrapers** (YC = `yc-oss/api`, HN =
  official API, boards = `python-jobspy`). Adapters only normalize into `HiringSignal`.

## Environment
- `python3` / `pip3` only (no `python`). Use `requests` / `curl`, **not** stdlib `urllib`
  (SSL cert-verify fails here). Tests: `python3 -m pytest -q`.

> `CLAUDE.md` predates the v2 refactor and is partially stale on file names — where it
> disagrees with `HANDOFF.md` or the v2 spec, the latter win.
