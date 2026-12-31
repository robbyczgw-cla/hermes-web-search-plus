from __future__ import annotations

import json
from http.client import HTTPSConnection
from io import BytesIO
from traceback import format_exception
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from wsp_core import provider_registry, search
from wsp_sdk import ProviderConfigError, ProviderRequestError

_KEY = "fake+serpapi&key"
_QUERY = "An example & café"


@pytest.fixture
def adapter():
    return provider_registry.PROVIDER_SPECS["serpapi"].execute_search


@pytest.fixture
def mock_http(monkeypatch):
    def configure(payload=None, *, status=200, raw=None, unavailable=False, extra=b""):
        requests = []
        body = raw if raw is not None else json.dumps(payload).encode()
        location = b"Location: https://example.com/redirect\r\n" if status == 302 else b""

        class FakeSocket:
            def __init__(self, host):
                self.host = host

            def sendall(self, wire):
                method, path, _version = wire.split(b"\r\n", 1)[0].decode().split()
                requests.append((self.host, method, path))
                if unavailable:
                    raise OSError(f"Failed to send https://{self.host}{path}")

            def makefile(self, *_args):
                headers = f"HTTP/1.1 {status} Mock\r\nContent-Length: {len(body)}\r\n".encode()
                return BytesIO(headers + location + extra + b"\r\n" + body)

            def close(self):
                pass

        def connect(connection):
            connection.sock = FakeSocket(connection.host)

        monkeypatch.setattr(HTTPSConnection, "connect", connect)
        return requests

    return configure


def _call(adapter, *, key=_KEY, **overrides):
    args = SimpleNamespace(**{
        "query": _QUERY,
        "max_results": 2,
        "include_domains": None,
        "exclude_domains": None,
        **overrides,
    })
    return adapter(None, "serpapi", args, key, {}, {})


def test_explicit_search_returns_only_sources_and_reports_unsupported_filters(monkeypatch, mock_http):
    monkeypatch.setenv("SERPAPI_API_KEY", _KEY)
    requests = mock_http({
        "answer_box": {"answer": "not a source"},
        "organic_results": [
            {"title": "Missing link"},
            {"link": "javascript:alert(1)", "title": "Invalid link"},
            {"link": "https://example.com/a", "title": "First", "snippet": "A source.", "date": "2026-12-01"},
            {"link": "https://example.org/b", "title": "Second", "snippet": "Another source."},
            {"link": "https://example.net/c", "title": "Third"},
        ],
    })

    result = search.run_search_request(
        query=_QUERY, provider="serpapi", count=2, freshness="week", search_type="news",
        country="at", language="de", no_cache=True,
    )

    [(host, method, path)] = requests
    parsed = urlsplit(path)
    assert (host, method, parsed.path) == ("serpapi.com", "GET", "/search.json")
    assert parse_qs(parsed.query) == {"engine": ["google_light"], "q": [_QUERY], "api_key": [_KEY]}
    assert result["provider"] == "serpapi"
    assert [(row["url"], row["title"], row["snippet"]) for row in result["results"]] == [
        ("https://example.com/a", "First", "A source."),
        ("https://example.org/b", "Second", "Another source."),
    ]
    assert result["results"][0]["date"] == "2026-12-01"
    assert not result.get("answer")
    assert result["metadata"]["freshness"]["applied"] is False
    assert result["metadata"]["search_type"]["applied"] is False
    assert "locale" not in result["metadata"]


def test_serpapi_stays_out_of_default_auto_routing(monkeypatch, mock_http):
    monkeypatch.setenv("SERPAPI_API_KEY", _KEY)
    requests = mock_http({"organic_results": []})

    result = search.run_search_request(query=_QUERY, provider="auto", no_cache=True)

    assert not requests
    assert result.get("provider") != "serpapi"


@pytest.mark.parametrize("payload", [
    {"organic_results": []},
    {
        "error": "Google hasn't returned any results for this query.",
        "search_information": {"organic_results_state": "Fully empty"},
    },
])
def test_empty_search_returns_no_sources(mock_http, adapter, payload):
    mock_http(payload)

    assert _call(adapter)["results"] == []


@pytest.mark.parametrize("status,transient", [(302, False), (401, False), (429, True), (503, True)])
def test_http_failures_are_opaque_and_not_redirected(mock_http, adapter, caplog, capsys, status, transient):
    requests = mock_http({"error": f"Upstream echoed {_KEY}"}, status=status)

    with pytest.raises(ProviderRequestError, match=rf"^serpapi_http_{status}$") as caught:
        _call(adapter)

    assert caught.value.status_code == status
    assert caught.value.transient is transient
    assert len(requests) == 1
    captured = capsys.readouterr()
    assert _KEY not in captured.out + captured.err + caplog.text


@pytest.mark.parametrize("header,expected", [(b"7", 7.0), (b"soon", None), (b"-1", None)])
def test_rate_limit_reports_a_valid_retry_after(mock_http, adapter, header, expected):
    mock_http({"error": "Too many requests"}, status=429, extra=b"Retry-After: " + header + b"\r\n")

    with pytest.raises(ProviderRequestError) as caught:
        _call(adapter)

    assert caught.value.retry_after == expected
    assert caught.value.__context__ is None


def test_quota_exhaustion_is_classified_separately_from_rate_limit(mock_http, adapter):
    mock_http({"error": "Your account has run out of searches."}, status=429)

    with pytest.raises(ProviderRequestError, match=r"^serpapi_http_429$") as caught:
        _call(adapter)

    assert caught.value.out_of_credit is True
    assert caught.value.transient is False


def test_search_error_in_success_response_is_opaque(mock_http, adapter):
    mock_http({"error": f"Upstream echoed {_KEY}"})

    with pytest.raises(ProviderRequestError, match=r"^serpapi_search_failed$"):
        _call(adapter)


def test_transport_failure_does_not_chain_request_url(mock_http, adapter):
    mock_http(unavailable=True)

    with pytest.raises(ProviderRequestError, match=r"^serpapi_unavailable$") as caught:
        _call(adapter)

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert "api_key=" not in "".join(format_exception(caught.value))


def test_invalid_response_does_not_chain_upstream_body(mock_http, adapter):
    mock_http(raw=f'{{"error": "Upstream echoed {_KEY}'.encode())

    with pytest.raises(ProviderRequestError, match=r"^serpapi_invalid_response$") as caught:
        _call(adapter)

    assert caught.value.__context__ is None


def test_unencodable_key_does_not_chain_encoding_error(mock_http, adapter):
    requests = mock_http({"organic_results": []})

    with pytest.raises(ProviderConfigError, match=r"^serpapi_request_encoding_invalid$") as caught:
        _call(adapter, key=_KEY + "\udcff")

    assert caught.value.__context__ is None
    assert not requests


def test_response_size_is_bounded(mock_http, adapter):
    mock_http(raw=b" " * (2 * 1024 * 1024) + b"{}")

    with pytest.raises(ProviderRequestError, match=r"^serpapi_response_too_large$"):
        _call(adapter)


@pytest.mark.parametrize("field", ["include_domains", "exclude_domains"])
def test_domain_filters_do_not_send_unrestricted_search(mock_http, adapter, field):
    requests = mock_http({"organic_results": []})

    with pytest.raises(ProviderConfigError, match=r"^serpapi_does_not_support_domain_filters$"):
        _call(adapter, **{field: ["example.com"]})

    assert not requests
