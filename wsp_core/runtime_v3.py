"""Normalize legacy provider-core payloads into the frozen ResponseV3 DTO."""

from __future__ import annotations

import hashlib
import unicodedata
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, List, Mapping
from urllib.parse import urlsplit

from .contract_v3 import (
    BUDGET_END_REASONS,
    UNANSWERED_END_REASONS,
    AttemptOutcome,
    Capability,
    CircuitState,
    DegradedReason,
    ErrorClass,
    ErrorV3,
    FallbackReason,
    ProviderAttemptV3,
    RequestV3,
    ResponseStatus,
    ResponseV3,
)
from .orchestrator_v3 import ProviderPlan
from .readiness import SETUP_ERROR_TYPES
from .result_redirects import COUNT_KEYS
from .urls import canonical_url


def _stable_id(prefix: str, *parts: object) -> str:
    raw = "\x1f".join(str(part) for part in parts)
    return f"{prefix}_{hashlib.sha256(raw.encode()).hexdigest()[:16]}"


def _valid_rfc3339(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return value


def _error(message: str, provider: str | None = None) -> ErrorV3:
    lowered = message.lower()
    if "self_hosted profile" in lowered:
        error_class = ErrorClass.CONFIG
        code = "wsp.config.self_hosted_profile_unavailable"
    elif "missing" in lowered and ("key" in lowered or "credential" in lowered):
        error_class = ErrorClass.CONFIG
        code = "wsp.config.missing_credentials"
    elif "timeout" in lowered or "timed out" in lowered:
        error_class = ErrorClass.TIMEOUT
        code = "wsp.provider.timeout"
    elif "rate" in lowered or "429" in lowered:
        error_class = ErrorClass.RATE_LIMIT
        code = "wsp.provider.rate_limit"
    elif "security" in lowered or "blocked" in lowered:
        error_class = ErrorClass.SECURITY
        code = "wsp.security.request_blocked"
    else:
        error_class = ErrorClass.TRANSIENT
        code = "wsp.provider.failed"
    return ErrorV3(
        error_class=error_class,
        code=code,
        message=message or "Provider execution failed",
        retryable=error_class
        in {ErrorClass.TIMEOUT, ErrorClass.RATE_LIMIT, ErrorClass.TRANSIENT},
        provider=provider,
    )


def _error_items(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    values: List[Dict[str, Any]] = []
    for candidate in (
        payload.get("provider_errors"),
        payload.get("fallback_errors"),
        (payload.get("routing") or {}).get("fallback_errors"),
    ):
        if isinstance(candidate, list):
            for item in candidate:
                if isinstance(item, dict) and item not in values:
                    values.append(dict(item))
    return values


def _attempts(
    request: RequestV3,
    plan: ProviderPlan,
    payload: Mapping[str, Any],
    selected: str | None,
    result_count: int,
) -> List[ProviderAttemptV3]:
    attempts: List[ProviderAttemptV3] = []
    for index, item in enumerate(_error_items(payload), 1):
        provider = str(
            item.get("provider")
            or (
                plan.candidate_order[min(index - 1, len(plan.candidate_order) - 1)]
                if plan.candidate_order
                else ""
            )
        )
        error = _error(str(item.get("error") or "Provider execution failed"), provider)
        attempts.append(
            ProviderAttemptV3(
                attempt_id=f"attempt-{index}",
                provider=provider,
                capability=request.capability,
                outcome=AttemptOutcome.FAILED,
                result_count=0,
                error=error,
                circuit_state_before=CircuitState.UNKNOWN,
                circuit_state_after=CircuitState.UNKNOWN,
            )
        )
    if selected and (result_count or not payload.get("error")):
        attempts.append(
            ProviderAttemptV3(
                attempt_id=f"attempt-{len(attempts) + 1}",
                provider=selected,
                capability=request.capability,
                outcome=AttemptOutcome.SUCCESS,
                result_count=result_count,
                circuit_state_before=CircuitState.UNKNOWN,
                circuit_state_after=CircuitState.CLOSED,
            )
        )
    return attempts


_SNIPPET_SEPARATOR = "\n\n"
_MAX_AGGREGATED_SNIPPET_CHARS = 600
_AUTHORITATIVE_SOURCE_TYPES = frozenset({"docs", "paper", "repo", "reference"})


def segment_canonical_text(text: str) -> List[Dict[str, Any]]:
    """Return contiguous NFC unicode-codepoint segments without rewriting text."""
    text = unicodedata.normalize("NFC", text)
    if not text:
        return []
    return [{"start": 0, "end": len(text), "text": text}]


def _projected_text(observation: Mapping[str, Any], source_field: str) -> Dict[str, Any] | None:
    value = observation.get(source_field)
    if not isinstance(value, str):
        return None
    value = unicodedata.normalize("NFC", value)
    return {
        "text": value,
        "text_sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
        "origin": "provider",
        "provenance": {
            "observation_id": observation["observation_id"],
            "source_field": source_field,
            "transformations": ["mechanical_segmentation"],
        },
        "segments": segment_canonical_text(value),
    }


def _observation_order(observation: Mapping[str, Any]) -> tuple[str, int, str]:
    """Stable ordering never depends on arrival order or random attempt IDs."""
    return (
        str(observation.get("provider") or ""),
        int(observation.get("provider_result_index") or 0),
        str(observation.get("observation_id") or ""),
    )


def _source_type(url: str, provider_hint: object = None) -> Dict[str, str]:
    """Return a transparent, deliberately heuristic source classification."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold()
    path = (parsed.path or "").casefold()
    if host in {"github.com", "gitlab.com", "bitbucket.org"}:
        return {"value": "repo", "method": "url_heuristic", "method_version": "1", "confidence": "high"}
    if host in {"arxiv.org", "doi.org", "semanticscholar.org", "pubmed.ncbi.nlm.nih.gov"} or path.endswith(".pdf"):
        return {"value": "paper", "method": "url_heuristic", "method_version": "1", "confidence": "high"}
    if host.startswith("docs.") or "/docs" in path or "/documentation" in path:
        return {"value": "docs", "method": "url_heuristic", "method_version": "1", "confidence": "high"}
    if host in {"wikipedia.org", "en.wikipedia.org", "developer.mozilla.org"}:
        return {"value": "reference", "method": "url_heuristic", "method_version": "1", "confidence": "high"}
    if any(token in host for token in ("reddit.", "stackoverflow.", "discourse.", "forum.", "community.")):
        return {"value": "forum", "method": "url_heuristic", "method_version": "1", "confidence": "high"}
    if host.startswith("news.") or "/news" in path:
        return {"value": "news", "method": "url_heuristic", "method_version": "1", "confidence": "medium"}
    if host.startswith("blog.") or "/blog" in path:
        return {"value": "blog", "method": "url_heuristic", "method_version": "1", "confidence": "medium"}

    hint = str(provider_hint or "").casefold().replace("_", "-")
    hint_map = {
        "official-docs": "docs", "docs": "docs", "documentation": "docs",
        "paper": "paper", "repository": "repo", "repo": "repo", "blog": "blog",
        "forum": "forum", "reference": "reference", "news": "news",
    }
    if hint in hint_map:
        return {
            "value": hint_map[hint],
            "method": "provider_hint_normalized",
            "method_version": "1",
            "confidence": "medium",
        }
    return {"value": "other", "method": "url_heuristic", "method_version": "1", "confidence": "low"}


def _aggregate_snippet(members: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    """Merge provider snippets mechanically, retaining all selected source links."""
    candidates = [
        observation for observation in members
        if isinstance(observation.get("snippet"), str) and observation["snippet"]
    ]
    if not candidates:
        return None

    def normalized(observation: Mapping[str, Any]) -> str:
        return " ".join(str(observation["snippet"]).casefold().split())

    # Prefer containing fragments over shorter duplicates, then restore source
    # order for display. Both phases use only stable observation evidence.
    retained: List[Dict[str, Any]] = []
    retained_normalized: List[str] = []
    for candidate in sorted(candidates, key=lambda item: (-len(normalized(item)), _observation_order(item))):
        candidate_normalized = normalized(candidate)
        if any(
            candidate_normalized in existing or existing in candidate_normalized
            for existing in retained_normalized
        ):
            continue
        retained.append(candidate)
        retained_normalized.append(candidate_normalized)
    retained.sort(key=_observation_order)

    fragments: List[Dict[str, Any]] = []
    used_chars = 0
    for observation in retained:
        remaining = _MAX_AGGREGATED_SNIPPET_CHARS - used_chars - (
            len(_SNIPPET_SEPARATOR) if fragments else 0
        )
        if remaining <= 0:
            break
        source_text = str(observation["snippet"])
        text = source_text
        transformations = ["mechanical_segmentation"]
        if len(text) > remaining:
            text = text[:remaining]
            transformations.append("deterministic_truncation")
        fragments.append(
            {
                "observation_id": observation["observation_id"],
                "source_field": "snippet",
                "text": text,
                "transformations": transformations,
            }
        )
        used_chars += len(text) + (len(_SNIPPET_SEPARATOR) if len(fragments) > 1 else 0)
        if len(text) < len(source_text):
            break
    if not fragments:
        return None
    text = _SNIPPET_SEPARATOR.join(fragment["text"] for fragment in fragments)
    return {
        "text": text,
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "origin": "engine",
        "provenance": {"aggregation": "concat", "separator": _SNIPPET_SEPARATOR, "fragments": fragments},
        "segments": segment_canonical_text(text),
    }


def _fetch_priority(engine_rank: int, members: List[Dict[str, Any]], source_type: Mapping[str, Any]) -> Dict[str, Any]:
    consensus = len({str(member.get("provider")) for member in members}) >= 2
    authoritative = source_type.get("value") in _AUTHORITATIVE_SOURCE_TYPES
    reason_codes = [
        "cluster_consensus" if consensus else "cluster_single_observation",
        "rank_top_3" if engine_rank <= 3 else "rank_beyond_top_3",
        "source_type_authoritative" if authoritative else "source_type_general",
    ]
    score = (2 if consensus else 0) + (1 if engine_rank <= 3 else 0) + (1 if authoritative else 0)
    return {"tier": "high" if score >= 3 else "medium" if score >= 1 else "low", "reason_codes": reason_codes}


def _observation(
    item: Mapping[str, Any],
    *,
    provider: str,
    endpoint_id: str,
    attempt_id: str,
    index: int,
    capability: Capability,
) -> Dict[str, Any] | None:
    observed_url = str(item.get("url") or "")
    if not observed_url:
        return None
    kind = "search_result" if capability is Capability.SEARCH else "extracted_document"
    snippet = (
        unicodedata.normalize("NFC", str(item.get("snippet") or ""))
        if capability is Capability.SEARCH
        else None
    )
    text = None
    if capability is Capability.EXTRACT and not item.get("error"):
        text = unicodedata.normalize(
            "NFC", str(item.get("content") or item.get("raw_content") or "")
        )
    score = item.get("score")
    provider_score = None
    if isinstance(score, (int, float)) and not isinstance(score, bool):
        provider_score = {"value": float(score), "semantics": "unknown"}
    raw_date = (
        item.get("published_at")
        or item.get("published_date")
        or item.get("date")
        or item.get("publish_date")
        or item.get("publishedDate")
        or item.get("page_age")
        or item.get("age")
    )
    published_at = None
    if isinstance(raw_date, str):
        published_at = {"raw": raw_date, "normalized": _valid_rfc3339(raw_date)}
    return {
        "observation_id": _stable_id("obs", attempt_id, index),
        "provider_attempt_id": attempt_id,
        "provider_result_index": index,
        "provider": provider,
        "endpoint_id": endpoint_id,
        "kind": kind,
        "url": {"observed": observed_url, "canonical": canonical_url(observed_url)},
        "title": (
            unicodedata.normalize("NFC", str(item.get("title")))
            if item.get("title") is not None
            else None
        ),
        "snippet": snippet,
        "text": text,
        "provider_rank": index + 1,
        "provider_score": provider_score,
        "published_at": published_at,
        "provider_fields": {},
        "source_type": _source_type(observed_url, item.get("source_type")),
    }


def observations_from_legacy(
    payload: Mapping[str, Any],
    provider: str,
    capability: Capability,
    attempt_id: str,
) -> List[Dict[str, Any]]:
    endpoint_id = f"{provider}:{capability.value}"
    observations = []
    for index, item in enumerate(payload.get("results") or []):
        observation = _observation(
            item,
            provider=provider,
            endpoint_id=endpoint_id,
            attempt_id=attempt_id,
            index=index,
            capability=capability,
        )
        if observation is not None:
            observations.append(observation)
    return observations


def project_results_from_observations(
    observations: List[Dict[str, Any]],
    selected_items: List[Mapping[str, Any]] | None = None,
) -> List[Dict[str, Any]]:
    """Project selected source clusters without deleting non-selected observations."""
    representatives = []
    if selected_items is None:
        representatives = [
            (observation, [observation])
            for observation in sorted(observations, key=_observation_order)
        ]
    else:
        clusters: Dict[str, List[Dict[str, Any]]] = {}
        for observation in observations:
            clusters.setdefault(observation["url"]["canonical"], []).append(observation)
        emitted = set()
        for item in selected_items:
            canonical = canonical_url(str(item.get("url") or ""))
            members = sorted(clusters.get(canonical) or [], key=_observation_order)
            if not members or canonical in emitted:
                continue
            observed = str(item.get("url") or "")
            representative = next(
                (
                    observation
                    for observation in members
                    if observation["url"]["observed"] == observed
                ),
                members[0],
            )
            representatives.append((representative, members))
            emitted.add(canonical)

    return _results_from_representatives(representatives)


def project_extract_results_from_observations(
    observations: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Project extract observations one result each, in the order given.

    Extraction answers requested URLs, not distinct pages: ``/page?ref=1`` and
    ``/page?ref=2`` share a canonical form but are two requests, and an empty
    canonical form says nothing about identity. Source-cluster dedup is a
    search concern, so nothing is merged or dropped here; the caller passes the
    observations in requested-URL order and each keeps its rank.
    """
    return _results_from_representatives(
        [(observation, [observation]) for observation in observations],
        unique_clusters=True,
    )


def _results_from_representatives(
    representatives: List[tuple],
    *,
    unique_clusters: bool = False,
) -> List[Dict[str, Any]]:
    results = []
    seen_clusters: set = set()
    for rank, (observation, members) in enumerate(representatives, 1):
        observation_id = observation["observation_id"]
        cluster_id = _stable_id("cluster", observation["url"]["canonical"])
        if unique_clusters and cluster_id in seen_clusters:
            # Distinct requests with one canonical form keep distinct clusters.
            cluster_id = _stable_id(
                "cluster", observation["url"]["canonical"], observation_id
            )
        seen_clusters.add(cluster_id)
        source_type = dict(
            observation.get("source_type")
            or _source_type(observation["url"]["canonical"])
        )
        snippet = (
            _aggregate_snippet(members)
            if len(members) > 1
            else _projected_text(observation, "snippet")
        )
        results.append(
            {
                "result_id": _stable_id("result", observation_id),
                "kind": observation["kind"],
                "engine_rank": rank,
                "representative_observation_id": observation_id,
                "observation_ids": [member["observation_id"] for member in members],
                "dedup_cluster_id": cluster_id,
                "url": dict(observation["url"]),
                "title": _projected_text(observation, "title"),
                "snippet": snippet,
                "text": _projected_text(observation, "text"),
                "source_type": source_type,
                "fetch_priority": _fetch_priority(rank, members, source_type),
            }
        )
    return results


def _source_diversity(observations: List[Dict[str, Any]], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    providers = {item["provider"] for item in observations}
    hosts = {
        urlsplit(item["url"]["canonical"]).hostname
        for item in observations
        if urlsplit(item["url"]["canonical"]).hostname
    }
    clusters = {item["dedup_cluster_id"] for item in results}
    return {
        "method": "component_count",
        "method_version": "1",
        "method_degraded": False,
        "provider_count": len(providers),
        "host_count": len(hosts),
        "source_family_count": len(providers),
        "unique_cluster_count": len(clusters),
    }


def _research_evidence(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Carry only bounded child text, never raw observations or duplicate passages.

    extract_plus has already applied the operator's inline/context limits. The
    warning details are an additive extension point in the frozen v3 schema.
    """
    sources = []
    for summary in payload.get("source_summaries") or []:
        if not isinstance(summary, dict):
            continue
        source = {key: summary[key] for key in ("url", "title", "provider") if summary.get(key)}
        if summary.get("error"):
            source["error"] = str(summary["error"])[:240]
        else:
            # An explicitly empty bounded content field must not fall back to
            # an unbounded raw_content field.
            source["content"] = str(summary.get("content", summary.get("raw_content")) or "")
            if not source["content"]:
                source["error"] = "Extraction returned no source text."
            full_text = summary.get("full_text")
            if isinstance(full_text, dict):
                source["full_text"] = {
                    key: full_text[key] for key in
                    ("truncated", "original_chars", "store_key", "sha256") if key in full_text
                }
        sources.append(source)
    details = {
        "sources": sources,
        "pages_count": sum(1 for source in sources if source.get("content") and not source.get("error")),
        "failed_count": sum(1 for source in sources if source.get("error")),
        "truncated": any((source.get("full_text") or {}).get("truncated") for source in sources),
        "content_trust": "untrusted_source_text",
    }
    extraction_error = (payload.get("routing") or {}).get("extraction_error")
    if extraction_error:
        details["extraction_error"] = str(extraction_error)[:240]
    return details


def response_from_legacy(
    request: RequestV3,
    plan: ProviderPlan,
    payload: Dict[str, Any],
) -> ResponseV3:
    """Build a contract-valid ResponseV3 without modifying the legacy payload."""
    request_id = request.request_id or plan.execution_id
    routing = payload.get("routing") or {}
    aggregate_research = payload.get("provider") == "research"
    selected = (
        None
        if aggregate_research
        else routing.get("provider") or payload.get("provider") or plan.selected_provider
    )
    raw_items = [item for item in (payload.get("results") or []) if item.get("url")]
    observation_items = [
        item
        for item in (payload.get("_v3_raw_results") or raw_items)
        if isinstance(item, Mapping) and item.get("url")
    ]
    authoritative_attempts = payload.get("_v3_provider_attempts")
    provider_attempts = (
        list(authoritative_attempts)
        if isinstance(authoritative_attempts, (list, tuple))
        else _attempts(request, plan, payload, selected, len(raw_items))
    )
    # A partial attempt (batch stopped by a provider-wide error) served pages too.
    successful_attempts = [
        attempt
        for attempt in provider_attempts
        if attempt.outcome in {AttemptOutcome.SUCCESS, AttemptOutcome.PARTIAL}
    ]
    # Prefer the selected provider's attempt: per-URL extract fallback can
    # leave later successful attempts that contributed nothing.
    successful_attempt = next(
        (attempt for attempt in reversed(successful_attempts) if attempt.provider == selected),
        successful_attempts[-1] if successful_attempts else None,
    )
    # Per-URL extract fallback can merge items from several providers; each
    # item is then tied to its own provider's successful attempt.
    multi_source_extract = request.capability is Capability.EXTRACT and len(
        {attempt.provider for attempt in successful_attempts}
        & {str(item.get("provider")) for item in raw_items if not item.get("error")}
    ) > 1
    # Extract keeps each observation's slot in the item list: the legacy
    # payload is already one item per requested URL in requested order.
    slots: List[tuple] = []
    if (aggregate_research or multi_source_extract) and authoritative_attempts:
        observations = []
        for attempt in provider_attempts:
            if attempt not in successful_attempts:
                continue
            # Failed or preflight-refused URLs have no serving provider;
            # anchor their slots to the selected attempt instead of dropping them.
            provider_slots = [
                (slot, item)
                for slot, item in enumerate(observation_items)
                if str(item.get("provider") or "") == attempt.provider
                or (
                    multi_source_extract
                    and not item.get("provider")
                    and item.get("error")
                    and attempt is successful_attempt
                )
            ]
            if provider_slots:
                made = observations_from_legacy(
                    {**payload, "results": [item for _slot, item in provider_slots]},
                    attempt.provider,
                    request.capability,
                    attempt.attempt_id,
                )
                observations.extend(made)
                # Every item with a URL yields exactly one observation.
                slots.extend(
                    (slot, observation)
                    for (slot, _item), observation in zip(provider_slots, made)
                )
    else:
        observations = (
            observations_from_legacy(
                {**payload, "results": observation_items},
                str(selected),
                request.capability,
                successful_attempt.attempt_id,
            )
            if selected and successful_attempt
            else []
        )
        slots = list(enumerate(observations))
    if request.capability is Capability.EXTRACT:
        results = project_extract_results_from_observations(
            [observation for _slot, observation in sorted(slots, key=lambda pair: pair[0])]
        )
    else:
        results = project_results_from_observations(observations, raw_items)
    failed_items = [item for item in raw_items if item.get("error")]
    top_error = payload.get("error")
    warnings: List[Dict[str, Any]] = []
    error = None
    if top_error and not results:
        status = ResponseStatus.FAILED
        error = next(
            (
                attempt.error
                for attempt in provider_attempts
                if attempt.provider == selected and attempt.error is not None
            ),
            None,
        ) or next(
            (
                attempt.error
                for attempt in reversed(provider_attempts)
                if attempt.error is not None
            ),
            None,
        ) or _error(str(top_error), str(selected) if selected else None)
        if payload.get("error_type") in SETUP_ERROR_TYPES:
            # A setup failure, not a provider failure: the engine's own readiness
            # text (what is missing or misconfigured, and the command that fixes
            # it) instead of the error of the fallback filler ("Missing API key
            # for serper", which named a provider the user never chose).
            details: Dict[str, Any] = {"error_type": payload["error_type"]}
            for key in ("how_to_fix", "env_vars", "readiness", "explicit_only_providers"):
                if payload.get(key) is not None:
                    details[key] = deepcopy(payload[key])
            if error is not None and error.error_class is ErrorClass.CONFIG:
                # Keep the attempt's class and code (part of the contract). Only
                # an explicit request's attempt is the user's provider; under
                # auto routing its provider and details describe the fallback
                # filler (serper: "SERPER_API_KEY"), which the user never chose.
                explicit = payload["error_type"] == "requested_provider_not_configured"
                error = replace(error, message=str(top_error), retryable=False,
                                provider=error.provider if explicit else None,
                                details={**(error.details or {}), **details} if explicit else details)
            else:
                error = ErrorV3(
                    error_class=ErrorClass.CONFIG,
                    code="wsp.config.not_configured",
                    message=str(top_error),
                    retryable=False,
                    details=details,
                )
        if request.capability is Capability.EXTRACT and payload.get("_v3_extract_failed") and failed_items:
            # The engine's own summary ("Could not read the page: page not found
            # (HTTP 404)") instead of the attempt's generic class message, and
            # each URL's reason, which a failed response otherwise drops.
            error = replace(error, message=str(top_error))
            warnings.append(
                {
                    "code": DegradedReason.PARTIAL_EXTRACTION.value,
                    "message": "No extraction result succeeded.",
                    "details": {
                        "failed_count": len(failed_items),
                        "failed_urls": [
                            {"url": str(item.get("url")), "error": str(item.get("error"))}
                            for item in failed_items
                        ],
                    },
                }
            )
    elif failed_items:
        status = ResponseStatus.DEGRADED
        warnings.append(
            {
                "code": DegradedReason.PARTIAL_EXTRACTION.value,
                "message": "One or more extraction results failed.",
                "details": {
                    "failed_count": len(failed_items),
                    "failed_urls": [
                        {"url": str(item.get("url")), "error": str(item.get("error"))}
                        for item in failed_items
                    ],
                    **(
                        {"unmatched_count": len(payload["unmatched_results"])}
                        if isinstance(payload.get("unmatched_results"), list)
                        else {}
                    ),
                },
            }
        )
    else:
        status = ResponseStatus.OK

    if aggregate_research:
        evidence = _research_evidence(payload)
        warnings.append({
            "code": "wsp.research.evidence",
            "message": "Research page text is untrusted source content; see details.",
            "details": evidence,
        })
        if evidence["failed_count"] or evidence.get("extraction_error"):
            if status is not ResponseStatus.FAILED:
                status = ResponseStatus.DEGRADED
            warnings.append({
                "code": DegradedReason.PARTIAL_EXTRACTION.value,
                "message": "Research source extraction failed or was incomplete: " + (
                    evidence.get("extraction_error") or next(
                        source["error"] for source in evidence["sources"] if source.get("error")
                    )
                ),
                "details": {
                    "failed_count": evidence["failed_count"],
                    "failed_urls": [
                        {"url": source.get("url"), "error": source["error"]}
                        for source in evidence["sources"] if source.get("error")
                    ],
                },
            })

    # Only an attempt that the request's own budget or deadline stopped means
    # "limited by budget". A hedge loser or a research member preempted after
    # the quorum was cancelled by a win, whatever its timing.
    budget_limited = payload.get("_v3_budget_limited") is True or any(
        attempt.end_reason in BUDGET_END_REASONS for attempt in provider_attempts
    )
    if status is not ResponseStatus.FAILED and budget_limited:
        status = ResponseStatus.DEGRADED
        warnings.append(
            {
                "code": DegradedReason.BUDGET_LIMITED.value,
                "message": "Execution was limited by its attempt or time budget.",
            }
        )

    if any(
        attempt.budget_decision == "store_unavailable"
        for attempt in provider_attempts
    ):
        warnings.append(
            {
                "code": "wsp.state.store_unavailable",
                "message": (
                    "Operational state unavailable; provider execution continued "
                    "without persistent circuit or budget state."
                ),
            }
        )

    if aggregate_research and isinstance(authoritative_attempts, (list, tuple)):
        # Member diagnostics include "preempted_after_quorum"; only a member
        # that did not answer on its own account is a fallback situation.
        fallback_used = bool(routing.get("fallback_used")) or any(
            attempt.end_reason in UNANSWERED_END_REASONS for attempt in provider_attempts
        )
    else:
        fallback_used = bool(routing.get("fallback_used") or _error_items(payload))
    reported_reason = routing.get("fallback_reason")
    fallback_reason = (
        reported_reason
        if fallback_used and reported_reason in {reason.value for reason in FallbackReason}
        else FallbackReason.SELECTED_FAILED.value
        if fallback_used
        else FallbackReason.NONE.value
    )
    if request.cache.get("mode") == "bypass":
        cache_status = {"disposition": "bypassed"}
    else:
        cache_status = {"disposition": "miss"}

    clusters = [
        {
            "dedup_cluster_id": result["dedup_cluster_id"],
            "observation_ids": list(result["observation_ids"]),
            "representative_observation_id": result["representative_observation_id"],
        }
        for result in results
    ]
    policy_actions = [
        {
            "action": "selected_as_representative",
            "observation_id": result["representative_observation_id"],
            "reason": "dedup_representative",
        }
        for result in results
    ]
    selected_observation_ids = {
        observation_id
        for result in results
        for observation_id in result["observation_ids"]
    }
    spam_domains = set(
        ((payload.get("metadata") or {}).get("spam_filtered") or {}).get("domains")
        or []
    )
    for observation in observations:
        if observation["observation_id"] in selected_observation_ids:
            continue
        host = urlsplit(observation["url"]["canonical"]).hostname or ""
        if host in spam_domains:
            policy_actions.append(
                {
                    "action": "excluded",
                    "observation_id": observation["observation_id"],
                    "reason": "spam_domain",
                }
            )
    freshness = (payload.get("metadata") or {}).get("freshness")
    redirect_counts = {key: (payload.get("metadata") or {}).get(key, 0) for key in COUNT_KEYS}
    if redirect_counts["redirects_wrapped"]:
        warnings.append({
            "code": "wsp.search.redirects",
            "message": "Google source redirects were resolved or dropped.",
            "details": redirect_counts,
        })
    invalid_urls = (payload.get("metadata") or {}).get("invalid_urls_dropped", 0)
    if invalid_urls:
        warnings.append({
            "code": "wsp.search.invalid_urls",
            "message": "Corrupt source URLs were dropped.",
            "details": {"invalid_urls_dropped": invalid_urls},
        })
    if isinstance(freshness, dict):
        warnings.append(
            {
                "code": "wsp.freshness.applied",
                "message": "Provider recency application receipt (see details for applied status).",
                "details": {"freshness": deepcopy(freshness)},
            }
        )
    return ResponseV3(
        request_id=request_id,
        execution_id=plan.execution_id,
        capability=request.capability,
        status=status,
        results=results,
        observations=observations,
        policy_actions=policy_actions,
        source_diversity=_source_diversity(observations, results),
        provider_attempts=provider_attempts,
        routing_receipt={
            "policy_id": "classic",
            "policy_revision": str(routing.get("routing_policy") or "v2.9.1"),
            "mode": plan.mode,
            "candidate_order": list(plan.candidate_order),
            "selected_provider": selected if results else None,
            "fallback_reason": fallback_reason,
        },
        cache_status=cache_status,
        limits_applied={"max_results": request.options.get("max_results")}
        if request.capability is Capability.SEARCH
        else {},
        dedup_clusters=clusters,
        warnings=warnings,
        error=error,
    )
