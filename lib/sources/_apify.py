"""
Shared Apify runner. Both Apify-backed source adapters (apify_yc_jobs, ashby_jobs)
POST to the same run-sync endpoint; only actor_id and run_input differ.
"""
import requests

APIFY_BASE = "https://api.apify.com/v2"


def run_actor(actor_id: str, run_input: dict, token: str) -> list[dict]:
    """Run an Apify actor synchronously and return its dataset items.

    Raises RuntimeError on a missing token or a failed run. The token is sent
    only in the Authorization header, never in the URL or query string.
    """
    if not token:
        raise RuntimeError("APIFY_API_TOKEN missing. Add it to .env.")
    url = f"{APIFY_BASE}/acts/{actor_id}/run-sync-get-dataset-items"
    r = requests.post(
        url,
        params={"clean": "true"},
        headers={"Authorization": f"Bearer {token}"},
        json=run_input,
        timeout=180,
    )
    try:
        r.raise_for_status()
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else "unknown"
        detail = e.response.text[:300] if e.response is not None else str(e)
        raise RuntimeError(f"Apify actor run failed: HTTP {status}: {detail}") from None
    data = r.json()
    if isinstance(data, list):
        return data
    return data.get("items", [])
