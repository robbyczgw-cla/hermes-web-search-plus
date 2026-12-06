"""Contract tests for the explicit-only Autom SDK provider.

Autom's HTTP surface is mocked: no test performs a network request or needs a
live key.
"""

from __future__ import annotations

import io
import json
from email.message import Message
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import pytest

from wsp_core import config as config_module
from wsp_core import provider_registry
from wsp_core import providers
from wsp_core import search
from wsp_core.http_client import ProviderRequestError
from wsp_core.provider_adapter_protocol import validate_adapter_result
from wsp_sdk import ProviderConfigError


class FakeResponse:
    def __init__(self, payload=None, *, raw: bytes | None = None):
        self._raw = raw if raw is not None else json.dumps(payload).encode("utf-8")
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        return self._raw if size < 0 else self._raw[:size]


def _provider_globals():
    spec = provider_registry.PROVIDER_SPECS["autom"]
    return spec, spec.execute_search.__globals__


def _args(**overrides):
    values = {
        "query": "autom contract query",
        "max_results": 3,
        "freshness": None,
        "time_range": None,
        "include_domains": None,
        "exclude_domains": None,
        "search_type": "search",
        "country": None,
        "language": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _organic(*links, date=None):
    items = []
    for index, link in enumerate(links, start=1):
        item = {
            "link": link,
            "title": f"Title {index}",
            "snippet": f"Snippet {index}",
            "domain": urlsplit(link).hostname,
            "position": index,
        }
        if date:
            item["date"] = date
        items.append(item)
    return items


def _run(monkeypatch, pages, *, args=None, config=None, key="autom-test-key"):
    """Run a search against queued fake pages; return (result, captured requests)."""
    spec, module = _provider_globals()
    queue = list(pages)
    captured = []

    def fake_open(request, timeout):
        captured.append((request, timeout))
        return FakeResponse(queue.pop(0))

    monkeypatch.setitem(module, "_open_request", fake_open)
    result = spec.execute_search(
        None,
        "autom",
        args if args is not None else _args(),
        key,
        config if config is not None else {"autom": {"timeout": 17}},
        {},
    )
    return result, captured


def _params(request):
    return parse_qs(urlsplit(request.full_url).query)


def _http_error(status, body=b"", headers=None):
    return HTTPError(
        "https://api.autom.dev/v1/google/search?query=safe",
        status,
        "error",
        headers or Message(),
        io.BytesIO(body),
    )


def test_autom_registers_as_explicit_only_search_provider():
    spec = provider_registry.PROVIDER_SPECS["autom"]

    assert spec.kind == "search"
    assert spec.env_var == "AUTOM_API_KEY"
    assert spec.display_name == "Autom"
    assert spec.config_section == "autom"
    assert spec.keyless is False
    assert spec.auto_allowed_by_default is False
    assert spec.recommended is False
    assert spec.production is True
    assert spec.supports_freshness is True
    assert spec.capability_labels == ("search", "news", "freshness")
    assert spec.signup_url == "https://app.autom.dev"
    assert "autom" in provider_registry.SEARCH_PROVIDER_IDS
    assert "autom" not in provider_registry.EXTRACT_PROVIDER_IDS
    assert "autom" not in provider_registry.DEFAULT_PROVIDER_PRIORITY
    assert provider_registry.DEFAULT_AUTO_ALLOW["autom"] is False


def test_autom_key_configures_the_provider(monkeypatch):
    monkeypatch.setenv("AUTOM_API_KEY", "fake-autom-test-key")
    config = config_module._deepcopy_default_config()
    assert config_module.provider_configured("autom", config)


def test_autom_projects_google_request_and_source_only_response(monkeypatch):
    payload = {
        "organic_results": [
            {
                "link": "https://docs.python.org/3/",
                "title": "Python docs",
                "snippet": "Official Python documentation.",
                "domain": "docs.python.org",
                "source": "Python",
                "position": 1,
            },
            {
                "link": "https://spam.example/page",
                "title": "Spam",
                "snippet": "Excluded host.",
                "position": 2,
            },
            {
                "link": "https://elsewhere.example/page",
                "title": "Elsewhere",
                "snippet": "Not an included host.",
                "position": 3,
            },
        ],
        "pagination": {"current": 1, "next": 2, "has_next_page": False},
        "knowledge_graph": {"title": "ignored"},
    }
    result, captured = _run(
        monkeypatch,
        [payload],
        args=_args(
            freshness="week",
            include_domains=["docs.python.org", "*.python.org"],
            exclude_domains=["spam.example"],
            country="AT",
            language="de",
        ),
    )

    assert len(captured) == 1
    request, timeout = captured[0]
    parsed = urlsplit(request.full_url)
    assert (parsed.scheme, parsed.netloc, parsed.path) == ("https", "api.autom.dev", "/v1/google/search")
    assert request.get_method() == "GET"
    assert request.data is None
    assert request.headers["X-api-key"] == "autom-test-key"
    assert request.headers["Accept"] == "application/json"
    assert timeout == 17
    assert _params(request) == {
        "query": [
            "autom contract query site:docs.python.org OR site:python.org -site:spam.example"
        ],
        "gl": ["at"],
        "hl": ["de"],
        "tbs": ["qdr:w"],
    }

    assert result == {
        "provider": "autom",
        "query": "autom contract query",
        "results": [
            {
                "url": "https://docs.python.org/3/",
                "title": "Python docs",
                "snippet": "Official Python documentation.",
                "position": 1,
                "source": "Python",
            }
        ],
        "images": [],
        "metadata": {
            "engine": "google",
            "pages": 1,
            "locale_sent": {"country": "at", "language": "de"},
            "freshness": {
                "requested": "week",
                "applied": True,
                "provider": "autom",
                "native_value": "qdr:w",
            },
        },
    }
    assert "answer" not in result
    assert validate_adapter_result("autom", "search", result) is result


def test_autom_news_uses_google_news_and_reports_freshness_not_applied(monkeypatch):
    result, captured = _run(
        monkeypatch,
        [{"organic_results": _organic("https://news.example/a", date="1 day ago")}],
        args=_args(search_type="news", freshness="day"),
        config={"autom": {"engine": "bing"}},
    )

    request, _timeout = captured[0]
    assert urlsplit(request.full_url).path == "/v1/google/news"
    assert _params(request) == {"query": ["autom contract query"]}
    assert result["results"][0]["date"] == "1 day ago"
    assert result["metadata"]["engine"] == "google_news"
    assert result["metadata"]["freshness"] == {
        "requested": "day",
        "applied": False,
        "provider": "autom",
        "reason": "autom engine google_news has no recency filter",
    }


def test_autom_freshness_receipt_survives_the_engine(monkeypatch):
    # The engine keeps a provider's own freshness receipt when it matches the
    # request, so a Bing or news search never reports the filter as applied.
    assert providers.provider_supports_freshness("autom") is True
    result, _captured = _run(
        monkeypatch,
        [{"organic_results": []}],
        args=_args(freshness="year"),
        config={"autom": {"engine": "yahoo"}},
    )
    receipt = search._result_freshness("autom", "year", result)
    assert receipt["applied"] is False
    assert receipt["reason"] == "autom engine yahoo has no recency filter"


@pytest.mark.parametrize(
    ("engine", "path"),
    [
        ("brave", "/v1/brave/search"),
        ("duckduckgo", "/v1/duckduckgo/search"),
        ("yahoo", "/v1/yahoo/search"),
        (" Google ", "/v1/google/search"),
    ],
)
def test_autom_engine_selects_the_endpoint(monkeypatch, engine, path):
    result, captured = _run(
        monkeypatch,
        [{"organic_results": _organic("https://a.example/")}],
        args=_args(country="fr", language="fr", time_range="month"),
        config={"autom": {"engine": engine}},
    )
    request, _timeout = captured[0]
    assert urlsplit(request.full_url).path == path
    params = _params(request)
    assert params["gl"] == ["fr"]
    assert params["hl"] == ["fr"]
    assert ("tbs" in params) is (path == "/v1/google/search")
    assert result["metadata"]["freshness"]["applied"] is (path == "/v1/google/search")


def test_autom_bing_sends_cc_and_is_never_paginated(monkeypatch):
    first = {
        "organic_results": _organic("https://a.example/"),
        "pagination": {"current": 1, "next": 2, "has_next_page": True},
    }
    result, captured = _run(
        monkeypatch,
        [first],
        args=_args(country="gb", language="en", max_results=10),
        config={"autom": {"engine": "bing"}},
    )
    assert len(captured) == 1
    request, _timeout = captured[0]
    assert urlsplit(request.full_url).path == "/v1/bing/search"
    assert _params(request) == {"query": ["autom contract query"], "cc": ["gb"]}
    assert result["metadata"]["locale_sent"] == {"country": "gb"}
    assert result["metadata"]["pages"] == 1


def test_autom_paginates_google_until_the_count_and_dedupes(monkeypatch):
    first = {
        "organic_results": _organic("https://a.example/", "https://b.example/"),
        "pagination": {"current": 1, "next": 2, "has_next_page": True},
    }
    second = {
        "organic_results": _organic("https://b.example/", "https://c.example/", "https://d.example/"),
        "pagination": {"current": 2, "next": 3, "has_next_page": True},
    }
    result, captured = _run(monkeypatch, [first, second], args=_args(max_results=3))

    assert [_params(request).get("page") for request, _ in captured] == [None, ["2"]]
    assert [item["url"] for item in result["results"]] == [
        "https://a.example/",
        "https://b.example/",
        "https://c.example/",
    ]
    assert [item["position"] for item in result["results"]] == [1, 2, 3]
    assert result["metadata"]["pages"] == 2


def test_autom_pagination_is_bounded_and_respects_the_deadline(monkeypatch):
    spec, module = _provider_globals()

    def page(index):
        return {
            "organic_results": _organic(f"https://p{index}.example/"),
            "pagination": {"has_next_page": True},
        }

    result, captured = _run(monkeypatch, [page(i) for i in range(5)], args=_args(max_results=50))
    assert len(captured) == module["_MAX_PAGES"]
    assert result["metadata"]["pages"] == module["_MAX_PAGES"]

    monkeypatch.setitem(module, "deadline_passed", lambda: True)
    result, captured = _run(monkeypatch, [page(i) for i in range(5)], args=_args(max_results=50))
    assert len(captured) == 1


def test_autom_skips_unsafe_and_malformed_results(monkeypatch):
    payload = {
        "organic_results": [
            "not a mapping",
            {"link": "javascript:alert(1)"},
            {"link": "ftp://files.example/a"},
            {"link": "https://user:pass@creds.example/"},
            {"link": "https://localhost/"},
            {"link": "https://bad host.example/"},
            {"link": None},
            {"link": "https://ok.example/", "title": "\x00Ok\x1b", "snippet": 42},
        ]
    }
    result, _captured = _run(monkeypatch, [payload])
    assert result["results"] == [
        {"url": "https://ok.example/", "title": "Ok", "snippet": "", "position": 1}
    ]


def test_autom_refuses_redirects_to_keep_the_key_on_its_origin():
    _spec, module = _provider_globals()
    request = Request("https://api.autom.dev/v1/google/search?query=safe")

    redirected = module["_NoRedirectHandler"]().redirect_request(
        request, None, 302, "Found", {}, "https://attacker.example/collect"
    )

    assert redirected is None


@pytest.mark.parametrize(
    ("args", "config", "code"),
    [
        (_args(), {"autom": {"timeout": 0}}, "autom_timeout_invalid"),
        (_args(), {"autom": {"timeout": "slow"}}, "autom_timeout_invalid"),
        (_args(), {"autom": {"engine": "baidu"}}, "autom_engine_invalid"),
        (_args(query="   "), {}, "autom_query_invalid"),
        (_args(query="q" * 2_001), {}, "autom_query_invalid"),
        (_args(max_results="many"), {}, "autom_max_results_invalid"),
        (_args(include_domains=["not a domain"]), {}, "autom_domains_invalid"),
        (_args(exclude_domains=["x.example"] * 21), {}, "autom_domains_invalid"),
    ],
)
def test_autom_rejects_invalid_input_before_any_request(monkeypatch, args, config, code):
    spec, module = _provider_globals()

    def no_network(*_args):
        raise AssertionError("no request expected")

    monkeypatch.setitem(module, "_open_request", no_network)
    with pytest.raises(ProviderConfigError, match=code):
        spec.execute_search(None, "autom", args, "key", config, {})


def test_autom_requires_a_key():
    spec, _module = _provider_globals()
    with pytest.raises(ProviderConfigError, match="autom_api_key_required"):
        spec.execute_search(None, "autom", _args(), "  ", {}, {})


def test_autom_ignores_auto_and_malformed_locale_values(monkeypatch):
    _result, captured = _run(
        monkeypatch,
        [{"organic_results": []}],
        args=_args(country="auto", language="auto"),
        config={"autom": {"country": "Germany", "language": "en"}},
    )
    request, _timeout = captured[0]
    assert _params(request) == {"query": ["autom contract query"], "hl": ["en"]}


@pytest.mark.parametrize(
    ("status", "body", "message", "transient", "status_code", "out_of_credit"),
    [
        (401, b'{"error": "Invalid API key"}', "autom_http_401", False, 401, False),
        (401, b'{"error": "Rate limit exceeded, retry later"}', "autom_rate_limited", True, 429, False),
        (402, b'{"error": "Payment Required"}', "autom_http_402", False, 402, True),
        (400, b'{"error": "Bad Request"}', "autom_http_400", False, 400, False),
        (500, b"not json", "autom_http_500", True, 500, False),
    ],
)
def test_autom_classifies_http_errors_without_echoing_upstream_text(
    monkeypatch, status, body, message, transient, status_code, out_of_credit
):
    spec, module = _provider_globals()

    def fail(*_args):
        raise _http_error(status, body)

    monkeypatch.setitem(module, "_open_request", fail)
    with pytest.raises(ProviderRequestError) as exc_info:
        spec.execute_search(None, "autom", _args(), "key", {}, {})
    error = exc_info.value
    assert str(error) == message
    assert error.transient is transient
    assert error.status_code == status_code
    assert error.out_of_credit is out_of_credit


def test_autom_passes_retry_after_on_429(monkeypatch):
    spec, module = _provider_globals()
    headers = Message()
    headers["Retry-After"] = "2.5"

    def fail(*_args):
        raise _http_error(429, b"", headers)

    monkeypatch.setitem(module, "_open_request", fail)
    with pytest.raises(ProviderRequestError) as exc_info:
        spec.execute_search(None, "autom", _args(), "key", {}, {})
    assert exc_info.value.transient is True
    assert exc_info.value.retry_after == 2.5


def test_autom_network_failure_is_transient(monkeypatch):
    spec, module = _provider_globals()

    def fail(*_args):
        raise URLError("down")

    monkeypatch.setitem(module, "_open_request", fail)
    with pytest.raises(ProviderRequestError, match="autom_unavailable") as exc_info:
        spec.execute_search(None, "autom", _args(), "key", {}, {})
    assert exc_info.value.transient is True


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"x" * (2 * 1024 * 1024 + 1), "autom_response_too_large"),
        (b"\xff\xfe", "autom_invalid_response"),
        (b"[]", "autom_invalid_response"),
        (b"{}", "autom_invalid_response"),
        (b'{"organic_results": "wrong"}', "autom_invalid_response"),
        (b'{"error": "secret upstream detail"}', "autom_api_error"),
    ],
)
def test_autom_rejects_oversized_malformed_and_error_payloads(monkeypatch, raw, message):
    spec, module = _provider_globals()
    monkeypatch.setitem(module, "_open_request", lambda *_args: FakeResponse(raw=raw))
    with pytest.raises(ProviderRequestError) as exc_info:
        spec.execute_search(None, "autom", _args(), "key", {}, {})
    assert str(exc_info.value) == message
    assert "secret" not in str(exc_info.value)
