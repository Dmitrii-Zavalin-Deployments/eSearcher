from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Protocol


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
        return [], False
    raw = queue_path.read_text(encoding="utf-8").strip()
    if not raw:
        return [], False
    parsed = json.loads(raw)
    if isinstance(parsed, list):
        return parsed, len(parsed) > 0
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        items = parsed["items"]
        return items, len(items) > 0
    raise ValueError(f"Invalid queue format in {queue_path}: expected JSON list.")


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
        _, has_search_work = _read_queue_items(self.searcher_queue_path)
        if has_search_work:
            changed, detail, warnings = self.searcher.run_once()
            return DispatchResult(
                action="search",
                changed=changed,
                detail=detail,
                warnings=warnings,
            )

        _, has_expand_work = _read_queue_items(self.expander_queue_path)
        if has_expand_work:
            changed, detail, warnings = self.expander.run_once()
            return DispatchResult(
                action="expand",
                changed=changed,
                detail=detail,
                warnings=warnings,
            )

        return DispatchResult(
            action="noop",
            changed=False,
            detail="Both searcher_queue.json and expander_queue.json are empty.",
            warnings=[],
        )
