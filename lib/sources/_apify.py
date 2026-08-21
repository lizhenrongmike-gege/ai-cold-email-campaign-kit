"""
Shared Apify runner. Source adapters (apify_yc_jobs, ashby_jobs, apify_linkedin) start an actor
run and read its dataset. Uses the ASYNC pattern — start the run, poll until it finishes, then
fetch the dataset — so a long/broad pull is never cut off by the `run-sync` ~300s server cap. (A
sync timeout would still burn the credits for the run but throw the results away; async doesn't.)

Every HTTP call goes through `_request`, which retries on TRANSIENT failures (read/connect
timeouts, 429, 5xx) with exponential backoff — so a single slow Apify response no longer drops
the whole channel for the day (the failure mode that lost LinkedIn on a `ReadTimeout`).
"""
import time

import requests

APIFY_BASE = "https://api.apify.com/v2"

_RUNNING_STATES = {"READY", "RUNNING"}
_RETRY_STATUSES = {429, 500, 502, 503, 504}     # transient server-side; safe to retry
_TIMEOUT = (10, 90)                             # (connect, read) — a slow read no longer instantly drops it
_MAX_TRIES = 4                                  # 1 try + 3 retries


def _request(method, url, *, headers, retries=_MAX_TRIES, stage="request", **kw):
    """HTTP with retry + exponential backoff on transient failures (timeouts, connection errors,
    429/5xx). A non-transient response (2xx or a hard 4xx like auth/quota) is returned immediately
    for the caller's `_check` to surface. Raises RuntimeError if every attempt fails transiently.
    Only idempotent calls (run-start POST is safe to retry: a dup start just wastes nothing here as
    each attempt only fires when the previous never returned)."""
    kw.setdefault("timeout", _TIMEOUT)
    call = getattr(requests, method.lower())        # requests.post / requests.get — the repo's test seam
    last = None
    for attempt in range(retries):
        try:
            resp = call(url, headers=headers, **kw)
        except (requests.Timeout, requests.ConnectionError) as e:
            last = type(e).__name__
        else:
            if getattr(resp, "status_code", 200) not in _RETRY_STATUSES:
                return resp                     # success, or a hard error for _check to report
            last = f"HTTP {resp.status_code}"
        if attempt < retries - 1:
            time.sleep(min(3 * 2 ** attempt, 30))       # 3s, 6s, 12s, 24s(→30 cap)
    raise RuntimeError(f"Apify {stage} failed after {retries} attempts (last: {last}).")


def _check(resp, stage):
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        r = e.response
        status = r.status_code if r is not None else "unknown"
        detail = r.text[:300] if r is not None else str(e)
        raise RuntimeError(f"Apify {stage} failed: HTTP {status}: {detail}") from None


def run_actor(actor_id: str, run_input: dict, token: str,
              poll_interval: int = 6, max_wait: int = 1500) -> list[dict]:
    """Run an Apify actor and return its dataset items (async: start → poll → fetch).

    Raises RuntimeError on a missing token, a non-SUCCEEDED run, exhausted transient retries, or if
    the run does not finish within `max_wait` seconds. The token is sent only in the Authorization
    header, never in a URL or query string.
    """
    if not token:
        raise RuntimeError("APIFY_API_TOKEN missing. Add it to .env.")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start the run — returns immediately with a run id + default dataset id.
    resp = _request("POST", f"{APIFY_BASE}/acts/{actor_id}/runs",
                    headers=headers, json=run_input, stage="run start")
    _check(resp, "run start")
    run = resp.json().get("data", {})
    run_id, dataset_id = run.get("id"), run.get("defaultDatasetId")
    status = run.get("status")
    if not run_id or not dataset_id:
        raise RuntimeError(f"Apify run start returned no run/dataset id: {str(run)[:200]}")

    # 2. Poll until the run reaches a terminal status (no ~300s ceiling here).
    deadline = time.monotonic() + max_wait
    while status in _RUNNING_STATES:
        if time.monotonic() > deadline:
            raise RuntimeError(
                f"Apify run {run_id} still {status} after {max_wait}s; its output stays in "
                f"dataset {dataset_id} and can be fetched later — credits were not wasted.")
        time.sleep(poll_interval)
        resp = _request("GET", f"{APIFY_BASE}/actor-runs/{run_id}", headers=headers, stage="run poll")
        _check(resp, "run poll")
        status = resp.json().get("data", {}).get("status")
    if status != "SUCCEEDED":
        raise RuntimeError(f"Apify run {run_id} ended with status {status}.")

    # 3. Fetch dataset items, paging defensively so a large pull isn't truncated.
    items: list[dict] = []
    offset, page = 0, 1000
    while True:
        resp = _request("GET", f"{APIFY_BASE}/datasets/{dataset_id}/items",
                        params={"clean": "true", "offset": offset, "limit": page},
                        headers=headers, timeout=(10, 120), stage="dataset fetch")
        _check(resp, "dataset fetch")
        batch = resp.json()
        if not isinstance(batch, list):
            batch = batch.get("items", [])
        items.extend(batch)
        if len(batch) < page:
            break
        offset += page
    return items
