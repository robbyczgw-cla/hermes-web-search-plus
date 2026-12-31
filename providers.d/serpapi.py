"""Explicit-only SerpApi source-search provider for Web Search Plus."""

from __future__ import annotations

import json
import math
import unicodedata
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from wsp_sdk import (
    ProviderConfigError,
    ProviderRequestError,
    ProviderSpec,
    dispatch_timeout,
    register_provider,
    search_result,
    source_result,
)

_API_URL = "https://serpapi.com/search.json"
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_URL_CHARS = 8_192


class _NoRedirectHandler(HTTPRedirectHandler):
    """Never send the key in the URL to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirectHandler())


def _request(query: str, api_key: str) -> dict:
    try:
        params = urlencode({"engine": "google_light", "q": query, "api_key": api_key})
    except UnicodeEncodeError:
        params = None
    if params is None:
        raise ProviderConfigError("serpapi_request_encoding_invalid")
    url = f"{_API_URL}?{params}"
    if len(url) > _MAX_URL_CHARS:
        raise ProviderConfigError("serpapi_request_too_large")

    request = Request(url, headers={"Accept": "application/json"})
    failure = ProviderRequestError("serpapi_unavailable", transient=True)
    raw = None
    try:
        with _OPENER.open(request, timeout=dispatch_timeout(30)) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        # The error holds the request URL, and its body can echo the key.
        with error:
            failure = _http_failure(error)
    except (HTTPException, OSError):
        pass
    # Raise outside the handlers so the URL can't survive in __context__.
    if raw is None:
        raise failure
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise ProviderRequestError("serpapi_response_too_large")
    return _decode_payload(raw)


def _http_failure(error: HTTPError) -> ProviderRequestError:
    status = error.code
    quota = status == 429 and _quota_exhausted(error)
    return ProviderRequestError(
        f"serpapi_http_{status}",
        status_code=status,
        transient=(status == 429 and not quota) or 500 <= status < 600,
        out_of_credit=quota,
        retry_after=_retry_after(error) if status == 429 and not quota else None,
    )


def _retry_after(error: HTTPError) -> float | None:
    try:
        seconds = float(error.headers.get("Retry-After", ""))
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _quota_exhausted(response: HTTPError) -> bool:
    try:
        payload = json.loads(response.read(4_096))
    except (HTTPException, OSError, ValueError, RecursionError):
        return False
    return isinstance(payload, dict) and payload.get("error") == "Your account has run out of searches."


def _decode_payload(raw: bytes) -> dict:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        raise ProviderRequestError("serpapi_invalid_response")
    return payload


def _safe_url(value: object) -> str:
    if (
        not isinstance(value, str)
        or len(value) > _MAX_URL_CHARS
        or any(c == "\\" or c.isspace() or unicodedata.category(c).startswith("C") for c in value)
    ):
        return ""
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or (port is not None and not 1 <= port <= 65_535)
    ):
        return ""
    return value


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return "".join(
        c for c in value[:limit] if c in "\n\t" or not unicodedata.category(c).startswith("C")
    ).strip()


def execute_search(search_module, prov, args, key, config, routing_info):
    if not key or not key.strip():
        raise ProviderConfigError("serpapi_api_key_required")
    if args.include_domains or args.exclude_domains:
        raise ProviderConfigError("serpapi_does_not_support_domain_filters")

    query = args.query.strip()
    payload = _request(query, key.strip())
    if payload.get("error"):
        info = payload.get("search_information")
        if isinstance(info, dict) and info.get("organic_results_state") == "Fully empty":
            return search_result(prov, query, [])
        raise ProviderRequestError("serpapi_search_failed")

    organic = payload.get("organic_results")
    if not isinstance(organic, list):
        raise ProviderRequestError("serpapi_invalid_response")

    results = []
    for row in organic:
        if not isinstance(row, dict) or not (url := _safe_url(row.get("link"))):
            continue
        source = source_result(url, title=_text(row.get("title"), 1_000), snippet=_text(row.get("snippet"), 8_000))
        if date := _text(row.get("date"), 1_000):
            source["date"] = date
        results.append(source)
        if len(results) >= args.max_results:
            break
    return search_result(prov, query, results)


PROVIDER = register_provider(
    ProviderSpec(
        id="serpapi",
        kind="search",
        env_var="SERPAPI_API_KEY",
        display_name="SerpApi",
        description=(
            'Set `SERPAPI_API_KEY` and select `provider="serpapi"` for source-only web search; '
            "freshness, news, locale, and domain filters are not supported."
        ),
        config_section="serpapi",
        capability_labels=("search",),
        signup_url="https://serpapi.com/manage-api-key",
        execute_search=execute_search,
    )
)
