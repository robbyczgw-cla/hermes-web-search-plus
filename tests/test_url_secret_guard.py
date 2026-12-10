import pytest

from wsp_core.extract import extract_plus
from wsp_core.urls import url_carries_secret


@pytest.mark.parametrize("value", [
    "sk-proj-Abc123def456", "ghp_Abc123def456", "BSAAbc123def456",
    "tvly-Abc123def456", "fc-Abc123def456", "pplx-Abc123def456",
    "gsk_Abc123def456", "hf_Abc123def456", "xoxb-Abc123def456",
    "AKIA1234567890ABCDEF", "ASIA1234567890ABCDEF",
    "AIza" + "a" * 30, "sk_live_Abc123def456", "rk_live_Abc123def456",
    "eyJabc.eyJdef.signature", "%2573%256b-proj-Abc123def456",
])
def test_secret_prefixes(value):
    assert url_carries_secret("https://example.com/?key=" + value)


@pytest.mark.parametrize("url", [
    "https://example.com/sk-hynix-to-build-new-fab",
    "https://example.com/sk-telecom-news.html",
    "https://example.com/docs?key=public",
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
