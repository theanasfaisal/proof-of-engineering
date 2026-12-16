"""Small cached HTTP GET. Every outside lookup goes through here, so audits are repeatable offline."""
import hashlib
import json
import time

import httpx

from .config import CACHE, GITHUB_TOKEN, USER_AGENT

_client = httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT})


refused = []        # hosts that turned a request down, so a report can say that records may be missing


def get_json(url: str, max_age: float | None = None, keep=None):
    """Return parsed JSON or None. `max_age` in seconds (None = cache forever).
    `keep` trims the response before it is cached (npm documents run to megabytes)."""
    f = CACHE / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")
    if f.exists() and (max_age is None or time.time() - f.stat().st_mtime < max_age):
        return json.loads(f.read_text(encoding="utf8"))
    # Old records are better than none when a service is down or has reached its hourly limit.
    stale = json.loads(f.read_text(encoding="utf8")) if f.exists() else None
    headers = {}
    if url.startswith("https://api.github.com") and GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    try:
        r = _client.get(url, headers=headers)
    except httpx.HTTPError:
        return stale
    if r.status_code == 404:
        data = None
    elif r.status_code != 200:
        if stale is None and r.status_code in (403, 429):
            refused.append(r.url.host)
        return stale
    else:
        data = r.json()
        if keep:
            data = keep(data)
    f.write_text(json.dumps(data), encoding="utf8")
    return data
