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


def test_concurrent_search_shares_one_fill_with_independent_receipts(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, Event

    started = Event()
    release = Event()
    callers = Barrier(6, timeout=5)
    calls = []

    def fixture(query, **kwargs):
        calls.append(query)
        started.set()
        assert release.wait(5)
        return {"query": query, "provider": "brave", "results": [
            {"url": "https://example.org/", "title": "Source", "snippet": "Shared"}
        ]}

    monkeypatch.setattr(providers, "search_brave", fixture)
    monkeypatch.setenv("BRAVE_API_KEY", "brave-fixture-1234567")
    cfg = _deepcopy_default_config()
    cfg["v3"] = {"cache_dir": str(tmp_path), "state_path": str(tmp_path / "state.db")}
    request = replace(RequestV3.search("shared"), routing={"provider": "brave"})

    def run():
        callers.wait()
        return search.run_search_request_v3(request, config=cfg)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(run) for _ in range(6)]
        try:
            assert started.wait(5)
            only = replace(request, cache={"mode": "only"})
            assert search.run_search_request_v3(only, config=cfg).error.code == "wsp.cache.miss"
        finally:
            release.set()
        results = [future.result() for future in futures]
    assert calls == ["shared"]
    assert len({r.execution_id for r in results}) == 6
    assert sum(r.cache_status["disposition"] == "fresh_hit" for r in results) == 5
    assert sum(len(r.provider_attempts) for r in results) == 1
    assert all(r.results == results[0].results for r in results)


def test_pinned_docs_search_reconsiders_spares_and_respects_new_filter_and_endpoint(tmp_path, monkeypatch):
    calls = []

    def fixture(query, **kwargs):
        calls.append(query)
        return {"query": query, "provider": "brave", "results": [
            {"url": f"https://{host}/", "title": "Official", "snippet": "Official guide"}
            for host in ("python-helpers.com", "blog.python.org", "docs.python.org", "example.org")
        ]}

    monkeypatch.setattr(providers, "search_brave", fixture)
    monkeypatch.setenv("BRAVE_API_KEY", "brave-fixture-1234567")
    cfg = _deepcopy_default_config()
    cfg["v3"] = {"cache_dir": str(tmp_path), "state_path": str(tmp_path / "state.db")}

    def run():
        return search.run_search_request(
            query="Python asyncio TaskGroup official documentation", count=2,
            provider="brave", config=cfg,
        )

    assert run()["results"][0]["url"] == "https://docs.python.org/"
    assert run()["cached"]
    cfg["quality"]["blocked_domains"] = ["docs.python.org"]
    assert all("docs.python.org" not in row["url"] for row in run()["results"])
    cfg["brave"]["api_url"] = "https://fixture.example/search"
    assert not run()["cached"]
    assert len(calls) == 3


def test_project_documentation_beats_lookalikes_and_marketing_claims():
    for query, source in (
        ("React useEffect official docs", "react.dev/reference/react/useEffect"),
        ("Rust Vec official docs", "doc.rust-lang.org/std/vec/"),
        ("PostgreSQL 17 official manual", "www.postgresql.org/docs/17/"),
    ):
        project = query.split()[0].lower()
        urls = [f"https://{project}-tutorial.com/", f"https://{project}.org.example.com/",
                f"https://community.{project}.org/", f"https://{source}"]
        rows = [{"url": url, "title": "Official" if i < 3 else "Reference"}
                for i, url in enumerate(urls)]
        ranked, report = quality.rerank_results_for_intent(query, "docs", rows, window=2)
        assert ranked[0]["url"] == urls[-1]
        assert sorted(row["url"] for row in ranked) == sorted(urls)
        assert report["reranked"]
