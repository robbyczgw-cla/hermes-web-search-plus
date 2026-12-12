"""Filesystem cache helpers for Web Search Plus."""

import hashlib
import json
import os
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, Optional


# Default: ".cache" next to the host directory (the plugin dir), as before the
# move into wsp_core/. abspath on purpose: a symlinked plugin keeps its path.
CACHE_DIR = Path(os.environ.get("WSP_CACHE_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".cache")))
DEFAULT_CACHE_TTL = 3600  # 1 hour in seconds
PROVIDER_HEALTH_FILENAME = "provider_health.json"


WEB_TEXT_CACHE_DIRNAME = "web"
MAX_STORED_TEXT_CHARS = 2_000_000


def _atomic_write_text(path: Path, text: str) -> None:
    """Write text through a temp file and atomic replace to avoid torn cache reads."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _get_web_text_cache_path(url: str) -> Path:
    """Return the stable full-text cache path for an extracted URL."""
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / WEB_TEXT_CACHE_DIRNAME / f"{key}.md"


def _iter_web_text_cache_files():
    """Yield stored web full-text files, tolerating a missing web cache dir."""
    web_dir = CACHE_DIR / WEB_TEXT_CACHE_DIRNAME
    if not web_dir.exists():
        return iter(())
    return web_dir.glob("*.md")


def _iter_web_text_temp_files():
    """Yield orphaned atomic-write temp files from the web full-text store."""
    web_dir = CACHE_DIR / WEB_TEXT_CACHE_DIRNAME
    if not web_dir.exists():
        return iter(())
    return web_dir.glob("*.tmp")


def _web_text_cache_stats() -> Dict[str, Any]:
    """Return count and size stats for page-on-demand full-text files."""
    entries = []
    total_size = 0
    for web_file in _iter_web_text_cache_files():
        try:
            total_size += web_file.stat().st_size
            entries.append(web_file)
        except IOError:
            pass
    return {
        "web_text_entries": len(entries),
        "web_text_size_bytes": total_size,
        "web_text_size_kb": round(total_size / 1024, 2),
        "web_text_cache_dir": str(CACHE_DIR / WEB_TEXT_CACHE_DIRNAME),
    }


def store_web_text(url: str, text: str, max_chars: int = MAX_STORED_TEXT_CHARS) -> Dict[str, Any]:
    """Store cleaned extracted text under cache/web and return storage metadata.

    The write is intentionally separate from the search-result JSON cache so
    cache_clear() does not collide with page-on-demand full-text files.
    """
    path = _get_web_text_cache_path(url)
    original_chars = len(text)
    capped = original_chars > max_chars
    stored_text = text[:max_chars] if capped else text
    if capped:
        stored_text = stored_text.rstrip() + f"\n\n[TRUNCATED: stored text capped at {max_chars} characters]\n"
    try:
        _atomic_write_text(path, stored_text)
    except IOError as e:
        print(json.dumps({"web_text_cache_write_error": str(e)}), file=sys.stderr)
        return {
            "stored": False,
            "path": str(path),
            "capped": capped,
            "original_chars": original_chars,
            "stored_chars": len(stored_text),
            "error": str(e),
        }
    return {
        "stored": True,
        "path": str(path),
        "capped": capped,
        "original_chars": original_chars,
        "stored_chars": len(stored_text),
    }


def normalize_query_for_cache(query: str) -> str:
    """Query as it counts for cache identity: NFC, casefolded, one space per whitespace run.

    Only cache keys use this. Providers and users keep seeing the raw query.
    """
    if not isinstance(query, str):
        return query
    return " ".join(unicodedata.normalize("NFC", query).casefold().split())


def search_credential_context(providers, config: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    """Opaque effective credential/opt-in identities, including missing keys.

    Use the circuit store's local HMAC secret so neither cache keys nor cache
    envelopes disclose credentials or permit offline guesses of small secrets.
    Anonymous providers share evidence only when their opt-in also agrees.
    """
    from .config import get_api_key, keyless_public_allowed, load_config
    from .credentials import is_secret_scope_error
    from .state_store_v3 import SQLiteStateStore

    config = load_config() if config is None else config
    settings = config.get("v3") or {}
    cache_dir = Path(settings.get("cache_dir") or CACHE_DIR)
    store = SQLiteStateStore(settings.get("state_path") or cache_dir / "v3" / "state.sqlite3")
    identities = {}
    for provider in sorted(set(providers)):
        try:
            credential = get_api_key(provider, config)
        except ValueError as exc:
            if is_secret_scope_error(exc):
                raise
            # Invalid/blocked endpoints are not a configured credential.
            credential = None
        provider_cfg = config.get(provider) or {}
        material = json.dumps({
            "credential": credential or None,
            "search_settings": {k: provider_cfg[k] for k in (
                "api_url", "base_url", "base_path", "search_url", "instance_url",
                "endpoint", "url", "safesearch", "engines", "sources", "topic", "depth",
                "page", "country", "language", "gl", "hl",
            ) if k in provider_cfg},
            "public": keyless_public_allowed(provider, config),
        }, sort_keys=True)
        identities[provider] = store.fingerprint_credential(material)
    return identities


def _build_cache_payload(query: str, provider: str, max_results: int, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build normalized payload used for cache key hashing."""
    payload = {
        "query": normalize_query_for_cache(query),
        "provider": provider,
        "max_results": max_results,
    }
    if params:
        payload.update(params)
    # Resolve at lookup/write time, never trust a caller-supplied fingerprint.
    payload["credential_scope"] = search_credential_context([provider])
    return payload


def _get_cache_key(query: str, provider: str, max_results: int, params: Optional[Dict[str, Any]] = None) -> str:
    """Generate a unique cache key from all relevant query parameters."""
    payload = _build_cache_payload(query, provider, max_results, params)
    key_string = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(key_string.encode("utf-8")).hexdigest()[:32]


def _get_cache_path(cache_key: str) -> Path:
    """Get the file path for a cache entry."""
    return CACHE_DIR / f"{cache_key}.json"


def _ensure_cache_dir() -> None:
    """Create cache directory if it doesn't exist."""
    # 0700: cached files carry search queries/results that other local users
    # have no business listing or reading.
    CACHE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    """Write JSON through a temp file and atomic replace to avoid torn cache reads."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


_SEARCH_CACHE_MARKER_FIELDS = frozenset({
    "_cache_timestamp",
    "_cache_key",
    "_cache_query",
    "_cache_provider",
})


def _read_search_cache_envelope(path: Path) -> Optional[Dict[str, Any]]:
    """Return a WSP search-cache envelope, or ``None`` for shared foreign state."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except (ValueError, OSError):
        return None
    if not isinstance(payload, dict):
        return None
    if not _SEARCH_CACHE_MARKER_FIELDS.issubset(payload):
        return None
    return payload


def cache_get(query: str, provider: str, max_results: int, ttl: int = DEFAULT_CACHE_TTL, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """
    Retrieve cached search results if they exist and are not expired.

    Args:
        query: The search query
        provider: The search provider
        max_results: Maximum results requested
        ttl: Time-to-live in seconds (default: 1 hour)

    Returns:
        Cached result dict or None if not found/expired
    """
    cache_key = _get_cache_key(query, provider, max_results, params)
    cache_path = _get_cache_path(cache_key)

    if not cache_path.exists():
        return None

    cached = _read_search_cache_envelope(cache_path)
    written = cached["_cache_timestamp"] if cached is not None else None
    if not isinstance(written, (int, float)) or time.time() - written > ttl:
        # Expired or damaged (not JSON, not an entry, no usable timestamp):
        # remove it, or the same query would hit the same file every time.
        cache_path.unlink(missing_ok=True)
        return None
    return cached


def cache_put(query: str, provider: str, max_results: int, result: Dict[str, Any], params: Optional[Dict[str, Any]] = None) -> None:
    """
    Store search results in cache.

    Args:
        query: The search query
        provider: The search provider
        max_results: Maximum results requested
        result: The search result to cache
    """
    _ensure_cache_dir()

    cache_key = _get_cache_key(query, provider, max_results, params)
    cache_path = _get_cache_path(cache_key)

    # Add cache metadata
    cached_result = result.copy()
    cached_result["_cache_timestamp"] = time.time()
    cached_result["_cache_key"] = cache_key
    cached_result["_cache_query"] = query
    cached_result["_cache_provider"] = provider
    cached_result["_cache_max_results"] = max_results
    cached_result["_cache_params"] = params or {}

    try:
        _atomic_write_json(cache_path, cached_result)
    except IOError as e:
        # Non-fatal: log to stderr but don't fail
        print(json.dumps({"cache_write_error": str(e)}), file=sys.stderr)


def cache_clear() -> Dict[str, Any]:
    """
    Clear cached search results and page-on-demand full-text files.

    Provider health is intentionally preserved.

    Returns:
        Stats about what was cleared
    """
    if not CACHE_DIR.exists():
        return {
            "cleared": 0,
            "web_text_cleared": 0,
            "web_text_tmp_cleared": 0,
            "web_text_errors": 0,
            "size_freed_bytes": 0,
            "size_freed_kb": 0,
            "json_size_freed_bytes": 0,
            "web_text_size_freed_bytes": 0,
            "web_text_tmp_size_freed_bytes": 0,
            "message": "Cache directory does not exist",
        }

    count = 0
    size_freed = 0
    web_text_count = 0
    web_text_errors = 0
    web_text_size_freed = 0
    web_text_tmp_count = 0
    web_text_tmp_size_freed = 0

    for cache_file in CACHE_DIR.glob("*.json"):
        cached = _read_search_cache_envelope(cache_file)
        if cached is None:
            continue
        try:
            size_freed += cache_file.stat().st_size
            cache_file.unlink()
            count += 1
        except IOError:
            pass

    for web_file in _iter_web_text_cache_files():
        try:
            file_size = web_file.stat().st_size
            web_file.unlink()
            web_text_size_freed += file_size
            web_text_count += 1
        except IOError:
            web_text_errors += 1

    for tmp_file in _iter_web_text_temp_files():
        try:
            file_size = tmp_file.stat().st_size
            tmp_file.unlink()
            web_text_tmp_size_freed += file_size
            web_text_tmp_count += 1
        except IOError:
            web_text_errors += 1

    total_size_freed = size_freed + web_text_size_freed + web_text_tmp_size_freed
    return {
        "cleared": count,
        "web_text_cleared": web_text_count,
        "web_text_tmp_cleared": web_text_tmp_count,
        "web_text_errors": web_text_errors,
        "size_freed_bytes": total_size_freed,
        "size_freed_kb": round(total_size_freed / 1024, 2),
        "json_size_freed_bytes": size_freed,
        "web_text_size_freed_bytes": web_text_size_freed,
        "web_text_tmp_size_freed_bytes": web_text_tmp_size_freed,
        "message": f"Cleared {count} cached entries and {web_text_count} web text files",
    }


def cache_stats() -> Dict[str, Any]:
    """
    Get statistics about the cache.

    Returns:
        Dict with cache statistics
    """
    if not CACHE_DIR.exists():
        return {
            "total_entries": 0,
            "total_size_bytes": 0,
            "total_size_kb": 0,
            "total_size_bytes_including_web": 0,
            "total_size_kb_including_web": 0,
            "web_text_entries": 0,
            "web_text_size_bytes": 0,
            "web_text_size_kb": 0,
            "web_text_cache_dir": str(CACHE_DIR / WEB_TEXT_CACHE_DIRNAME),
            "oldest": None,
            "newest": None,
            "cache_dir": str(CACHE_DIR),
            "exists": False,
        }

    total_size = 0
    entry_count = 0
    oldest_time = None
    newest_time = None
    oldest_query = None
    newest_query = None
    provider_counts = {}

    for cache_file in CACHE_DIR.glob("*.json"):
        cached = _read_search_cache_envelope(cache_file)
        if cached is None:
            continue
        try:
            stat = cache_file.stat()
            total_size += stat.st_size
            entry_count += 1

            ts = cached.get("_cache_timestamp", 0)
            query = cached.get("_cache_query", "unknown")
            provider = cached.get("_cache_provider", "unknown")

            provider_counts[provider] = provider_counts.get(provider, 0) + 1

            if oldest_time is None or ts < oldest_time:
                oldest_time = ts
                oldest_query = query
            if newest_time is None or ts > newest_time:
                newest_time = ts
                newest_query = query
        except IOError:
            pass

    web_stats = _web_text_cache_stats()
    total_with_web = total_size + web_stats["web_text_size_bytes"]
    return {
        "total_entries": entry_count,
        "total_size_bytes": total_size,
        "total_size_kb": round(total_size / 1024, 2),
        "total_size_bytes_including_web": total_with_web,
        "total_size_kb_including_web": round(total_with_web / 1024, 2),
        **web_stats,
        "providers": provider_counts,
        "oldest": {
            "timestamp": oldest_time,
            "age_seconds": int(time.time() - oldest_time) if oldest_time else None,
            "query": oldest_query
        } if oldest_time else None,
        "newest": {
            "timestamp": newest_time,
            "age_seconds": int(time.time() - newest_time) if newest_time else None,
            "query": newest_query
        } if newest_time else None,
        "cache_dir": str(CACHE_DIR),
        "exists": True,
    }


FRESHNESS_CACHE_TTL = {
    "hour": 60,
    "day": 300,
    "week": 1800,
    "month": 3600,
    "year": 3600,
}


# Query intents (wsp_core/intents.py) whose answers go stale within minutes. An
# intent only ever lowers the TTL; the others keep the recency and freshness
# caps alone.
CLASS_CACHE_TTL = {
    "news": 300,
    "security": 300,
}


def routing_class_of(routing: Optional[Dict[str, Any]]) -> Optional[str]:
    """Routing class carried by a routing/plan dict, or None when it has no analysis."""
    summary = (routing or {}).get("analysis_summary")
    routing_class = summary.get("routing_class") if isinstance(summary, dict) else None
    return routing_class if isinstance(routing_class, str) else None


def _query_routing_class(query: str) -> Optional[str]:
    """Query intent computed from the query alone (no plan, e.g. an explicit provider)."""
    try:
        from .intents import classify_intent

        return classify_intent(query).intent
    except Exception:
        return None


def recency_cache_ttl_cap(
    query: str,
    freshness: Optional[str] = None,
    routing_class: Optional[str] = None,
) -> int:
    """Shortest TTL allowed for this query's recency, freshness and class signals."""
    caps = [DEFAULT_CACHE_TTL]
    if freshness:
        caps.append(
            FRESHNESS_CACHE_TTL.get(str(freshness).strip().lower(), DEFAULT_CACHE_TTL)
        )
    try:
        from .routing import detect_recency

        is_recency, score = detect_recency(query or "")
    except Exception:
        is_recency, score = False, 0.0
    if is_recency:
        caps.append(60 if score >= 3.0 else 300)
    # The planned class wins; without a plan the same classifier runs on the query.
    if routing_class is None:
        routing_class = _query_routing_class(query or "")
    caps.append(CLASS_CACHE_TTL.get(routing_class, DEFAULT_CACHE_TTL))
    return min(caps)


def effective_search_cache_ttl(
    query: str,
    *,
    freshness: Optional[str] = None,
    requested_ttl: Optional[int] = None,
    routing_class: Optional[str] = None,
) -> int:
    """Cap the search-cache TTL. Explicit no_cache still bypasses lookup."""
    requested = DEFAULT_CACHE_TTL if requested_ttl is None else int(requested_ttl)
    if requested <= 0:
        requested = DEFAULT_CACHE_TTL
    return min(requested, recency_cache_ttl_cap(query, freshness, routing_class))
