from __future__ import annotations

from argparse import Namespace
import json
import logging
from pathlib import Path
import pytest

from main import run_tick
from src.search_executor import SearchExecutionResult


class FakeSearchProvider:
    """Deterministic stub SearchProvider for end-to-end assembly testing."""

    def __init__(
        self,
        responses_by_query: dict[str, list[str]],
        errors_by_query: dict[str, str] | None = None,
    ) -> None:
        self.responses_by_query = responses_by_query
        self.errors_by_query = errors_by_query or {}
        self.calls: list[str] = []

    def search(self, query: str) -> SearchExecutionResult:
        self.calls.append(query)
        if query in self.errors_by_query:
            return SearchExecutionResult(
                urls=[],
                error=self.errors_by_query[query],
                warnings=[],
            )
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


def _init_workspace(tmp_path: Path) -> tuple[Path, Path, Path, Path, Path]:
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

    return data_dir, output_html, expander_queue_path, searcher_queue_path, data_json_path


def _assert_subsequence(messages: list[str], expected_substrings: list[str]) -> None:
    """Verify expected log substrings appear in exact relative order."""
    cursor = 0
    for needle in expected_substrings:
        matched_at = None
        for idx in range(cursor, len(messages)):
            if needle in messages[idx]:
                matched_at = idx
                break
        assert matched_at is not None, (
            f"Expected log containing {needle!r} after index {cursor}.\nActual logs:\n"
            + "\n".join(messages)
        )
        cursor = matched_at + 1


def test_full_queue_pipeline_and_log_sequence(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    data_dir, output_html, expander_queue_path, searcher_queue_path, data_json_path = _init_workspace(
        tmp_path
    )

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
    caplog.clear()
    res1 = run_tick(args, provider=provider)
    assert res1.action == "expand"
    assert res1.changed is True
    assert provider.calls == []
    assert json.loads(expander_queue_path.read_text(encoding="utf-8")) == []

    queued_tasks = json.loads(searcher_queue_path.read_text(encoding="utf-8"))
    assert len(queued_tasks) == 3
    assert [t["source"] for t in queued_tasks] == ["base", "expansion", "expansion"]
    assert queued_tasks[0]["query"] == "tidal energy grant filetype:pdf"

    tick1_msgs = [rec.getMessage() for rec in caplog.records]
    _assert_subsequence(
        tick1_msgs,
        [
            "Dispatch tick started: searcher_queue=0 item(s)",
            "Priority 2 selected: running Expander step.",
            "Popped 1 topic from",
            "Expanded topic 'tidal energy grant' for profile '0' -> enqueued 3 task(s)",
            "Dispatch finished: action=expand, changed=True",
        ],
    )

    # Tick 2: searcher_queue has priority -> executes base search task
    caplog.clear()
    res2 = run_tick(args, provider=provider)
    assert res2.action == "search"
    assert res2.changed is True
    assert len(provider.calls) == 1
    assert len(json.loads(searcher_queue_path.read_text(encoding="utf-8"))) == 2
    assert output_html.is_file()

    tick2_msgs = [rec.getMessage() for rec in caplog.records]
    _assert_subsequence(
        tick2_msgs,
        [
            "Dispatch tick started: searcher_queue=3 item(s)",
            "Priority 1 selected: running Searcher step.",
            "Popped 1 search task from",
            "Running search task: profile='0', source=base",
            "Aggregated batch for folder '0' (source=base",
            "Saved v2 store to",
            "Wrote standalone HTML report to",
            "Dispatch finished: action=search, changed=True",
        ],
    )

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

    # Tick 5: both queues empty -> clean no-op and explicit no-op log
    caplog.clear()
    res5 = run_tick(args, provider=provider)
    assert res5.action == "noop"
    assert res5.changed is False
    noop_msgs = [rec.getMessage() for rec in caplog.records]
    _assert_subsequence(
        noop_msgs,
        [
            "Dispatch tick started: searcher_queue=0 item(s)",
            "Searcher queue empty; checking expander_queue=0 item(s)",
            "Dispatch finished: action=noop, changed=False",
        ],
    )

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


def test_provider_error_logged_and_recorded_without_crashing(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    data_dir, output_html, expander_queue_path, _, data_json_path = _init_workspace(tmp_path)
    expander_queue_path.write_text("[]\n", encoding="utf-8")

    searcher_queue_path = data_dir / "searcher_queue.json"
    searcher_queue_path.write_text(
        json.dumps(
            [
                {
                    "profile": "0",
                    "search_name": "Tidal Grants",
                    "query": "tidal energy grant filetype:pdf",
                    "source": "base",
                    "expansion_term": None,
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )

    provider = FakeSearchProvider(
        responses_by_query={},
        errors_by_query={"tidal energy grant filetype:pdf": "SearXNG HTTP 503: Service Unavailable"},
    )
    args = _make_args(data_dir, output_html)

    res = run_tick(args, provider=provider)
    assert res.action == "search"
    assert res.changed is True

    error_logs = [rec.getMessage() for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert any("SearXNG HTTP 503: Service Unavailable" in msg for msg in error_logs)

    store = json.loads(data_json_path.read_text(encoding="utf-8"))
    folder_obj = store["folders"]["0"]
    assert folder_obj["last_error"] == "SearXNG HTTP 503: Service Unavailable"
    assert any(
        item.get("status") == "error" and "503" in str(item.get("message", ""))
        for item in folder_obj["items"]
    )


def test_corrupt_queue_json_logs_root_cause_and_raises(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR)
    data_dir, output_html, _, searcher_queue_path, _ = _init_workspace(tmp_path)
    searcher_queue_path.write_text("{not-valid-json", encoding="utf-8")

    args = _make_args(data_dir, output_html)
    with pytest.raises(json.JSONDecodeError):
        run_tick(args, provider=FakeSearchProvider({}))

    error_records = [rec for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert any("Invalid JSON in queue file" in rec.getMessage() for rec in error_records)
    assert any(rec.exc_info is not None for rec in error_records)


def test_sync_only_refreshes_reviewed_links_and_html_without_popping_queues(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    data_dir, output_html, expander_queue_path, searcher_queue_path, data_json_path = _init_workspace(
        tmp_path
    )
    reviewed_path = data_dir / "reviewed_links.txt"
    expander_queue_path.write_text("[]\n", encoding="utf-8")
    searcher_queue_path.write_text(
        json.dumps([{"profile": "0", "search_name": "Tidal Grants", "query": "tidal", "source": "base"}]),
        encoding="utf-8",
    )

    reviewed_url = "https://example.org/reviewed-grant.pdf"
    pending_url = "https://example.org/pending-grant.pdf"
    data_json_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "updated_at": "2026-12-10T00:00:00Z",
                "folders": {
                    "0": {
                        "search_name": "Tidal Grants",
                        "last_query": "tidal",
                        "last_error": None,
                        "warnings": [],
                        "items": [
                            {
                                "kind": "link",
                                "url": reviewed_url,
                                "status": "reviewed",
                                "discovery_source": "base",
                                "matched_expansions": [],
                                "matched_queries": ["tidal"],
                                "query_used": "tidal",
                                "first_seen": "2026-12-10T00:00:00Z",
                                "last_seen": "2026-12-10T00:00:00Z",
                                "hits": 1,
                            },
                            {
                                "kind": "link",
                                "url": pending_url,
                                "status": "new",
                                "discovery_source": "expansion",
                                "matched_expansions": ["marine energy"],
                                "matched_queries": ["marine energy"],
                                "query_used": "marine energy",
                                "first_seen": "2026-12-10T00:00:00Z",
                                "last_seen": "2026-12-10T00:00:00Z",
                                "hits": 1,
                            },
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    args = _make_args(data_dir, output_html, sync_only=True)

    # First sync_only pass: no newly reviewed links yet
    caplog.clear()
    res_initial = run_tick(args, provider=FakeSearchProvider({}))
    assert res_initial.action == "sync"
    assert res_initial.changed is False
    assert len(json.loads(searcher_queue_path.read_text(encoding="utf-8"))) == 1

    # Add pending_url to reviewed_links.txt and run sync_only again
    reviewed_path.write_text(f"{reviewed_url}\n{pending_url}\n", encoding="utf-8")
    caplog.clear()
    res = run_tick(args, provider=FakeSearchProvider({}))
    assert res.action == "sync"
    assert res.changed is True

    # Queue must remain untouched in sync_only mode
    assert len(json.loads(searcher_queue_path.read_text(encoding="utf-8"))) == 1

    store = json.loads(data_json_path.read_text(encoding="utf-8"))
    statuses_by_url = {item["url"]: item["status"] for item in store["folders"]["0"]["items"]}
    assert statuses_by_url[reviewed_url] == "reviewed"
    assert statuses_by_url[pending_url] == "reviewed"
    assert output_html.is_file()
    assert any(
        "Marked 1 previously discovered link(s) as 'reviewed'." in rec.getMessage()
        for rec in caplog.records
    )