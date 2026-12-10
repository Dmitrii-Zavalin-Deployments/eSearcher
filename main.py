from __future__ import annotations

import argparse
from pathlib import Path
import sys

from src.data_aggregator import DataAggregator
from src.dispatcher import Dispatcher, DispatchResult
from src.expander import DEFAULT_MAX_EXPANSIONS, DEFAULT_MAX_WORDS, Expander
from src.html_generator import HTMLGenerator
from src.search_executor import (
    DEFAULT_TIMEOUT_SECONDS,
    SearchProvider,
    create_search_provider,
)
from src.searcher import Searcher


def build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for the eSearcher 2.0 single-step Dispatcher."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="eSearcher 2.0 — Single-step queue-driven discovery engine.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Root data directory containing queues, profiles, and data.json (default: data).",
    )
    parser.add_argument(
        "--output-html",
        type=Path,
        default=Path("information.html"),
        help="Output path for standalone discovery HTML report (default: information.html).",
    )
    parser.add_argument(
        "--provider",
        choices=["searxng", "brave", "none"],
        default=None,
        help=(
            "Search backend ('searxng', 'brave', or 'none'). "
            "Defaults to ESEARCHER_PROVIDER env var or 'searxng' if SEARXNG_URL is set, else 'none'."
        ),
    )
    parser.add_argument(
        "--searxng-url",
        type=str,
        default=None,
        help="SearXNG instance base URL (overrides SEARXNG_URL env var).",
    )
    parser.add_argument(
        "--brave-api-key",
        type=str,
        default=None,
        help="Brave Search API key (overrides BRAVE_SEARCH_API_KEY env var).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"HTTP timeout in seconds for search provider requests (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        default=DEFAULT_MAX_WORDS,
        help=f"Maximum word count per generated query string (default: {DEFAULT_MAX_WORDS}).",
    )
    parser.add_argument(
        "--max-expansions",
        type=int,
        default=DEFAULT_MAX_EXPANSIONS,
        help=f"Maximum expansion query variants generated per topic item (default: {DEFAULT_MAX_EXPANSIONS}).",
    )
    parser.add_argument(
        "--sync-only",
        action="store_true",
        help="Sync reviewed_links.txt and re-render information.html without popping queue items.",
    )
    return parser


def run_tick(
    args: argparse.Namespace,
    provider: SearchProvider | None = None,
) -> DispatchResult:
    """Execute one deterministic tick of the eSearcher 2.0 state machine."""
    data_dir = Path(args.data_dir)
    output_html = Path(args.output_html)

    expander_queue_path = data_dir / "expander_queue.json"
    searcher_queue_path = data_dir / "searcher_queue.json"

    aggregator = DataAggregator(data_root=data_dir)
    html_generator = HTMLGenerator(output_path=output_html)

    if getattr(args, "sync_only", False):
        store = aggregator.load_data()
        updated = aggregator.sync_reviewed_links(store)
        if updated > 0:
            aggregator.save_data(store)
        html_generator.generate_html(store)
        print(f"[sync] Synced reviewed links (updated={updated}) and rendered {output_html}.")
        return DispatchResult(action="sync", changed=updated > 0, detail="reviewed_links synced")

    active_provider = provider or create_search_provider(
        getattr(args, "provider", None),
        searxng_url=getattr(args, "searxng_url", None),
        brave_api_key=getattr(args, "brave_api_key", None),
        timeout=float(getattr(args, "timeout", DEFAULT_TIMEOUT_SECONDS)),
    )

    expander = Expander(
        data_root=data_dir,
        expander_queue_path=expander_queue_path,
        searcher_queue_path=searcher_queue_path,
        max_words=max(1, int(args.max_words)),
        max_expansions=max(0, int(args.max_expansions)),
    )

    searcher = Searcher(
        searcher_queue_path=searcher_queue_path,
        provider=active_provider,
        aggregator=aggregator,
        html_generator=html_generator,
    )

    dispatcher = Dispatcher(
        expander_queue_path=expander_queue_path,
        searcher_queue_path=searcher_queue_path,
        expander=expander,
        searcher=searcher,
    )

    result = dispatcher.dispatch()
    for warning in result.warnings:
        print(f"[warn] {warning}", file=sys.stderr)
    print(f"[{result.action}] {result.detail} (changed={result.changed})")
    return result


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    run_tick(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
