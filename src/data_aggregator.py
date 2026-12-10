from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class SearchBatchResult:
    """Structured output returned by a search executor for a single search task."""

    folder: str
    search_name: str
    query: str
    urls: list[str] = field(default_factory=list)
    source: str = "base"
    expansion_term: str | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def _read_reviewed_links(path: Path) -> set[str]:
    """Load reviewed URLs from reviewed_links.txt."""
    if not path.is_file():
        return set()
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def _append_unique(items: list[str], value: str | None) -> list[str]:
    """Append a non-empty string to items if not already present."""
    if not value:
        return items
    cleaned = value.strip()
    if cleaned and cleaned not in items:
        items.append(cleaned)
    return items


def _normalize_v1_entry(raw: str, reviewed_set: set[str], now: str) -> dict[str, Any]:
    """Convert a legacy v1 string entry into a v2 discovery record."""
    text = raw.strip()
    is_url = text.startswith(("http://", "https://"))
    is_error = (
        not is_url
        and (
            text.lower().startswith("error")
            or "exceeds" in text.lower()
            or text.lower() == "no links found"
        )
    )

    if is_url:
        status = "reviewed" if text in reviewed_set else "new"
        return {
            "kind": "link",
            "url": text,
            "status": status,
            "discovery_source": "legacy_v1",
            "matched_expansions": [],
            "matched_queries": [],
            "query_used": "",
            "first_seen": now,
            "last_seen": now,
            "hits": 1,
        }

    return {
        "kind": "status",
        "url": None,
        "message": text,
        "status": "error" if is_error else "info",
        "discovery_source": "legacy_v1",
        "matched_expansions": [],
        "matched_queries": [],
        "query_used": "",
        "first_seen": now,
        "last_seen": now,
        "hits": 1,
    }


class DataAggregator:
    """Aggregates, migrates, deduplicates, and persists search results in v2 format."""

    def __init__(
        self,
        data_root: Path | str = Path("data"),
        data_file: Path | str | None = None,
        reviewed_file: Path | str | None = None,
    ) -> None:
        self.data_root = Path(data_root)
        self.data_file = Path(data_file) if data_file else self.data_root / "data.json"
        self.reviewed_file = (
            Path(reviewed_file) if reviewed_file else self.data_root / "reviewed_links.txt"
        )

    def _empty_store(self, now: str) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "updated_at": now,
            "folders": {},
        }

    def load_data(self) -> dict[str, Any]:
        """Load data.json and upgrade from v1 to v2 schema if needed."""
        now = _utc_now_iso()
        reviewed_set = _read_reviewed_links(self.reviewed_file)

        if not self.data_file.is_file():
            return self._empty_store(now)

        raw_text = self.data_file.read_text(encoding="utf-8").strip()
        if not raw_text:
            return self._empty_store(now)

        payload = json.loads(raw_text)

        if isinstance(payload, dict) and payload.get("schema_version") == SCHEMA_VERSION:
            folders = payload.get("folders")
            if not isinstance(folders, dict):
                folders = {}
            migrated_folders: dict[str, Any] = {}
            for folder_key, folder_obj in folders.items():
                migrated_folders[str(folder_key)] = self._ensure_folder_v2(
                    str(folder_key), folder_obj, reviewed_set, now
                )
            return {
                "schema_version": SCHEMA_VERSION,
                "updated_at": payload.get("updated_at", now),
                "folders": migrated_folders,
            }

        if isinstance(payload, dict):
            migrated_folders = {}
            for folder_key, entries in payload.items():
                migrated_folders[str(folder_key)] = self._ensure_folder_v2(
                    str(folder_key), entries, reviewed_set, now
                )
            return {
                "schema_version": SCHEMA_VERSION,
                "updated_at": now,
                "folders": migrated_folders,
            }

        return self._empty_store(now)

    def _ensure_folder_v2(
        self,
        folder_key: str,
        folder_obj: Any,
        reviewed_set: set[str],
        now: str,
    ) -> dict[str, Any]:
        """Normalize a folder entry into v2 format and deduplicate records."""
        search_name = f"Query {folder_key}"
        last_query = ""
        last_error = None
        warnings: list[str] = []
        raw_items: list[Any] = []

        if isinstance(folder_obj, dict):
            search_name = str(folder_obj.get("search_name") or search_name)
            last_query = str(folder_obj.get("last_query") or "")
            last_error = folder_obj.get("last_error")
            if isinstance(folder_obj.get("warnings"), list):
                warnings = list(folder_obj["warnings"])
            items = folder_obj.get("items", [])
            if isinstance(items, list):
                raw_items = items
        elif isinstance(folder_obj, list):
            raw_items = folder_obj

        records: list[dict[str, Any]] = []
        index_by_key: dict[str, int] = {}

        for item in raw_items:
            if isinstance(item, str):
                rec = _normalize_v1_entry(item, reviewed_set, now)
            elif isinstance(item, dict):
                rec = {
                    "kind": item.get("kind") or ("link" if item.get("url") else "status"),
                    "url": item.get("url"),
                    "status": item.get("status") or "new",
                    "discovery_source": item.get("discovery_source") or "base",
                    "matched_expansions": list(item.get("matched_expansions") or []),
                    "matched_queries": list(item.get("matched_queries") or []),
                    "query_used": str(item.get("query_used") or ""),
                    "first_seen": item.get("first_seen") or now,
                    "last_seen": item.get("last_seen") or item.get("first_seen") or now,
                    "hits": int(item.get("hits") or 1),
                }
                if item.get("message") is not None:
                    rec["message"] = item["message"]
                if rec["query_used"]:
                    _append_unique(rec["matched_queries"], rec["query_used"])
                if rec["kind"] == "link" and rec["url"] in reviewed_set:
                    rec["status"] = "reviewed"
            else:
                continue

            key = self._record_key(rec)
            if key in index_by_key:
                existing = records[index_by_key[key]]
                existing["hits"] = int(existing.get("hits", 1)) + int(rec.get("hits", 1))
                existing["last_seen"] = max(
                    str(existing.get("last_seen", now)),
                    str(rec.get("last_seen", now)),
                )
                for exp in rec.get("matched_expansions", []):
                    _append_unique(existing["matched_expansions"], exp)
                for q in rec.get("matched_queries", []):
                    _append_unique(existing["matched_queries"], q)
                if existing.get("kind") == "link" and existing.get("url") in reviewed_set:
                    existing["status"] = "reviewed"
            else:
                index_by_key[key] = len(records)
                records.append(rec)

        return {
            "search_name": search_name,
            "last_query": last_query,
            "last_error": last_error,
            "warnings": warnings,
            "items": records,
        }

    @staticmethod
    def _record_key(record: dict[str, Any]) -> str:
        """Return a deterministic deduplication key for a link or status item."""
        if record.get("kind") == "link" and record.get("url"):
            return f"link::{str(record['url']).strip()}"
        msg = str(record.get("message") or record.get("url") or "").strip()
        status = str(record.get("status") or "status").strip()
        return f"status::{status}::{msg}"

    def save_data(self, payload: dict[str, Any]) -> None:
        """Persist v2 data.json atomically via temporary file replacement."""
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        payload["schema_version"] = SCHEMA_VERSION
        payload["updated_at"] = _utc_now_iso()

        tmp_path = self.data_file.with_suffix(f"{self.data_file.suffix}.tmp")
        tmp_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp_path.replace(self.data_file)

    def sync_reviewed_links(self, payload: dict[str, Any]) -> int:
        """Mark any matching URLs in reviewed_links.txt as 'reviewed'. Returns updated count."""
        reviewed_set = _read_reviewed_links(self.reviewed_file)
        if not reviewed_set:
            return 0

        updated = 0
        for folder_obj in payload.get("folders", {}).values():
            for item in folder_obj.get("items", []):
                if (
                    item.get("kind") == "link"
                    and item.get("url") in reviewed_set
                    and item.get("status") != "reviewed"
                ):
                    item["status"] = "reviewed"
                    updated += 1
        return updated

    def aggregate_batch(
        self,
        payload: dict[str, Any],
        batch: SearchBatchResult,
    ) -> dict[str, Any]:
        """Merge a single search task result into the v2 store with provenance tracking."""
        now = _utc_now_iso()
        reviewed_set = _read_reviewed_links(self.reviewed_file)
        folders = payload.setdefault("folders", {})

        folder_entry = folders.get(batch.folder)
        if not isinstance(folder_entry, dict):
            folder_entry = self._ensure_folder_v2(batch.folder, folder_entry, reviewed_set, now)
            folders[batch.folder] = folder_entry

        folder_entry["search_name"] = batch.search_name or folder_entry.get(
            "search_name", f"Query {batch.folder}"
        )
        folder_entry["last_query"] = batch.query
        folder_entry["warnings"] = list(batch.warnings)

        items: list[dict[str, Any]] = folder_entry.setdefault("items", [])
        index_by_key = {self._record_key(rec): idx for idx, rec in enumerate(items)}

        source_label = (batch.source or "base").strip() or "base"
        expansion_marker = (
            batch.expansion_term.strip()
            if isinstance(batch.expansion_term, str) and batch.expansion_term.strip()
            else (batch.query.strip() if source_label == "expansion" else None)
        )

        if batch.error:
            folder_entry["last_error"] = batch.error
            err_rec = {
                "kind": "status",
                "url": None,
                "message": batch.error,
                "status": "error",
                "discovery_source": source_label,
                "matched_expansions": [expansion_marker] if expansion_marker else [],
                "matched_queries": [batch.query] if batch.query else [],
                "query_used": batch.query,
                "first_seen": now,
                "last_seen": now,
                "hits": 1,
            }
            key = self._record_key(err_rec)
            if key in index_by_key:
                existing = items[index_by_key[key]]
                existing["hits"] = int(existing.get("hits", 1)) + 1
                existing["last_seen"] = now
                existing["query_used"] = batch.query
                _append_unique(existing.setdefault("matched_expansions", []), expansion_marker)
                _append_unique(existing.setdefault("matched_queries", []), batch.query)
            else:
                index_by_key[key] = len(items)
                items.append(err_rec)
            return payload

        folder_entry["last_error"] = None

        for raw_url in batch.urls:
            url = raw_url.strip()
            if not url:
                continue
            status = "reviewed" if url in reviewed_set else "new"
            rec = {
                "kind": "link",
                "url": url,
                "status": status,
                "discovery_source": source_label,
                "matched_expansions": [expansion_marker] if expansion_marker else [],
                "matched_queries": [batch.query] if batch.query else [],
                "query_used": batch.query,
                "first_seen": now,
                "last_seen": now,
                "hits": 1,
            }
            key = self._record_key(rec)
            if key in index_by_key:
                existing = items[index_by_key[key]]
                existing["hits"] = int(existing.get("hits", 1)) + 1
                existing["last_seen"] = now
                existing["query_used"] = batch.query
                _append_unique(existing.setdefault("matched_expansions", []), expansion_marker)
                _append_unique(existing.setdefault("matched_queries", []), batch.query)
                if url in reviewed_set:
                    existing["status"] = "reviewed"
            else:
                index_by_key[key] = len(items)
                items.append(rec)

        return payload
