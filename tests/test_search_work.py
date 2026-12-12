"""Behavior at the ranking, planner and cache boundaries."""

from dataclasses import replace

from wsp_core import diversity_v3, providers, quality, search
from wsp_core.config import _deepcopy_default_config
from wsp_core.contract_v3 import RequestV3


def test_duplicate_report_counts_all_pairs_but_names_the_first_source():
    rows = [{"snippet": "Café, eins zwei drei!"}] * 3 + [{"description": "short"}]
    report = diversity_v3.score_diversity(rows)
    assert report["components"]["content_diversity"] == 0.5
    assert report["duplicates"] == [
        {"kind": "content", "kept": 0, "dropped_candidate": index} for index in (1, 2)
    ]
    assert diversity_v3.score_diversity(rows, near_duplicate_threshold=0)["components"]["content_diversity"] == 0


def test_authority_rules_distinguish_host_labels_from_lookalikes():
    urls = ["docs.example.org", "notdocs.example.org", "www.reddit.com", "reddit.com.example.org"]
    signals = quality.build_authority_signals("docs", [{"url": f"https://{host}/a"} for host in urls])
    assert signals["canonical_domain_hits"] == ["docs.example.org"]
    assert signals["demoted_domain_hits"] == ["reddit.com"]
    assert signals["canonical_top_result"]


def test_planner_refreshes_after_key_change_and_respects_disabled_fallback(monkeypatch):
    cfg = _deepcopy_default_config()
    cfg["auto_routing"].update(order="custom", provider_priority=["exa", "brave", "serper", "exa"])
    monkeypatch.setenv("BRAVE_API_KEY", "brave-fixture-1234567")
    monkeypatch.setenv("SERPER_API_KEY", "serper-fixture-1234567")
    request = RequestV3.search("project docs")
    assert search._plan_search_v3(request, cfg).candidate_order == ("brave", "serper")
    monkeypatch.setenv("EXA_API_KEY", "exa-fixture-1234567")
    assert search._plan_search_v3(request, cfg).candidate_order == ("exa", "brave", "serper")
    strict = replace(request, routing={"provider": "auto", "allow_fallback": False})
    assert search._plan_search_v3(strict, cfg).candidate_order == ("exa",)


def test_cache_hit_preserves_sources_without_replaying_provider_attempts(tmp_path, monkeypatch):
    calls = []

    def fixture(query, **kwargs):
        calls.append(query)
        return {"query": query, "provider": "brave", "results": [
            {"url": "https://example.org/", "title": "Source", "snippet": f"Revision {len(calls)}"}
        ]}

    monkeypatch.setattr(providers, "search_brave", fixture)
    monkeypatch.setenv("BRAVE_API_KEY", "brave-fixture-1234567")
    config = _deepcopy_default_config()
    config["v3"] = {"cache_dir": str(tmp_path), "state_path": str(tmp_path / "state.db")}
    request = RequestV3.search("example")
    fresh = search.run_search_request_v3(request, config=config)
    cached = search.run_search_request_v3(request, config=config)
    assert calls == ["example"]
    assert cached.results == fresh.results
    assert cached.cache_status["disposition"] == "fresh_hit"
    assert cached.execution_id != fresh.execution_id
    assert cached.routing_receipt["cache_origin"]["execution_id"] == fresh.execution_id
    assert cached.provider_attempts == []
    bypass = replace(request, cache={"mode": "bypass"})
    live = search.run_search_request_v3(bypass, config=config)
    assert calls == ["example", "example"]
    assert live.cache_status["disposition"] == "bypassed"
    assert live.results[0]["snippet"]["text"] == "Revision 2"
    assert live.provider_attempts[0].provider == "brave"
