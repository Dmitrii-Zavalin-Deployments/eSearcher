from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Any

from src.data_aggregator import DataAggregator, SearchBatchResult
from src.html_generator import HTMLGenerator
from src.search_executor import NullSearchProvider, SearchProvider

logger = logging.getLogger("esearcher.searcher")


@dataclass
class SearcherResult:
    """Outcome of executing a single task from searcher_queue.json."""

    changed: bool
    detail: str
    warnings: list[str] = field(default_factory=list)
    urls_found: int = 0


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON atomically via a sibling temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        logger.error("Failed atomic JSON write to %s: %s", path, exc, exc_info=True)
        raise
    logger.debug("Atomically wrote JSON file %s.", path)


def _read_queue_list(path: Path) -> list[Any]:
    """Read a JSON queue list from disk, returning [] when absent or empty."""
    if not path.is_file():
        logger.debug("Searcher queue %s not found; returning [].", path)
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        logger.debug("Searcher queue %s is empty; returning [].", path)
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("Invalid JSON in searcher queue %s: %s", path, exc, exc_info=True)
        raise
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        return list(parsed["items"])
    err_msg = f"Expected JSON list in {path}"
    logger.error(err_msg)
    raise ValueError(err_msg)


class Searcher:
    """Consumes one search task from searcher_queue.json and updates data.json + HTML."""

    def __init__(
        self,
        searcher_queue_path: Path | str,
        provider: SearchProvider | None = None,
        aggregator: DataAggregator | None = None,
        html_generator: HTMLGenerator | None = None,
    ) -> None:
        self.searcher_queue_path = Path(searcher_queue_path)
        self.provider: SearchProvider = provider or NullSearchProvider()
        self.aggregator: DataAggregator = aggregator or DataAggregator(
            data_root=self.searcher_queue_path.parent
        )
        self.html_generator: HTMLGenerator = html_generator or HTMLGenerator(
            output_path=self.searcher_queue_path.parent.parent / "information.html"
        )

    def _load_profile(self, profile_key: str) -> dict[str, Any]:
        """Load data/<profile>/profile.json if present."""
        profile_path = self.aggregator.data_root / profile_key / "profile.json"
        if not profile_path.is_file():
            logger.debug("No profile.json for profile '%s' at %s.", profile_key, profile_path)
            return {}
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse profile.json at %s: %s", profile_path, exc, exc_info=True)
            raise
        if isinstance(data, dict):
            logger.info("Loaded profile overrides for '%s' from %s.", profile_key, profile_path)
            return data
        return {}

    def run_once(self) -> tuple[bool, str, list[str]]:
        """Execute one search task from searcher_queue.json."""
        res = self.search_next()
        return res.changed, res.detail, res.warnings

    def search_next(self) -> SearcherResult:
        """Pop one search task, query provider, update store & HTML, and stop."""
        warnings: list[str] = []
        queue = _read_queue_list(self.searcher_queue_path)
        if not queue:
            logger.info("Searcher queue %s is empty; nothing to search.", self.searcher_queue_path)
            return SearcherResult(
                changed=False,
                detail="searcher_queue.json is empty.",
                warnings=[],
                urls_found=0,
            )

        raw_task = queue.pop(0)
        _atomic_write_json(self.searcher_queue_path, queue)
        logger.info(
            "Popped 1 search task from %s (%d remaining).",
            self.searcher_queue_path,
            len(queue),
        )

        store = self.aggregator.load_data()
        self.aggregator.sync_reviewed_links(store)

        if not isinstance(raw_task, dict):
            warn_msg = "Malformed non-object item in searcher_queue.json dropped."
            warnings.append(warn_msg)
            logger.warning("Dropped malformed non-dict search task: %r", raw_task)
            self.aggregator.save_data(store)
            self.html_generator.generate_html(store)
            return SearcherResult(
                changed=True,
                detail="Dropped malformed search task from searcher_queue.json.",
                warnings=warnings,
                urls_found=0,
            )

        profile_key = str(raw_task.get("profile") or "0").strip()
        query = str(raw_task.get("query") or "").strip()
        source = str(raw_task.get("source") or "base").strip() or "base"
        expansion_term_raw = raw_task.get("expansion_term")
        expansion_term = (
            str(expansion_term_raw).strip()
            if isinstance(expansion_term_raw, str) and expansion_term_raw.strip()
            else None
        )

        profile = self._load_profile(profile_key)
        search_name = str(
            raw_task.get("search_name") or profile.get("search_name") or f"Query {profile_key}"
        ).strip()

        if profile.get("enabled") is False:
            detail = f"Dequeued task for disabled profile '{profile_key}'; skipped provider search."
            logger.info("%s (query='%s', source=%s).", detail, query, source)
            self.aggregator.save_data(store)
            self.html_generator.generate_html(store)
            return SearcherResult(
                changed=True,
                detail=detail,
                warnings=warnings,
                urls_found=0,
            )

        if not query:
            err_msg = f"Empty search query for profile '{profile_key}'."
            warnings.append(err_msg)
            logger.error("%s (source=%s, search_name='%s').", err_msg, source, search_name)
            batch = SearchBatchResult(
                folder=profile_key,
                search_name=search_name,
                query="",
                urls=[],
                source=source,
                expansion_term=expansion_term,
                error=err_msg,
                warnings=warnings,
            )
            self.aggregator.aggregate_batch(store, batch)
            self.aggregator.save_data(store)
            self.html_generator.generate_html(store)
            return SearcherResult(
                changed=True,
                detail=err_msg,
                warnings=warnings,
                urls_found=0,
            )

        logger.info(
            "Running search task: profile='%s', source=%s, expansion_term=%r, query='%s'.",
            profile_key,
            source,
            expansion_term,
            query,
        )
        exec_res = self.provider.search(query)
        warnings.extend(exec_res.warnings)
        for w in exec_res.warnings:
            logger.warning("Provider warning for query '%s': %s", query, w)

        batch = SearchBatchResult(
            folder=profile_key,
            search_name=search_name,
            query=query,
            urls=list(exec_res.urls),
            source=source,
            expansion_term=expansion_term,
            error=exec_res.error,
            warnings=warnings,
        )
        self.aggregator.aggregate_batch(store, batch)
        self.aggregator.save_data(store)
        self.html_generator.generate_html(store)

        if exec_res.error:
            detail = f"Task [{profile_key}] '{query}' ({source}) recorded error: {exec_res.error}"
            logger.error("%s", detail)
            return SearcherResult(
                changed=True,
                detail=detail,
                warnings=warnings,
                urls_found=0,
            )

        detail = f"Task [{profile_key}] '{query}' ({source}) returned {len(exec_res.urls)} URL(s)."
        logger.info("%s", detail)
        return SearcherResult(
            changed=True,
            detail=detail,
            warnings=warnings,
            urls_found=len(exec_res.urls),
        )
