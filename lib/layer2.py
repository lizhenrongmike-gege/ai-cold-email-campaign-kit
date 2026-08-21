"""
Standardized Stage-2 Layer-2 runner. Replaces the ad-hoc "hand-build a `codex exec`, chunk it,
reconcile URLs, validate, export" dance with one command:

    python3 -m lib.layer2 outputs/linkedin/candidates.csv
    python3 -m lib.layer2 outputs/yc/candidates.csv --prompt prompts/layer2-gtm-intern.md

Flow (the tool owns every write; Codex only judges):
  1. chunk the candidates (default 75/chunk) so the model never skims a huge file;
  2. run Codex (gpt-5.4-mini by default, on your ChatGPT plan — no metered API) per chunk to
     JUDGE each row and emit keepers;
  3. **reconcile** every keeper back to the real input row by company+title, taking the true
     `apply_url` from the input — so a hallucinated LLM URL is impossible, and a keeper that
     matches no input row is dropped;
  4. write `outputs/<source>/<label>.csv` + `.xlsx`.
"""
import argparse
import csv
import os
import re
import shutil
import signal
import subprocess
from datetime import date
from pathlib import Path

from lib.exporters import write_xlsx, read_rows

csv.field_size_limit(10 ** 9)

# Codex emits these (used only to MATCH back to the input); the written sheet carries the full
# candidate schema + the three judgment columns below.
CODEX_COLUMNS = ["fit_label", "track", "company", "role_title", "location", "apply_url", "why"]
JUDGMENT_COLUMNS = ["fit_label", "track", "why"]
DEFAULT_PROMPT = "prompts/layer2-filter.md"
# Hard per-chunk wall-clock bound. Codex occasionally stalls idle-waiting on the model API; a
# stalled chunk is killed (the WHOLE process group) and skipped, never left to hang the run.
CHUNK_TIMEOUT_S = 900        # 15 min; raise if healthy chunks legitimately need longer


def chunk(rows, size):
    return [rows[i:i + size] for i in range(0, len(rows), size)]


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def reconcile(keepers, input_rows):
    """Rejoin each Codex keeper to its real input row by (company, title) and return the FULL
    candidate row merged with the judgment (fit_label/track/why). Every data field — url,
    people, layer1_label, salary, JD… — comes from the input, never the LLM. A keeper that
    matches no input row is dropped. Returns (merged_rows, n_dropped_unmatched)."""
    exact = {(_norm(r.get("company")), _norm(r.get("title"))): r for r in input_rows}
    by_company = {}
    for r in input_rows:
        by_company.setdefault(_norm(r.get("company")), []).append(r)

    merged, dropped = [], 0
    for k in keepers:
        row = exact.get((_norm(k.get("company")), _norm(k.get("role_title"))))
        if not row:                                               # fuzzy: same company, title prefix overlap
            kt = _norm(k.get("role_title"))
            for r in by_company.get(_norm(k.get("company")), []):
                rt = _norm(r.get("title"))
                if kt and rt and (kt[:18] in rt or rt[:18] in kt):
                    row = r
                    break
        if not row:
            dropped += 1
            continue
        full = dict(row)                                          # ALL candidate columns
        full.update(fit_label=k.get("fit_label", ""), track=k.get("track", ""), why=k.get("why", ""))
        merged.append(full)
    return merged, dropped


def _run_bounded(cmd, input_text, timeout, stderr_path=None):
    """Run `cmd`, feeding `input_text` to stdin, bounded to `timeout` seconds. Returns True if the
    process exited on its own, False if it was killed for exceeding the deadline.

    `codex exec` spawns a child process that keeps the output pipe open, which defeats
    `subprocess.run(timeout=...)`: the timeout kills the wrapper, but the reap then blocks forever
    on the orphan's open pipe. So we start codex in its OWN process group (`start_new_session`) with
    no inherited pipes to hold, and on timeout hard-kill the ENTIRE group — orphan included.

    If `stderr_path` is given, codex's stderr goes to that FILE (not a pipe — a pipe would
    reintroduce the reap-hang) so a stall leaves a post-mortem to inspect."""
    err = open(stderr_path, "w") if stderr_path else subprocess.DEVNULL
    try:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err,
            text=True, start_new_session=True)
        try:
            proc.communicate(input=input_text, timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)     # kill the whole group, not just codex
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.communicate(timeout=30)                         # reap; the group is dead so this returns
            except subprocess.TimeoutExpired:
                proc.kill()
            return False
    finally:
        if stderr_path:
            err.close()


def _tail(path, n):
    """Last `n` non-empty lines of a file, ' | '-joined, or '' if it can't be read."""
    try:
        with open(path, errors="replace") as f:
            lines = [ln.strip() for ln in f if ln.strip()]
        return " | ".join(lines[-n:])
    except OSError:
        return ""


def _codex_judge_chunk(chunk_path, out_path, model, effort, prompt_text, retries=1):
    """Run one Codex chunk, with a one-shot retry when it's group-killed for stalling (a transient
    codex/API idle-hang, seen mostly on a run's first chunk — the retry recovers the chunk's rows
    instead of losing all ~50 to the stall). A clean exit is never retried, even at 0 keepers.
    Codex writes only keepers to `out_path`; we re-derive trustworthy fields in reconcile()."""
    instr = (
        f"Run the Stage-2 Layer-2 fit filter defined in the <stdin> block on THIS repo. "
        f"INPUT: {chunk_path} (a chunk of Layer-1-passed candidates, both tracks, each with a full "
        f"description). Read 2-filtering.md and career_profile.yaml first. Judge EVERY row, one at a "
        f"time, from its full description. OUTPUT: write a CSV to {out_path} with exact header "
        f"'{','.join(CODEX_COLUMNS)}' then one row per strong/possible/edge keeper (fit_label="
        f"strong|possible|edge; track=ai_eng|gtm_eng; company/role_title/location from the row; "
        f"apply_url=signal_url; why=ONE line stating the experience read). Do NOT write rejected rows. "
        f"Quote fields containing commas. Print only the counts."
    )
    cmd = ["codex", "exec", "--sandbox", "workspace-write", "-m", model,
           "-c", f"model_reasoning_effort={effort}", instr]
    err_path = out_path + ".stderr.log"
    for attempt in range(retries + 1):
        if os.path.exists(out_path):
            os.remove(out_path)                          # never reuse a partial write across attempts
        ok = _run_bounded(cmd, prompt_text, CHUNK_TIMEOUT_S, stderr_path=err_path)
        if ok or os.path.exists(out_path):
            break                                        # codex judged the chunk (clean exit or wrote output)
        last = attempt == retries
        note = f"SKIPPING after {retries + 1} attempts" if last else f"retrying ({attempt + 1}/{retries})"
        tail = _tail(err_path, 3)
        print(f"[layer2] chunk timed out (>{CHUNK_TIMEOUT_S}s), codex group-killed — {note}: {chunk_path}"
              + (f" | codex stderr: {tail}" if tail else ""), flush=True)
    if os.path.exists(out_path):
        with open(out_path, newline="") as f:
            return list(csv.DictReader(f))
    return []


def run(candidates_path, model="gpt-5.4-mini", prompt_path=DEFAULT_PROMPT, chunk_size=50,
        effort="medium", label=None, out_dir=None, judge=_codex_judge_chunk):
    candidates_path = Path(candidates_path)
    input_rows = read_rows(candidates_path)                         # .xlsx or .csv
    if not input_rows:
        print(f"[layer2] no candidates in {candidates_path} — nothing to screen")
        return None
    cols = list(input_rows[0].keys())
    prompt_text = Path(prompt_path).read_text()
    out_dir = Path(out_dir or candidates_path.parent)
    work = out_dir / "_l2tmp"
    work.mkdir(parents=True, exist_ok=True)

    keepers = []
    chunks = chunk(input_rows, chunk_size)
    for i, ch in enumerate(chunks):
        cf, of = work / f"chunk_{i:02d}.csv", work / f"roles_{i:02d}.csv"
        with open(cf, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(ch)
        got = judge(str(cf), str(of), model, effort, prompt_text)
        keepers.extend(got)
        print(f"[layer2] chunk {i:02d}/{len(chunks)-1}: {len(ch)} judged -> {len(got)} kept", flush=True)

    clean, dropped = reconcile(keepers, input_rows)
    label = label or f"roles-{date.today().isoformat()}"
    # full candidate schema + the judgment columns up front (XLSX-only)
    out_cols = JUDGMENT_COLUMNS + [c for c in cols if c not in JUDGMENT_COLUMNS]
    out_xlsx = out_dir / f"{label}.xlsx"
    write_xlsx(clean, out_xlsx, out_cols)
    shutil.rmtree(work, ignore_errors=True)
    print(f"[layer2] {len(input_rows)} judged -> {len(clean)} kept "
          f"({dropped} dropped as unmatched) -> {out_xlsx}")
    return out_xlsx


def main():
    ap = argparse.ArgumentParser(description="Standardized Layer-2 screen: candidates.csv -> roles.{csv,xlsx}")
    ap.add_argument("candidates", help="Path to a Layer-1 candidates CSV (e.g. outputs/linkedin/candidates.csv)")
    ap.add_argument("--model", default="gpt-5.4-mini", help="Codex model (ChatGPT plan).")
    ap.add_argument("--prompt", default=DEFAULT_PROMPT, help="Layer-2 judgment prompt.")
    ap.add_argument("--chunk", type=int, default=50, help="Rows per Codex chunk.")
    ap.add_argument("--effort", default="medium", help="Codex reasoning effort.")
    ap.add_argument("--label", default=None, help="Output filename stem (default roles-<date>).")
    args = ap.parse_args()
    run(args.candidates, model=args.model, prompt_path=args.prompt,
        chunk_size=args.chunk, effort=args.effort, label=args.label)


if __name__ == "__main__":
    main()
