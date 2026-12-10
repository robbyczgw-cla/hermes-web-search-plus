import pytest

from wsp_core.extract import extract_plus
from wsp_core.urls import url_carries_secret


@pytest.mark.parametrize("value", [
    "sk-proj-Abc123def456", "ghp_Abc123def456", "BSAAbc123def456",
    "tvly-Abc123def456", "fc-Abc123def456", "fc-a1b2c3d4e5f67890abcd",
    "fc-bayern-munich-transfer", "pplx-Abc123def456",
    "gsk_Abc123def456", "hf_Abc123def456", "xoxb-Abc123def456",
    "AKIA1234567890ABCDEF", "ASIA1234567890ABCDEF",
    "AIza" + "a" * 30, "sk_live_Abc123def456", "rk_live_Abc123def456",
    "eyJabc.eyJdef.signature", "%2573%256b-proj-Abc123def456",
])
def test_secret_prefixes(value):
    assert url_carries_secret("https://example.com/?key=" + value)


def test_real_firecrawl_key_in_path_is_blocked():
    assert url_carries_secret("https://example.com/fc-a1b2c3d4e5f67890abcd")


@pytest.mark.parametrize("url", [
    "https://example.com/sk-hynix-to-build-new-fab",
    "https://example.com/sk-telecom-news.html",
    "https://example.com/docs?key=public",
    "https://datatracker.ietf.org/doc/html/rfc-9110-http-semantics",
    "https://example.com/ABSA_1234567890",
    "https://example.com/news/fc-bayern-munich-transfer",
])
def test_public_urls(url):
    assert not url_carries_secret(url)


def test_userinfo_and_held_secret():
    assert url_carries_secret("https://user:password@example.com/")
    assert url_carries_secret("https://example.com/?q=custom%2Dsecret", ["custom-secret"])


def test_extract_refuses_before_execution(monkeypatch):
    monkeypatch.setattr("wsp_core.extract.execute_v3_request", lambda *a, **k: pytest.fail("executed"))
    secret = "custom-secret-value"
    result = extract_plus(["https://example.com/?key=" + secret], config={"brave": {"api_key": secret}})
    assert result["error"].startswith("Extraction URL blocked")
    assert secret not in str(result)


def test_donsetch_bin_is_not_treated_as_secret(monkeypatch):
    from wsp_core.extract import _guard_extract_secrets

    monkeypatch.setenv("DONSETCH_BIN", "/usr/local/bin/donsetch")
    _guard_extract_secrets(
        [
            "https://example.com/docs/donsetch",
            "https://example.com/usr/local/bin/donsetch",
        ],
        {},
    )
    monkeypatch.setenv("DONSETCH_BIN", "donsetch")
    _guard_extract_secrets(["https://example.com/docs/donsetch"], {})
