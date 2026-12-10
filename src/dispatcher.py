from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger("esearcher.dispatcher")


class SearcherStep(Protocol):
    """Protocol for executing a single search task from searcher_queue.json."""

    def run_once(self) -> tuple[bool, str, list[str]]:
        """Execute one search task. Returns (changed, detail, warnings)."""
        ...


class ExpanderStep(Protocol):
    """Protocol for expanding one topic task from expander_queue.json."""

    def run_once(self) -> tuple[bool, str, list[str]]:
        """Execute one expansion task. Returns (changed, detail, warnings)."""
        ...


@dataclass
class DispatchResult:
    """Outcome of a single Dispatcher tick."""

    action: str  # "search" | "expand" | "noop"
    changed: bool
    detail: str
    warnings: list[str] = field(default_factory=list)


def _read_queue_items(queue_path: Path) -> tuple[list[Any], bool]:
    """Read a JSON queue file as a list, tolerating missing or empty files."""
    if not queue_path.is_file():
        logger.debug("Queue file %s does not exist; treating as empty.", queue_path)
        return [], False
    raw = queue_path.read_text(encoding="utf-8").strip()
    if not raw:
        logger.debug("Queue file %s is empty.", queue_path)
        return [], False

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("Invalid JSON in queue file %s: %s", queue_path, exc, exc_info=True)
        raise

    if isinstance(parsed, list):
        logger.debug("Read %d item(s) from queue %s.", len(parsed), queue_path)
        return parsed, len(parsed) > 0
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        items = parsed["items"]
        logger.debug("Read %d item(s) from queue %s ('items' list).", len(items), queue_path)
        return items, len(items) > 0

    err_msg = f"Invalid queue format in {queue_path}: expected JSON list."
    logger.error(err_msg)
    raise ValueError(err_msg)


class Dispatcher:
    """Routes a single unit of work per tick: Searcher queue -> Expander queue -> no-op."""

    def __init__(
        self,
        expander_queue_path: Path | str,
        searcher_queue_path: Path | str,
        expander: ExpanderStep,
        searcher: SearcherStep,
    ) -> None:
        self.expander_queue_path = Path(expander_queue_path)
        self.searcher_queue_path = Path(searcher_queue_path)
        self.expander = expander
        self.searcher = searcher

    def dispatch(self) -> DispatchResult:
        """Select and execute at most one operation, then stop."""
        search_items, has_search_work = _read_queue_items(self.searcher_queue_path)
        logger.info(
            "Dispatch tick started: searcher_queue=%d item(s) (%s).",
            len(search_items),
            self.searcher_queue_path,
        )

        if has_search_work:
            logger.info("Priority 1 selected: running Searcher step.")
            changed, detail, warnings = self.searcher.run_once()
            for warning in warnings:
                logger.warning("Searcher warning: %s", warning)
            logger.info("Dispatch finished: action=search, changed=%s, detail='%s'.", changed, detail)
            return DispatchResult(
                action="search",
                changed=changed,
                detail=detail,
                warnings=warnings,
            )

        expand_items, has_expand_work = _read_queue_items(self.expander_queue_path)
        logger.info(
            "Searcher queue empty; checking expander_queue=%d item(s) (%s).",
            len(expand_items),
            self.expander_queue_path,
        )

        if has_expand_work:
            logger.info("Priority 2 selected: running Expander step.")
            changed, detail, warnings = self.expander.run_once()
            for warning in warnings:
                logger.warning("Expander warning: %s", warning)
            logger.info("Dispatch finished: action=expand, changed=%s, detail='%s'.", changed, detail)
            return DispatchResult(
                action="expand",
                changed=changed,
                detail=detail,
                warnings=warnings,
            )

        detail = "Both searcher_queue.json and expander_queue.json are empty."
        logger.info("Dispatch finished: action=noop, changed=False, detail='%s'.", detail)
        return DispatchResult(
            action="noop",
            changed=False,
            detail=detail,
            warnings=[],
        )
