"""Worker-side calls to SearXNG and the fetcher.

Both services are internal; this module is the only place the researcher worker
opens them. It never follows a result URL: a search result is text and a
candidate for a later, separately guarded `fetch_page` call.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
from collections.abc import Callable, Mapping
from typing import Any
from urllib.request import Request

from citadel.net import open_url

Opener = Callable[..., Any]
MAX_RESPONSE_BYTES = 5_000_000
SEARCH_TIMEOUT = 15
FETCH_TIMEOUT = 30


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {value}")


class ResearchError(RuntimeError):
    """A research service could not answer, or answered with the wrong shape."""


class ResearchRefused(ResearchError):
    """The fetcher refused the target before opening it (bad URL, internal host)."""


def _read(response: Any, limit: int = MAX_RESPONSE_BYTES) -> bytes:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be an integer >= 1")
    body: bytes = response.read(limit)
    return body


def _detail(raw: bytes) -> str:
    try:
        payload = json.loads(raw, parse_constant=_reject_json_constant)
    except ValueError:
        return raw.decode("utf-8", errors="replace")[:200]
    if isinstance(payload, dict):
        return str(payload.get("detail", ""))[:300]
    return ""


def _search_payload(query: str, base_url: str, opener: Opener | None) -> object:
    params = urllib.parse.urlencode({"q": query, "format": "json", "safesearch": "1"})
    request = Request(
        f"{base_url.rstrip('/')}/search?{params}",
        headers={"Accept": "application/json", "User-Agent": "Citadel-Researcher/0.1"},
        method="GET",
    )
    try:
        with open_url(request, timeout=SEARCH_TIMEOUT, opener=opener) as response:
            return json.loads(_read(response), parse_constant=_reject_json_constant)
    except urllib.error.HTTPError as exc:
        raise ResearchError(f"SearXNG refused the query: HTTP {exc.code}") from exc
    except (OSError, ValueError) as exc:
        raise ResearchError(f"SearXNG did not answer: {exc}") from exc


def _render_search(results: list[Any], limit: int) -> str:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")
    cap = max(1, min(limit, 10))
    lines: list[str] = []
    for item in results:
        if not isinstance(item, Mapping):
            continue
        url = str(item.get("url", ""))
        if not url.startswith(("http://", "https://")) or "\n" in url or "\r" in url:
            continue
        title = " ".join(str(item.get("title", "")).split())[:200]
        snippet = " ".join(str(item.get("content", "")).split())[:300]
        lines.append(f"[{len(lines) + 1}] {title}\n{url}\n{snippet}")
        if len(lines) >= cap:
            break
    return "\n\n".join(lines) if lines else "no results"


def search_web(
    query: str,
    *,
    base_url: str,
    limit: int = 5,
    opener: Opener | None = None,
) -> str:
    """Search SearXNG and return a bounded, human-readable result list."""
    if not isinstance(query, str) or not query.strip():
        raise ResearchError("search query must be a non-empty string")
    if not isinstance(base_url, str) or not base_url.strip():
        raise ResearchError("search base_url must be a non-empty string")
    payload = _search_payload(query, base_url, opener)
    results = payload.get("results") if isinstance(payload, Mapping) else None
    if not isinstance(results, list):
        raise ResearchError("SearXNG returned no result list")
    return _render_search(results, limit)


def _fetcher_payload(url: str, base_url: str, opener: Opener | None) -> object:
    body = json.dumps({"url": url}, allow_nan=False).encode()
    request = Request(
        f"{base_url.rstrip('/')}/fetch",
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with open_url(request, timeout=FETCH_TIMEOUT, opener=opener) as response:
            return json.loads(_read(response), parse_constant=_reject_json_constant)
    except urllib.error.HTTPError as exc:
        detail = _detail(_read(exc))
        if exc.code in (400, 422):
            raise ResearchRefused(detail or "the fetcher refused the target") from exc
        raise ResearchError(f"the fetcher failed: HTTP {exc.code} {detail}".strip()) from exc
    except (OSError, ValueError) as exc:
        raise ResearchError(f"the fetcher did not answer: {exc}") from exc


def fetch_page(
    url: str,
    *,
    base_url: str,
    opener: Opener | None = None,
) -> dict[str, Any]:
    """Ask the fetcher for one page. A refused target is a denial, not a retry."""
    if not isinstance(url, str) or not url.strip():
        raise ResearchError("fetch url must be a non-empty string")
    if not isinstance(base_url, str) or not base_url.strip():
        raise ResearchError("fetcher base_url must be a non-empty string")
    payload = _fetcher_payload(url, base_url, opener)
    if not isinstance(payload, dict):
        raise ResearchError("the fetcher returned no object")
    if not isinstance(payload.get("text"), str) or not isinstance(payload.get("url"), str):
        raise ResearchError("the fetcher returned no page text")
    return payload
