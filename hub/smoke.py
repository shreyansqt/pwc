#!/usr/bin/env python3
"""Check a deployed hub without reading any task.

Usage: PWC_HUB_TOKEN=... hub/smoke.py --url https://pwc-hub.example.workers.dev

It asks for the board of a workspace that does not exist. The hub still runs the
summary query, so a missing column is an error, and the answer holds no data.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

WORKSPACE = "smoke-test-empty"


def request(url: str, body: dict | None = None, token: str | None = None):
    headers = {"User-Agent": "pwc-hub-smoke/1.0", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:200]


def check(url: str, token: str) -> str | None:
    """Return the first problem, or None."""
    status, body = request(f"{url}/health")
    if (status, body) != (200, {"ok": True}):
        return f"/health answered {status}: {body}"
    if not token:
        return None
    summary = f"{url}/w/{WORKSPACE}/summary"
    status, body = request(summary, {"owner": "nobody"}, token)
    if (status, body) != (200, []):
        return f"summary by owner answered {status}: {body}"
    # Only the source that knows about owners rejects this.
    status, body = request(summary, {"include_unowned": True}, token)
    if status != 400:
        return f"the deployed source has no owner support (status {status})"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", required=True)
    args = ap.parse_args()
    url = args.url.rstrip("/")
    token = os.environ.get("PWC_HUB_TOKEN", "").strip()
    for _ in range(6):  # a new version needs a short time to reach every edge
        problem = check(url, token)
        if problem is None:
            print("smoke: ok" + ("" if token else " (no token: /health only)"))
            return 0
        time.sleep(10)
    print(f"smoke: {problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
