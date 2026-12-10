from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "eSearcher/2.0 (+https://github.com)"


@dataclass
class SearchExecutionResult:
    """Result returned by a SearchProvider for a single query string."""

    urls: list[str] = field(default_factory=list)
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


class SearchProvider(Protocol):
    """Protocol for discovery search backends (SearXNG, Brave, Null)."""

    def search(self, query: str) -> SearchExecutionResult:
        """Execute a search query and return discovered URLs."""
        ...


def _deduplicate_urls(raw_urls: list[str]) -> list[str]:
    """Return unique http/https URLs preserving first-seen order."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in raw_urls:
        if not isinstance(item, str):
            continue
        url = item.strip()
        if not url.startswith(("http://", "https://")):
            continue
        if url not in seen:
            seen.add(url)
            cleaned.append(url)
    return cleaned


class NullSearchProvider:
    """No-op provider used when no external search backend is configured."""

    def search(self, query: str) -> SearchExecutionResult:
        return SearchExecutionResult(
            urls=[],
            error=None,
            warnings=[f"NullSearchProvider active; skipped external lookup for query: '{query}'."],
        )


class SearXNGSearchProvider:
    """SearchProvider implementation backed by a SearXNG JSON endpoint."""

    def __init__(
        self,
        base_url: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_results: int = 20,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        cleaned_base = base_url.strip().rstrip("/")
        if cleaned_base.endswith("/search"):
            cleaned_base = cleaned_base[: -len("/search")]
        self.base_url = cleaned_base
        self.timeout = max(1.0, float(timeout))
        self.max_results = max(1, int(max_results))
        self.user_agent = user_agent

    def search(self, query: str) -> SearchExecutionResult:
        q = query.strip()
        if not q:
            return SearchExecutionResult(urls=[], error="Empty query string.", warnings=[])

        params = urlencode({"q": q, "format": "json"})
        endpoint = f"{self.base_url}/search?{params}"
        req = Request(
            endpoint,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json",
            },
        )

        try:
            with urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"SearXNG HTTP {exc.code}: {exc.reason}",
                warnings=[],
            )
        except URLError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"SearXNG network error: {exc.reason}",
                warnings=[],
            )
        except TimeoutError:
            return SearchExecutionResult(
                urls=[],
                error=f"SearXNG request timed out after {self.timeout}s.",
                warnings=[],
            )
        except OSError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"SearXNG I/O error: {exc}",
                warnings=[],
            )

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"SearXNG invalid JSON response: {exc}",
                warnings=[],
            )

        raw_results = payload.get("results") if isinstance(payload, dict) else []
        extracted: list[str] = []
        if isinstance(raw_results, list):
            for entry in raw_results:
                if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                    extracted.append(entry["url"])

        urls = _deduplicate_urls(extracted)[: self.max_results]
        return SearchExecutionResult(urls=urls, error=None, warnings=[])


class BraveSearchProvider:
    """SearchProvider implementation backed by the Brave Web Search API."""

    def __init__(
        self,
        api_key: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        count: int = 20,
        endpoint: str = "https://api.search.brave.com/res/v1/web/search",
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.api_key = api_key.strip()
        self.timeout = max(1.0, float(timeout))
        self.count = min(20, max(1, int(count)))
        self.endpoint = endpoint
        self.user_agent = user_agent

    def search(self, query: str) -> SearchExecutionResult:
        q = query.strip()
        if not q:
            return SearchExecutionResult(urls=[], error="Empty query string.", warnings=[])
        if not self.api_key:
            return SearchExecutionResult(
                urls=[],
                error="BraveSearchProvider missing API key.",
                warnings=[],
            )

        params = urlencode({"q": q, "count": str(self.count)})
        url = f"{self.endpoint}?{params}"
        req = Request(
            url,
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "X-Subscription-Token": self.api_key,
                "User-Agent": self.user_agent,
            },
        )

        try:
            with urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"Brave Search HTTP {exc.code}: {exc.reason}",
                warnings=[],
            )
        except URLError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"Brave Search network error: {exc.reason}",
                warnings=[],
            )
        except TimeoutError:
            return SearchExecutionResult(
                urls=[],
                error=f"Brave Search request timed out after {self.timeout}s.",
                warnings=[],
            )
        except OSError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"Brave Search I/O error: {exc}",
                warnings=[],
            )

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            return SearchExecutionResult(
                urls=[],
                error=f"Brave Search invalid JSON response: {exc}",
                warnings=[],
            )

        web_block = payload.get("web") if isinstance(payload, dict) else {}
        raw_results = web_block.get("results") if isinstance(web_block, dict) else []
        extracted: list[str] = []
        if isinstance(raw_results, list):
            for entry in raw_results:
                if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                    extracted.append(entry["url"])

        urls = _deduplicate_urls(extracted)
        return SearchExecutionResult(urls=urls, error=None, warnings=[])


def create_search_provider(
    provider_name: str | None = None,
    searxng_url: str | None = None,
    brave_api_key: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> SearchProvider:
    """Resolve the configured SearchProvider ('searxng', 'brave', or 'none')."""
    env_provider = (os.environ.get("ESEARCHER_PROVIDER") or "").strip().lower()
    env_searxng = (os.environ.get("SEARXNG_URL") or "").strip()
    env_brave = (os.environ.get("BRAVE_SEARCH_API_KEY") or "").strip()

    resolved_searxng = (searxng_url or env_searxng).strip()
    resolved_brave = (brave_api_key or env_brave).strip()

    chosen = (provider_name or env_provider or "").strip().lower()
    if not chosen:
        if resolved_searxng:
            chosen = "searxng"
        elif resolved_brave:
            chosen = "brave"
        else:
            chosen = "none"

    if chosen == "searxng":
        if not resolved_searxng:
            return NullSearchProvider()
        return SearXNGSearchProvider(base_url=resolved_searxng, timeout=timeout)

    if chosen == "brave":
        if not resolved_brave:
            return NullSearchProvider()
        return BraveSearchProvider(api_key=resolved_brave, timeout=timeout)

    return NullSearchProvider()
