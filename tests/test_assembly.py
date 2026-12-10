from __future__ import annotations

from argparse import Namespace
import json
from pathlib import Path

from main import run_tick
from src.search_executor import SearchExecutionResult


class FakeSearchProvider:
    """Deterministic stub SearchProvider for end-to-end assembly testing."""

    def __init__(self, responses_by_query: dict[str, list[str]]) -> None:
        self.responses_by_query = responses_by_query
        self.calls: list[str] = []

    def search(self, query: str) -> SearchExecutionResult:
        self.calls.append(query)
        urls = self.responses_by_query.get(query, [])
        return SearchExecutionResult(urls=list(urls), error=None, warnings=[])


def _make_args(data_dir: Path, output_html: Path, *, sync_only: bool = False) -> Namespace:
    return Namespace(
        data_dir=data_dir,
        output_html=output_html,
        provider="none",
        searxng_url=None,
        brave_api_key=None,
        timeout=5.0,
        max_words=28,
        max_expansions=2,
        sync_only=sync_only,
    )


def test_full_queue_pipeline_and_noop(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    output_html = tmp_path / "information.html"

    expander_queue_path = data_dir / "expander_queue.json"
    searcher_queue_path = data_dir / "searcher_queue.json"
    data_json_path = data_dir / "data.json"
    reviewed_path = data_dir / "reviewed_links.txt"

    expander_queue_path.write_text(
        json.dumps(
            [
                {
                    "profile": "0",
                    "search_name": "Tidal Grants",
                    "topic": "tidal energy grant",
                    "filetype": "pdf",
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    searcher_queue_path.write_text("[]\n", encoding="utf-8")
    data_json_path.write_text(
        json.dumps({"schema_version": 2, "updated_at": "2026-12-10T00:00:00Z", "folders": {}}),
        encoding="utf-8",
    )
    reviewed_path.write_text("https://example.org/reviewed-grant.pdf\n", encoding="utf-8")

    provider = FakeSearchProvider(
        {
            "tidal energy grant filetype:pdf": [
                "https://example.org/base-grant.pdf",
                "https://example.org/shared-grant.pdf",
                "https://example.org/reviewed-grant.pdf",
            ],
            "marine energy filetype:pdf": [
                "https://example.org/shared-grant.pdf",
                "https://example.org/expansion-only-grant.pdf",
            ],
            "ocean current filetype:pdf": [],
        }
    )

    args = _make_args(data_dir, output_html)

    # Tick 1: searcher_queue is empty -> Dispatcher pops 1 topic from expander_queue
    res1 = run_tick(args, provider=provider)
    assert res1.action == "expand"
    assert res1.changed is True
    assert provider.calls == []
    assert json.loads(expander_queue_path.read_text(encoding="utf-8")) == []

    queued_tasks = json.loads(searcher_queue_path.read_text(encoding="utf-8"))
    assert len(queued_tasks) == 3
    assert [t["source"] for t in queued_tasks] == ["base", "expansion", "expansion"]
    assert queued_tasks[0]["query"] == "tidal energy grant filetype:pdf"

    # Tick 2: searcher_queue has priority -> executes base search task
    res2 = run_tick(args, provider=provider)
    assert res2.action == "search"
    assert res2.changed is True
    assert len(provider.calls) == 1
    assert len(json.loads(searcher_queue_path.read_text(encoding="utf-8"))) == 2
    assert output_html.is_file()

    # Tick 3: executes first expansion search task (deduplicates shared URL & adds unique URL)
    res3 = run_tick(args, provider=provider)
    assert res3.action == "search"
    assert res3.changed is True
    assert len(provider.calls) == 2
    assert len(json.loads(searcher_queue_path.read_text(encoding="utf-8"))) == 1

    # Tick 4: executes remaining expansion search task (0 URLs, drains queue)
    res4 = run_tick(args, provider=provider)
    assert res4.action == "search"
    assert res4.changed is True
    assert len(provider.calls) == 3
    assert json.loads(searcher_queue_path.read_text(encoding="utf-8")) == []

    # Tick 5: both queues empty -> clean no-op
    res5 = run_tick(args, provider=provider)
    assert res5.action == "noop"
    assert res5.changed is False

    # Verify v2 store provenance & reviewed status
    store = json.loads(data_json_path.read_text(encoding="utf-8"))
    items = store["folders"]["0"]["items"]
    by_url = {item["url"]: item for item in items}

    assert set(by_url.keys()) == {
        "https://example.org/base-grant.pdf",
        "https://example.org/shared-grant.pdf",
        "https://example.org/reviewed-grant.pdf",
        "https://example.org/expansion-only-grant.pdf",
    }
    assert by_url["https://example.org/base-grant.pdf"]["discovery_source"] == "base"
    assert by_url["https://example.org/base-grant.pdf"]["status"] == "new"

    assert by_url["https://example.org/reviewed-grant.pdf"]["status"] == "reviewed"

    shared = by_url["https://example.org/shared-grant.pdf"]
    assert shared["discovery_source"] == "base"
    assert shared["hits"] == 2
    assert shared["matched_queries"] == [
        "tidal energy grant filetype:pdf",
        "marine energy filetype:pdf",
    ]

    exp_only = by_url["https://example.org/expansion-only-grant.pdf"]
    assert exp_only["discovery_source"] == "expansion"
    assert exp_only["query_used"] == "marine energy filetype:pdf"
    assert exp_only["matched_expansions"] == ["marine energy"]

    html_text = output_html.read_text(encoding="utf-8")
    assert "expansion-only-grant.pdf" in html_text
