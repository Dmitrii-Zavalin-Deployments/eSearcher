from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "eSearcher/2.0 (+https://github.com)"

logger = logging.getLogger("esearcher.search_executor")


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
    skipped_non_http = 0
    for item in raw_urls:
        if not isinstance(item, str):
            skipped_non_http += 1
            continue
        url = item.strip()
        if not url.startswith(("http://", "https://")):
            skipped_non_http += 1
            continue
        if url not in seen:
            seen.add(url)
            cleaned.append(url)
    if skipped_non_http > 0:
        logger.debug("Filtered %d non-http(s) or non-string URL candidate(s).", skipped_non_http)
    return cleaned


class NullSearchProvider:
    """No-op provider used when no external search backend is configured."""

    def search(self, query: str) -> SearchExecutionResult:
        warning = f"NullSearchProvider active; skipped external lookup for query: '{query}'."
        logger.info("%s", warning)
        return SearchExecutionResult(
            urls=[],
            error=None,
            warnings=[warning],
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
            err = "Empty query string."
            logger.warning("SearXNG search aborted: %s", err)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        params = urlencode({"q": q, "format": "json"})
        endpoint = f"{self.base_url}/search?{params}"
        logger.info("Executing SearXNG search against %s for query: '%s'.", self.base_url, q)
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
            err = f"SearXNG HTTP {exc.code}: {exc.reason}"
            logger.error("%s (query='%s', base_url='%s').", err, q, self.base_url)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except URLError as exc:
            err = f"SearXNG network error: {exc.reason}"
            logger.error("%s (query='%s', base_url='%s').", err, q, self.base_url, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except TimeoutError:
            err = f"SearXNG request timed out after {self.timeout}s."
            logger.error("%s (query='%s', base_url='%s').", err, q, self.base_url)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except OSError as exc:
            err = f"SearXNG I/O error: {exc}"
            logger.error("%s (query='%s', base_url='%s').", err, q, self.base_url, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            err = f"SearXNG invalid JSON response: {exc}"
            logger.error("%s (query='%s', base_url='%s').", err, q, self.base_url, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        raw_results = payload.get("results") if isinstance(payload, dict) else []
        extracted: list[str] = []
        if isinstance(raw_results, list):
            for entry in raw_results:
                if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                    extracted.append(entry["url"])

        urls = _deduplicate_urls(extracted)[: self.max_results]
        logger.info(
            "SearXNG returned %d unique URL(s) (from %d raw result(s)) for query: '%s'.",
            len(urls),
            len(extracted),
            q,
        )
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
            err = "Empty query string."
            logger.warning("Brave search aborted: %s", err)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        if not self.api_key:
            err = "BraveSearchProvider missing API key."
            logger.error("%s (query='%s').", err, q)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        params = urlencode({"q": q, "count": str(self.count)})
        url = f"{self.endpoint}?{params}"
        logger.info("Executing Brave Search against %s for query: '%s' (count=%d).", self.endpoint, q, self.count)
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
            err = f"Brave Search HTTP {exc.code}: {exc.reason}"
            logger.error("%s (query='%s').", err, q)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except URLError as exc:
            err = f"Brave Search network error: {exc.reason}"
            logger.error("%s (query='%s').", err, q, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except TimeoutError:
            err = f"Brave Search request timed out after {self.timeout}s."
            logger.error("%s (query='%s').", err, q)
            return SearchExecutionResult(urls=[], error=err, warnings=[])
        except OSError as exc:
            err = f"Brave Search I/O error: {exc}"
            logger.error("%s (query='%s').", err, q, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            err = f"Brave Search invalid JSON response: {exc}"
            logger.error("%s (query='%s').", err, q, exc_info=True)
            return SearchExecutionResult(urls=[], error=err, warnings=[])

        web_block = payload.get("web") if isinstance(payload, dict) else {}
        raw_results = web_block.get("results") if isinstance(web_block, dict) else []
        extracted: list[str] = []
        if isinstance(raw_results, list):
            for entry in raw_results:
                if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                    extracted.append(entry["url"])

        urls = _deduplicate_urls(extracted)
        logger.info(
            "Brave Search returned %d unique URL(s) (from %d raw result(s)) for query: '%s'.",
            len(urls),
            len(extracted),
            q,
        )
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
            logger.warning("Provider 'searxng' selected without SEARXNG_URL; falling back to NullSearchProvider.")
            return NullSearchProvider()
        logger.info("Initialized SearXNGSearchProvider (base_url='%s', timeout=%.1fs).", resolved_searxng, timeout)
        return SearXNGSearchProvider(base_url=resolved_searxng, timeout=timeout)

    if chosen == "brave":
        if not resolved_brave:
            logger.warning("Provider 'brave' selected without API key; falling back to NullSearchProvider.")
            return NullSearchProvider()
        logger.info("Initialized BraveSearchProvider (api_key_present=True, timeout=%.1fs).", timeout)
        return BraveSearchProvider(api_key=resolved_brave, timeout=timeout)

    logger.info("Initialized NullSearchProvider (provider='%s').", chosen)
    return NullSearchProvider()
