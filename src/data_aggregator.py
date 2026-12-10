from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2

logger = logging.getLogger("esearcher.data_aggregator")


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
        logger.debug("reviewed_links file not found at %s; treating reviewed set as empty.", path)
        return set()
    links = {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    logger.debug("Loaded %d reviewed link(s) from %s.", len(links), path)
    return links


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
            logger.info("Data file %s does not exist yet; initializing empty v2 store.", self.data_file)
            return self._empty_store(now)

        raw_text = self.data_file.read_text(encoding="utf-8").strip()
        if not raw_text:
            logger.warning("Data file %s is empty; initializing empty v2 store.", self.data_file)
            return self._empty_store(now)

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse JSON in %s: %s", self.data_file, exc, exc_info=True)
            raise

        if isinstance(payload, dict) and payload.get("schema_version") == SCHEMA_VERSION:
            folders = payload.get("folders")
            if not isinstance(folders, dict):
                logger.warning("Data file %s had non-dict 'folders'; resetting to {}.", self.data_file)
                folders = {}
            migrated_folders: dict[str, Any] = {}
            for folder_key, folder_obj in folders.items():
                migrated_folders[str(folder_key)] = self._ensure_folder_v2(
                    str(folder_key), folder_obj, reviewed_set, now
                )
            logger.info(
                "Loaded v2 store from %s with %d folder(s).",
                self.data_file,
                len(migrated_folders),
            )
            return {
                "schema_version": SCHEMA_VERSION,
                "updated_at": payload.get("updated_at", now),
                "folders": migrated_folders,
            }

        if isinstance(payload, dict):
            logger.info("Migrating legacy v1 store in %s to schema v%d.", self.data_file, SCHEMA_VERSION)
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

        logger.warning(
            "Unexpected top-level JSON type (%s) in %s; returning empty v2 store.",
            type(payload).__name__,
            self.data_file,
        )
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
        deduped_count = 0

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
                logger.warning("Skipping non-dict/non-str record in folder '%s': %r", folder_key, item)
                continue

            key = self._record_key(rec)
            if key in index_by_key:
                deduped_count += 1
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

        if deduped_count > 0:
            logger.debug(
                "Folder '%s': merged %d duplicate record(s) into %d unique record(s).",
                folder_key,
                deduped_count,
                len(records),
            )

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
        try:
            tmp_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp_path.replace(self.data_file)
        except OSError as exc:
            logger.error("Failed to save data store to %s: %s", self.data_file, exc, exc_info=True)
            raise

        total_folders = len(payload.get("folders") or {})
        total_items = sum(
            len(f.get("items") or [])
            for f in (payload.get("folders") or {}).values()
            if isinstance(f, dict)
        )
        logger.info(
            "Saved v2 store to %s (%d folder(s), %d total record(s), updated_at=%s).",
            self.data_file,
            total_folders,
            total_items,
            payload["updated_at"],
        )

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

        if updated > 0:
            logger.info("Marked %d previously discovered link(s) as 'reviewed'.", updated)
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
            logger.warning(
                "Recording search error for folder '%s' (source=%s, query='%s'): %s",
                batch.folder,
                source_label,
                batch.query,
                batch.error,
            )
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

        added_count = 0
        matched_existing_count = 0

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
                matched_existing_count += 1
                existing = items[index_by_key[key]]
                existing["hits"] = int(existing.get("hits", 1)) + 1
                existing["last_seen"] = now
                existing["query_used"] = batch.query
                _append_unique(existing.setdefault("matched_expansions", []), expansion_marker)
                _append_unique(existing.setdefault("matched_queries", []), batch.query)
                if url in reviewed_set:
                    existing["status"] = "reviewed"
            else:
                added_count += 1
                index_by_key[key] = len(items)
                items.append(rec)

        logger.info(
            "Aggregated batch for folder '%s' (source=%s, query='%s'): %d new link(s), %d existing match(es).",
            batch.folder,
            source_label,
            batch.query,
            added_count,
            matched_existing_count,
        )
        return payload
