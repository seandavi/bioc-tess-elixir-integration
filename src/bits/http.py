"""Shared HTTP client for harvesters: polite User-Agent, retries, timeouts."""

import os
import time

import httpx

USER_AGENT = "bits-harvester (+https://github.com/seandavi/bioc-tess-elixir-integration)"


def client(**kw) -> httpx.Client:
    headers = {"User-Agent": USER_AGENT, **kw.pop("headers", {})}
    return httpx.Client(headers=headers, timeout=60, follow_redirects=True, **kw)


def github_headers() -> dict:
    """Auth header for api.github.com from GITHUB_TOKEN/GH_TOKEN if set."""
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def get(url: str, *, params=None, headers=None, retries: int = 4) -> httpx.Response:
    """GET with exponential backoff on 429/5xx and transport errors."""
    with client(headers=headers or {}) as c:
        for attempt in range(retries + 1):
            last = attempt == retries
            try:
                r = c.get(url, params=params)
            except httpx.TransportError:
                if last:
                    raise
                time.sleep(2**attempt)
                continue
            if r.status_code in (429, 500, 502, 503, 504) and not last:
                time.sleep(int(r.headers.get("Retry-After") or 2**attempt))
                continue
            r.raise_for_status()
            return r
    raise AssertionError("unreachable")
