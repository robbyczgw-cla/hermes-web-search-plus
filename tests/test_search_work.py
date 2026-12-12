"""Regression checks for repeated work in search results and routing."""

from unittest.mock import patch

from wsp_core import diversity_v3, quality, routing


def test_duplicate_analysis_tokenizes_once_and_counts_all_pairs():
    rows = [{"snippet": "Café, eins zwei drei!"}] * 3 + [{"description": "short"}]
    with patch.object(diversity_v3, "_word_trigrams", wraps=diversity_v3._word_trigrams) as tokenize:
        report = diversity_v3.score_diversity(rows)
    assert tokenize.call_count == len(rows)
    assert report["components"]["content_diversity"] == 0.5
    assert report["duplicates"] == [
        {"kind": "content", "kept": 0, "dropped_candidate": index} for index in (1, 2)
    ]
    assert diversity_v3.score_diversity(rows, near_duplicate_threshold=0)["components"]["content_diversity"] == 0


def test_authority_checks_parse_each_domain_once():
    rows = [{"url": "https://docs.example.org/a"}, {"url": "https://www.reddit.com/b"}]
    with patch.object(quality, "_result_domain", wraps=quality._result_domain) as parse:
        signals = quality.build_authority_signals("docs", rows)
    assert parse.call_count == len(rows)
    assert signals["canonical_domain_hits"] == ["docs.example.org"]


def test_routing_checks_once_and_rechecks_after_key_change():
    ready = {"serper", "brave"}
    config = {"auto_routing": {"order": "custom", "provider_priority": ["exa", "brave", "serper", "exa"]}}
    with patch.object(routing, "provider_configured", side_effect=lambda name, config: name in ready) as check:
        assert routing.route_query("docs", config)["candidate_order"] == ["brave", "serper"]
        assert [call.args[0] for call in check.call_args_list].count("exa") == 1
        ready.add("exa")
        assert routing.route_query("docs", config)["candidate_order"] == ["exa", "brave", "serper"]
