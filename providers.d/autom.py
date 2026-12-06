"""Explicit-only Autom source-search provider for Web Search Plus.

Autom (https://autom.dev) is a SERP API: one key returns live organic results
from Google, Bing, Brave, DuckDuckGo or Yahoo, and Google News for news
searches. The adapter calls fixed endpoints on Autom's API origin and projects
ranked links and snippets only. It does not call Autom's Google AI Mode or any
other answer-producing endpoint.
"""

from __future__ import annotations

import json
import math
import re
import socket
import unicodedata
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from wsp_sdk import (
    ProviderConfigError,
    ProviderRequestError,
    ProviderSpec,
    deadline_passed,
    dispatch_timeout,
    register_provider,
    search_result,
    source_result,
)

_API_ORIGIN = "https://api.autom.dev"
_ENGINE_PATHS = {
    "google": "/v1/google/search",
    "bing": "/v1/bing/search",
    "brave": "/v1/brave/search",
    "duckduckgo": "/v1/duckduckgo/search",
    "yahoo": "/v1/yahoo/search",
}
_NEWS_ENGINE = "google_news"
_NEWS_PATH = "/v1/google/news"
# Only these responses carry ``pagination.has_next_page``. Bing answers HTTP 500
# when ``page`` is sent, so it is never paginated.
_PAGINATED_ENGINES = {"google", _NEWS_ENGINE}
_MAX_PAGES = 3
# Google's ``tbs`` time filter. Autom's other engines and Google News expose no
# recency parameter, so freshness is reported as not applied for them.
_GOOGLE_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_ERROR_BYTES = 64 * 1024
_MAX_QUERY_CHARS = 2_000
_MAX_DOMAIN_COUNT = 20
_MAX_DOMAIN_CHARS = 253
_MAX_REQUEST_URL_CHARS = 8_192
_MAX_URL_CHARS = 8_192
_MAX_TITLE_CHARS = 1_000
_MAX_SNIPPET_CHARS = 8_000
_MAX_FIELD_CHARS = 1_000
_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_COUNTRY = re.compile(r"[a-z]{2}")
_LANGUAGE = re.compile(r"[a-z]{2,3}(?:-[a-z]{2,4})?")
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class _NoRedirectHandler(HTTPRedirectHandler):
    """Keep the API key on Autom's fixed API origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirectHandler())


def _open_request(request: Request, timeout: int):
    return _OPENER.open(request, timeout=timeout)


def _section(config: Any) -> Mapping[str, Any]:
    section = config.get("autom", {}) if isinstance(config, Mapping) else {}
    return section if isinstance(section, Mapping) else {}


def _timeout(config: Mapping[str, Any]) -> int:
    raw = _section(config).get("timeout", 30)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ProviderConfigError("autom_timeout_invalid") from None
    if not 1 <= value <= 120:
        raise ProviderConfigError("autom_timeout_invalid")
    return value


def _engine(args: Any, config: Mapping[str, Any]) -> str:
    if getattr(args, "search_type", "search") == "news":
        return _NEWS_ENGINE
    raw = _section(config).get("engine", "google")
    engine = raw.strip().lower() if isinstance(raw, str) else ""
    if engine not in _ENGINE_PATHS:
        raise ProviderConfigError("autom_engine_invalid")
    return engine


def _query(args: Any) -> str:
    value = getattr(args, "query", None)
    if not isinstance(value, str):
        raise ProviderConfigError("autom_query_invalid")
    value = value.strip()
    if not value or len(value) > _MAX_QUERY_CHARS:
        raise ProviderConfigError("autom_query_invalid")
    return value


def _has_control_or_space(value: str) -> bool:
    return any(
        character.isspace() or unicodedata.category(character).startswith("C")
        for character in value
    )


def _canonical_hostname(hostname: str) -> str:
    if not hostname or hostname.endswith("..") or _has_control_or_space(hostname):
        return ""
    token = hostname[:-1] if hostname.endswith(".") else hostname
    if not token.isascii():
        return ""
    canonical = token.lower()
    labels = canonical.split(".")
    if (
        len(canonical) > _MAX_DOMAIN_CHARS
        or len(labels) < 2
        or any(not _LABEL.fullmatch(label) for label in labels)
    ):
        return ""
    return canonical


def _clean_domains(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    if len(value) > _MAX_DOMAIN_COUNT:
        raise ProviderConfigError("autom_domains_invalid")
    domains: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ProviderConfigError("autom_domains_invalid")
        token = item.strip().lower()
        if token.startswith("*."):
            token = token[2:]
        canonical = _canonical_hostname(token)
        if not canonical:
            raise ProviderConfigError("autom_domains_invalid")
        if canonical not in domains:
            domains.append(canonical)
    return domains


def _with_site_operators(query: str, include: list[str], exclude: list[str]) -> str:
    """Restrict the query with ``site:`` operators, which every Autom engine honours."""
    parts = [query]
    if include:
        parts.append(" OR ".join(f"site:{domain}" for domain in include))
    parts.extend(f"-site:{domain}" for domain in exclude)
    return " ".join(parts)


def _domain_matches(hostname: str, domain: str) -> bool:
    return hostname == domain or hostname.endswith(f".{domain}")


def _url_allowed(url: str, include: list[str], exclude: list[str]) -> bool:
    hostname = _canonical_hostname(urlsplit(url).hostname or "")
    if not hostname or any(_domain_matches(hostname, domain) for domain in exclude):
        return False
    return not include or any(_domain_matches(hostname, domain) for domain in include)


def _locale_value(args: Any, config: Mapping[str, Any], field: str, pattern: re.Pattern) -> str:
    for raw in (getattr(args, field, None), _section(config).get(field)):
        value = raw.strip().lower() if isinstance(raw, str) else ""
        if value and pattern.fullmatch(value):
            return value
    return ""


def _requested_freshness(args: Any) -> str | None:
    # time_range wins over freshness, matching the engine's effective recency.
    for field in ("time_range", "freshness"):
        value = getattr(args, field, None)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return None


def _query_params(
    engine: str,
    query: str,
    country: str,
    language: str,
    freshness: str | None,
) -> dict[str, str]:
    params = {"query": query}
    if engine == "bing":
        # Bing takes ``cc`` for the country; ``mkt`` (which would carry the
        # language) cannot be combined with it, so no language is sent.
        if country:
            params["cc"] = country
        return params
    if country:
        params["gl"] = country
    if language:
        params["hl"] = language
    if engine == "google" and freshness in _GOOGLE_TBS:
        params["tbs"] = _GOOGLE_TBS[freshness]
    return params


def _retry_after(error: HTTPError) -> float | None:
    if error.code != 429:
        return None
    try:
        value = error.headers.get("Retry-After")
        if value is None:
            return None
        parsed = float(value)
    except (AttributeError, TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) and parsed >= 0 else None


def _error_text(error: HTTPError) -> str:
    try:
        raw = error.read(_MAX_ERROR_BYTES)
    except Exception:
        return ""
    if not isinstance(raw, bytes):
        return ""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return ""
    message = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(message, Mapping):
        message = message.get("message")
    return message.lower() if isinstance(message, str) else ""


def _http_error(error: HTTPError) -> ProviderRequestError:
    code = error.code
    if code == 401 and "rate limit" in _error_text(error):
        # Autom reports an exceeded rate limit as 401; it is not a bad key.
        return ProviderRequestError("autom_rate_limited", status_code=429, transient=True)
    if code == 402:
        return ProviderRequestError(
            "autom_http_402", status_code=402, transient=False, out_of_credit=True
        )
    return ProviderRequestError(
        f"autom_http_{code}",
        status_code=code,
        transient=code in _TRANSIENT_STATUS,
        retry_after=_retry_after(error),
    )


def _read_payload(response: Any) -> dict[str, Any]:
    raw = response.read(_MAX_RESPONSE_BYTES + 1)
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise ProviderRequestError("autom_response_too_large", transient=True)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderRequestError("autom_invalid_response", transient=True) from None
    if not isinstance(payload, dict):
        raise ProviderRequestError("autom_invalid_response", transient=True)
    if payload.get("error"):
        # Autom's error text is never echoed into WSP errors or logs.
        raise ProviderRequestError("autom_api_error", transient=False)
    if not isinstance(payload.get("organic_results"), list):
        raise ProviderRequestError("autom_invalid_response", transient=True)
    return payload


def _request(path: str, params: Mapping[str, Any], api_key: str, timeout: int) -> dict[str, Any]:
    request_url = f"{_API_ORIGIN}{path}?{urlencode(params)}"
    if len(request_url) > _MAX_REQUEST_URL_CHARS:
        raise ProviderConfigError("autom_request_too_large")
    request = Request(
        request_url,
        headers={
            "x-api-key": api_key,
            "Accept": "application/json",
            "User-Agent": "web-search-plus",
        },
        method="GET",
    )
    # Own transport: apply the engine's per-attempt cap and request deadline
    # like the shared HTTP client does (raises once the deadline has passed).
    timeout = dispatch_timeout(timeout)
    try:
        with _open_request(request, timeout) as response:
            return _read_payload(response)
    except HTTPError as exc:
        raise _http_error(exc) from None
    except (URLError, TimeoutError, socket.timeout, OSError):
        raise ProviderRequestError("autom_unavailable", transient=True) from None


def _safe_url(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > _MAX_URL_CHARS
        or _has_control_or_space(value)
    ):
        return ""
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme not in {"http", "https"}
        or not _canonical_hostname(hostname)
        or parsed.username is not None
        or parsed.password is not None
        or (port is not None and not 1 <= port <= 65_535)
    ):
        return ""
    return value


def _bounded_string(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = "".join(
        character
        for character in value
        if character in {" ", "\n", "\t"}
        or (not unicodedata.category(character).startswith("C") and not character.isspace())
    ).strip()
    return cleaned[:limit]


def _has_next_page(payload: Mapping[str, Any]) -> bool:
    pagination = payload.get("pagination")
    return isinstance(pagination, Mapping) and pagination.get("has_next_page") is True


def _freshness_metadata(engine: str, requested: str) -> dict[str, Any]:
    native = _GOOGLE_TBS.get(requested) if engine == "google" else None
    if native is not None:
        return {"requested": requested, "applied": True, "provider": "autom", "native_value": native}
    return {
        "requested": requested,
        "applied": False,
        "provider": "autom",
        "reason": f"autom engine {engine} has no recency filter",
    }


def execute_search(search_module, prov, args, key, config, routing_info):
    if not isinstance(key, str) or not key.strip():
        raise ProviderConfigError("autom_api_key_required")
    try:
        count = max(1, min(int(getattr(args, "max_results", 5)), 100))
    except (TypeError, ValueError):
        raise ProviderConfigError("autom_max_results_invalid") from None

    query = _query(args)
    engine = _engine(args, config)
    include_domains = _clean_domains(getattr(args, "include_domains", None))
    exclude_domains = _clean_domains(getattr(args, "exclude_domains", None))
    country = _locale_value(args, config, "country", _COUNTRY)
    language = _locale_value(args, config, "language", _LANGUAGE)
    freshness = _requested_freshness(args)
    params = _query_params(
        engine,
        _with_site_operators(query, include_domains, exclude_domains),
        country,
        language,
        freshness,
    )
    path = _NEWS_PATH if engine == _NEWS_ENGINE else _ENGINE_PATHS[engine]
    timeout = _timeout(config)
    api_key = key.strip()

    projected: list[dict[str, Any]] = []
    seen: set[str] = set()
    pages = 0
    while True:
        page_params = dict(params)
        if pages:
            page_params["page"] = str(pages + 1)
        payload = _request(path, page_params, api_key, timeout)
        pages += 1
        for item in payload["organic_results"]:
            if len(projected) >= count:
                break
            if not isinstance(item, Mapping):
                continue
            url = _safe_url(item.get("link"))
            if not url or url in seen or not _url_allowed(url, include_domains, exclude_domains):
                continue
            seen.add(url)
            fields: dict[str, Any] = {
                "title": _bounded_string(item.get("title"), _MAX_TITLE_CHARS),
                "snippet": _bounded_string(item.get("snippet"), _MAX_SNIPPET_CHARS),
                "position": len(projected) + 1,
            }
            for field, source_field in (("date", "date"), ("source", "source")):
                value = _bounded_string(item.get(source_field), _MAX_FIELD_CHARS)
                if value:
                    fields[field] = value
            projected.append(source_result(url, **fields))
        if (
            len(projected) >= count
            or engine not in _PAGINATED_ENGINES
            or pages >= _MAX_PAGES
            or not _has_next_page(payload)
            or deadline_passed()
        ):
            break

    metadata: dict[str, Any] = {"engine": engine, "pages": pages}
    locale = {"country": params.get("gl") or params.get("cc"), "language": params.get("hl")}
    metadata["locale_sent"] = {field: value for field, value in locale.items() if value}
    if freshness:
        metadata["freshness"] = _freshness_metadata(engine, freshness)

    return search_result(prov, query, projected, metadata=metadata)


PROVIDER = register_provider(
    ProviderSpec(
        id="autom",
        kind="search",
        env_var="AUTOM_API_KEY",
        display_name="Autom",
        description=(
            "Explicit-only Autom SERP API: live organic results from Google (default), Bing, "
            "Brave, DuckDuckGo or Yahoo (autom.engine), and Google News for news searches. "
            "Freshness applies to Google web search only."
        ),
        config_section="autom",
        capability_labels=("search", "news", "freshness"),
        upstream_capabilities=(
            "search",
            "news",
            "freshness",
            "locale",
            "domain-filtering",
        ),
        auto_allowed_by_default=False,
        recommended=False,
        supports_freshness=True,
        free_tier="1,000 free requests, no credit card; 1 credit per search",
        signup_url="https://app.autom.dev",
        execute_search=execute_search,
    )
)
