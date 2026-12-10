from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
import re
from typing import Any, Callable
from urllib.parse import urlparse

DEFAULT_MAX_WORDS = 28
DEFAULT_MAX_EXPANSIONS = 5

logger = logging.getLogger("esearcher.expander")

ExpandInferCallable = Callable[[str], str]


@dataclass(frozen=True)
class SearchTask:
    """Single ready-to-search task queued for Searcher."""

    profile: str
    search_name: str
    query: str
    source: str  # "base" | "expansion"
    expansion_term: str | None = None
    filetype: str | None = None


@dataclass
class ExpanderResult:
    """Result of processing a single topic from expander_queue.json."""

    changed: bool
    detail: str
    warnings: list[str] = field(default_factory=list)
    enqueued_count: int = 0


_SYNONYM_MAP: dict[str, list[str]] = {
    "grant": ["funding opportunity", "call for proposals", "research support", "innovation challenge"],
    "grants": ["funding opportunity", "call for proposals", "research support", "innovation challenge"],
    "funding": ["grant", "call for proposals", "research support", "non-dilutive funding"],
    "garbage": ["waste", "refuse", "municipal sanitation", "trash"],
    "collector": ["assembler", "hauler", "collection", "retrieval"],
    "cleaner": ["sanitizer", "purifier", "scrubber", "remediator"],
    "tidal": ["marine energy", "ocean current", "wave energy", "hydrokinetic"],
    "energy": ["power", "renewable energy", "clean power", "generation"],
    "aerospace": ["aviation", "flight systems", "propulsion", "orbital"],
}


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON atomically via a temporary sibling file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        logger.error("Failed atomic JSON write to %s: %s", path, exc, exc_info=True)
        raise
    logger.debug("Atomically wrote JSON file %s.", path)


def _read_json_list(path: Path) -> list[Any]:
    """Read a JSON list from disk, returning [] if missing or empty."""
    if not path.is_file():
        logger.debug("Queue file %s does not exist; returning [].", path)
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        logger.debug("Queue file %s is empty; returning [].", path)
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("Failed to parse JSON list in %s: %s", path, exc, exc_info=True)
        raise
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        return list(parsed["items"])
    err_msg = f"Expected JSON list in {path}"
    logger.error(err_msg)
    raise ValueError(err_msg)


def _normalize_exclusion(entry: str) -> str | None:
    """Convert a domain, URL, or -site:... string into '-site:<host>'."""
    val = entry.strip()
    if not val:
        return None
    if val.startswith("-"):
        val = val[1:].strip()
    if val.lower().startswith("site:"):
        val = val[5:].strip()
    if "://" in val or "/" in val:
        parsed = urlparse(val if "://" in val else f"https://{val}")
        host = (parsed.hostname or "").lower().strip(".")
    else:
        host = val.split("?")[0].split("#")[0].lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host):
        logger.debug("Ignoring invalid domain exclusion entry: '%s'.", entry)
        return None
    return f"-site:{host}"


def _clamp_query_words(query_str: str, max_words: int) -> tuple[str, bool]:
    """Clamp a query string to max_words tokens without breaking quoted phrases."""
    tokens = re.findall(r'"[^"]+"|\S+', query_str.strip())
    if len(tokens) <= max_words:
        return " ".join(tokens), False
    return " ".join(tokens[:max_words]), True


def _parse_terms_from_output(raw_text: str) -> list[str]:
    """Parse expansion terms from JSON or newline-delimited Qwen2-0.5B output."""
    text = raw_text.strip()
    if not text:
        return []

    fenced = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else text

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and isinstance(parsed.get("terms"), list):
            return [str(t).strip() for t in parsed["terms"] if str(t).strip()]
        if isinstance(parsed, list):
            return [str(t).strip() for t in parsed if str(t).strip()]
    except json.JSONDecodeError as exc:
        logger.debug("Model output was not valid JSON (%s); falling back to line parser.", exc)

    terms: list[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip().strip('"').strip(",")
        if cleaned and not cleaned.startswith("{") and not cleaned.startswith("}"):
            terms.append(cleaned)
    return terms


class Expander:
    """Consumes one topic from expander_queue.json and enqueues base + expanded search tasks."""

    def __init__(
        self,
        data_root: Path | str = Path("data"),
        expander_queue_path: Path | str | None = None,
        searcher_queue_path: Path | str | None = None,
        max_words: int = DEFAULT_MAX_WORDS,
        max_expansions: int = DEFAULT_MAX_EXPANSIONS,
        infer_fn: ExpandInferCallable | None = None,
    ) -> None:
        self.data_root = Path(data_root)
        self.expander_queue_path = (
            Path(expander_queue_path)
            if expander_queue_path
            else self.data_root / "expander_queue.json"
        )
        self.searcher_queue_path = (
            Path(searcher_queue_path)
            if searcher_queue_path
            else self.data_root / "searcher_queue.json"
        )
        self.max_words = max(1, int(max_words))
        self.max_expansions = max(0, int(max_expansions))
        self.infer_fn = infer_fn

    def _load_profile(self, profile_key: str) -> dict[str, Any]:
        """Load data/<profile>/profile.json if present."""
        profile_path = self.data_root / profile_key / "profile.json"
        if not profile_path.is_file():
            logger.debug("No profile.json found for profile '%s' at %s.", profile_key, profile_path)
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

    def _build_prompt(self, topic: str, filetype: str | None, max_terms: int) -> str:
        """Build a concise vocabulary/phrase expansion prompt for Qwen2-0.5B."""
        ft_note = f" Target filetype: {filetype}." if filetype else ""
        return (
            "Expand the search topic into concise vocabulary synonyms, neighboring phrases, "
            f"and alternative formulations (at most {max_terms} short phrases).{ft_note} "
            'Respond ONLY with JSON: {"terms": ["phrase 1", "phrase 2"]}.\n'
            f"Topic: {topic}\n"
            "JSON:"
        )

    def _fallback_terms(self, topic: str, max_terms: int) -> list[str]:
        """Deterministic vocabulary/phrase expansion when Qwen2-0.5B runtime is not invoked."""
        words = re.findall(r"[A-Za-z0-9_-]+", topic.lower())
        candidates: list[str] = []

        for w in words:
            for syn in _SYNONYM_MAP.get(w, []):
                if syn.lower() not in {c.lower() for c in candidates}:
                    candidates.append(syn)
                if len(candidates) >= max_terms:
                    return candidates

        if len(words) >= 2:
            swapped = " ".join(reversed(words))
            if swapped.lower() != topic.strip().lower() and swapped.lower() not in {
                c.lower() for c in candidates
            }:
                candidates.append(swapped)

        return candidates[:max_terms]

    def expand_terms(self, topic: str, filetype: str | None = None) -> list[str]:
        """Return deduplicated vocabulary/phrase expansion candidates for a topic."""
        limit = self.max_expansions
        if limit <= 0:
            logger.info("max_expansions <= 0; skipping expansion term generation for '%s'.", topic)
            return []

        raw_terms: list[str] = []
        used_model = False
        if self.infer_fn is not None:
            try:
                raw_out = self.infer_fn(self._build_prompt(topic, filetype, limit))
                raw_terms = _parse_terms_from_output(raw_out)
                used_model = True
                logger.info(
                    "Model inference returned %d raw expansion candidate(s) for '%s'.",
                    len(raw_terms),
                    topic,
                )
            except Exception as exc:
                logger.warning(
                    "Model inference failed for topic '%s' (%s); falling back to deterministic terms.",
                    topic,
                    exc,
                    exc_info=True,
                )
                raw_terms = []

        if not raw_terms:
            raw_terms = self._fallback_terms(topic, limit)
            logger.info(
                "Using deterministic fallback expansion for '%s' (model_used=%s): %d candidate(s).",
                topic,
                used_model,
                len(raw_terms),
            )

        topic_norm = topic.strip().lower()
        seen: set[str] = {topic_norm}
        cleaned_terms: list[str] = []
        for term in raw_terms:
            t = " ".join(term.strip().split())
            if not t:
                continue
            low = t.lower()
            if low in seen:
                logger.debug("Skipping duplicate/base-matching expansion term: '%s'.", t)
                continue
            seen.add(low)
            cleaned_terms.append(t)
            if len(cleaned_terms) >= limit:
                break

        logger.info("Finalized %d unique expansion term(s) for '%s': %s", len(cleaned_terms), topic, cleaned_terms)
        return cleaned_terms

    def _assemble_query_string(
        self,
        core_phrase: str,
        filetype: str | None,
        exclusions: list[str],
        max_words: int,
        warnings: list[str],
        label: str,
    ) -> str:
        """Assemble a ready-to-search query string with optional filetype and -site: filters."""
        parts: list[str] = [core_phrase.strip()]
        if filetype and filetype.strip():
            ft = filetype.strip().lstrip(".")
            if not ft.startswith("filetype:"):
                ft = f"filetype:{ft}"
            parts.append(ft)

        for excl in exclusions:
            token = _normalize_exclusion(excl)
            if token and token not in parts:
                parts.append(token)

        joined = " ".join(p for p in parts if p).strip()
        clamped, was_clamped = _clamp_query_words(joined, max_words)
        if was_clamped:
            msg = f"[{label}] Clamped query to {max_words} words: '{clamped}'"
            warnings.append(msg)
            logger.warning(msg)
        return clamped

    def run_once(self) -> tuple[bool, str, list[str]]:
        """Pop one topic from expander_queue.json, enqueue search tasks, and save both queues."""
        res = self.expand_next()
        return res.changed, res.detail, res.warnings

    def expand_next(self) -> ExpanderResult:
        """Execute one expansion operation from expander_queue.json."""
        warnings: list[str] = []
        exp_queue = _read_json_list(self.expander_queue_path)
        if not exp_queue:
            logger.info("Expander queue %s is empty; nothing to expand.", self.expander_queue_path)
            return ExpanderResult(
                changed=False,
                detail="expander_queue.json is empty.",
                warnings=[],
                enqueued_count=0,
            )

        raw_item = exp_queue.pop(0)
        _atomic_write_json(self.expander_queue_path, exp_queue)
        logger.info(
            "Popped 1 topic from %s (%d remaining).",
            self.expander_queue_path,
            len(exp_queue),
        )

        if not isinstance(raw_item, dict):
            warn_msg = "Malformed item in expander_queue.json skipped."
            warnings.append(warn_msg)
            logger.warning("Dropped malformed non-dict queue entry: %r", raw_item)
            return ExpanderResult(
                changed=True,
                detail="Dropped malformed non-object entry from expander_queue.json.",
                warnings=warnings,
                enqueued_count=0,
            )

        profile_key = str(raw_item.get("profile") or "0").strip()
        topic = str(raw_item.get("topic") or raw_item.get("query") or "").strip()
        filetype_raw = raw_item.get("filetype")
        filetype = str(filetype_raw).strip() if filetype_raw else None

        profile = self._load_profile(profile_key)
        search_name = str(
            raw_item.get("search_name") or profile.get("search_name") or f"Query {profile_key}"
        ).strip()

        if profile.get("enabled") is False:
            logger.info("Profile '%s' is disabled; skipping topic '%s'.", profile_key, topic)
            return ExpanderResult(
                changed=True,
                detail=f"Dequeued topic for disabled profile '{profile_key}'; skipped enqueuing.",
                warnings=warnings,
                enqueued_count=0,
            )

        if not topic:
            warn_msg = f"Topic item for profile '{profile_key}' had empty topic; skipped."
            warnings.append(warn_msg)
            logger.warning(warn_msg)
            return ExpanderResult(
                changed=True,
                detail=f"Dequeued empty topic for profile '{profile_key}'.",
                warnings=warnings,
                enqueued_count=0,
            )

        max_words = max(1, int(raw_item.get("max_words") or profile.get("max_words") or self.max_words))
        max_exclusions = max(
            0, int(profile.get("max_exclusions") if profile.get("max_exclusions") is not None else 10)
        )

        raw_exclusions = profile.get("exclude_domains")
        exclusions: list[str] = []
        if isinstance(raw_exclusions, list):
            for entry in raw_exclusions:
                tok = _normalize_exclusion(str(entry))
                if tok and tok not in exclusions:
                    exclusions.append(tok)
            if len(exclusions) > max_exclusions:
                exclusions = exclusions[-max_exclusions:]

        new_tasks: list[SearchTask] = []

        base_query = self._assemble_query_string(
            core_phrase=topic,
            filetype=filetype,
            exclusions=exclusions,
            max_words=max_words,
            warnings=warnings,
            label=f"profile {profile_key} base",
        )
        if base_query:
            new_tasks.append(
                SearchTask(
                    profile=profile_key,
                    search_name=search_name,
                    query=base_query,
                    source="base",
                    expansion_term=None,
                    filetype=filetype,
                )
            )
            logger.debug("Prepared base task for profile '%s': '%s'.", profile_key, base_query)

        expansion_terms = self.expand_terms(topic, filetype=filetype)
        seen_queries: set[str] = {base_query}

        for term in expansion_terms:
            exp_query = self._assemble_query_string(
                core_phrase=term,
                filetype=filetype,
                exclusions=exclusions,
                max_words=max_words,
                warnings=warnings,
                label=f"profile {profile_key} exp:{term}",
            )
            if not exp_query:
                continue
            if exp_query in seen_queries:
                logger.debug("Skipping duplicate assembled expansion query: '%s'.", exp_query)
                continue
            seen_queries.add(exp_query)
            new_tasks.append(
                SearchTask(
                    profile=profile_key,
                    search_name=search_name,
                    query=exp_query,
                    source="expansion",
                    expansion_term=term,
                    filetype=filetype,
                )
            )
            logger.debug("Prepared expansion task for profile '%s': '%s'.", profile_key, exp_query)

        search_queue = _read_json_list(self.searcher_queue_path)
        for t in new_tasks:
            search_queue.append(
                {
                    "profile": t.profile,
                    "search_name": t.search_name,
                    "query": t.query,
                    "source": t.source,
                    "expansion_term": t.expansion_term,
                    "filetype": t.filetype,
                }
            )
        _atomic_write_json(self.searcher_queue_path, search_queue)

        exp_count = len(new_tasks) - 1 if base_query else len(new_tasks)
        detail = (
            f"Expanded topic '{topic}' for profile '{profile_key}' -> "
            f"enqueued {len(new_tasks)} task(s) (1 base, {exp_count} expansion)."
        )
        logger.info("%s (searcher_queue total=%d).", detail, len(search_queue))
        return ExpanderResult(
            changed=True,
            detail=detail,
            warnings=warnings,
            enqueued_count=len(new_tasks),
        )
