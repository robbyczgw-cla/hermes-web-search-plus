"""Configuration and credential helpers for Web Search Plus."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .credentials import file_credentials_allowed, get_secret
from .env_loader import clean_env_value as _shared_clean_env_value, is_truthy
from .errors_v3 import MissingProviderKeyError, ProviderConfigError
from .provider_registry import (
    DEFAULT_AUTO_ALLOW,
    DEFAULT_PROVIDER_PRIORITY,
    PRE_5_DEFAULT_PROVIDER_PRIORITY,
    EXTRACT_PROVIDER_IDS,
    KEYLESS_EXTRACT_PROVIDER_IDS,
    KEYLESS_PROVIDER_IDS,
    PROVIDER_SPECS,
    keyless_public_env_var,
    preset_env_vars,
)


class SelfHostedProfileError(ProviderConfigError):
    """Raised when the self-hosted profile has no usable automatic provider."""

    error_type = "self_hosted_profile_unavailable"


PARALLEL_SEARCH_MODES = ("turbo", "fast", "basic", "advanced")


def normalize_parallel_search_mode(value: Any) -> Optional[str]:
    """Return a Parallel Search API mode. Empty/None keeps the caller default.

    Web Search Plus defaults to ``fast``. Operators can still set turbo, basic,
    or advanced for slower/deeper Parallel calls.
    """
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text not in PARALLEL_SEARCH_MODES:
        raise ValueError(
            "parallel.mode must be one of turbo, fast, basic, advanced"
        )
    return text


SUPPORTED_PROFILES = frozenset({"standard", "self_hosted"})
SELF_HOSTED_SEARCH_PROVIDER_IDS = ("searxng", *KEYLESS_PROVIDER_IDS)
SELF_HOSTED_EXTRACT_PROVIDER_IDS = tuple(KEYLESS_EXTRACT_PROVIDER_IDS)


def _clean_env_value(value: str) -> Optional[str]:
    return _shared_clean_env_value(value)


# The host directory (Hermes plugin dir) that ships wsp_core/. Defaults that
# used to hang off this module's own location now hang off the host dir.
HOST_DIR = Path(__file__).parent.parent


DEFAULT_CONFIG = {
    "version": 1,
    "profile": "standard",
    "default_provider": None,
    "defaults": {
        "provider": "serper",
        "max_results": 5,
        # Global locale defaults for providers with country/language request
        # parameters (serper, brave, you, serpbase, querit, firecrawl,
        # searxng). country: ISO 3166-1 alpha-2 (e.g. "at"); language:
        # ISO 639-1 code, or "auto" for conservative query language
        # detection (no language is sent when it is unsure). Unset values
        # fall back to us/en. Explicit provider sections in config.json
        # (e.g. serper.country) still win — see search_locale.resolve_locale
        # for the full precedence.
        "locale": {
            "country": None,
            "language": None,
        },
    },
    "auto_routing": {
        "enabled": True,
        # "measured": first provider by query type (docs/ROUTING.md).
        # "custom": provider_priority as the user ordered it, for every query.
        "order": "measured",
        "fallback_provider": "serper",
        # Low-trust / experimental providers can stay configured for explicit use
        # without being selected automatically.
        "provider_priority": list(DEFAULT_PROVIDER_PRIORITY),
        "extract_provider_priority": list(EXTRACT_PROVIDER_IDS),
        "disabled_providers": [],
        "auto_allow": dict(DEFAULT_AUTO_ALLOW),
        "confidence_threshold": 0.3,  # Accepted for compatibility; no effect since 5.0
    },
    "routing": {
        # Always Classic. "shadow" is still accepted in config.json and treated
        # as "classic" so older files do not quarantine.
        "policy_mode": "classic",
    },
    "budget_preflight": {
        # Disabled and unbounded by default: existing requests keep their
        # exact routing and execution behaviour until an operator opts in.
        "enabled": False,
        "max_provider_calls_per_request": None,
        "max_daily_provider_calls": None,
        "max_timeout_seconds": None,
        "max_context_chars": None,
        "on_exceed": "degrade",
    },
    "quality": {
        # Diversity diagnostics are always safe to calculate.  Reordering
        # research results is separately opt-in so the default remains an
        # exact behavioural match for existing result ordering.
        "diversity": {
            "rerank": False,
            "near_duplicate_threshold": 0.6,
        },
        # Return from Research fan-out only after independently contributing
        # providers have filled a small, diverse result head. The target is
        # capped so large result requests do not become latency deadlines.
        "research_quorum": {
            "enabled": True,
            "min_contributing_providers": 2,
            "result_target_cap": 5,
            "min_unique_domains": 3,
        },
    },
    "web": {
        # Maximum cleaned characters returned inline per extracted result before
        # truncate-and-store keeps the full text on disk for page-on-demand.
        "extract_char_limit": 15000,
    },
    "extract": {
        # Target URLs supplied to extract_plus are blocked when they resolve to
        # private/internal networks. Operators can opt in for trusted intranet use.
        "allow_private_urls": False,
    },
    "bounded_context": {
        # Operator ceiling; callers may request less but never more.
        "max_urls": 10,
        # Native-v3 per-call default remains 60k codepoints; hard max is 200k.
        "max_context_chars": 60000,
        "full_text_ttl_seconds": 604800,
        "full_text_max_bytes": 268435456,
    },
    "jev": {
        "enabled": False,
        "search_type": False,
        "extract_quality": False,
        "language_fill": False,
        "min_confidence": 0.85,
        "search_type_min_confidence": 0.95,
        "timeout_s": 8.0,
    },
    # Note: provider country/language keys are intentionally absent from the
    # built-in defaults so search_locale.resolve_locale can treat a present
    # key as an explicit user override from config.json.
    "serper": {
        "type": "search",
        "resolve_redirects": False,
        # Webpage scraper endpoint; operator-overridable for compatible
        # self-hosted/proxy services (firecrawl scrape_url pattern).
        "scrape_url": "https://scrape.serper.dev"
    },
    "brave": {
        "safesearch": "moderate",
        # Search endpoint; operator-overridable for compatible
        # self-hosted/proxy services (firecrawl api_url pattern).
        "api_url": "https://api.search.brave.com/res/v1/web/search",
    },
    "tavily": {
        "depth": "basic",
        "topic": "general",
        # Search endpoint; operator-overridable like ``extract_url``.
        "search_url": "https://api.tavily.com/search"
    },
    "querit": {
        "base_url": "https://api.querit.ai",
        "base_path": "/v1/search",
        "timeout": 10
    },
    "linkup": {
        "api_url": "https://api.linkup.so/v1/search",
        "depth": "standard",
        "output_type": "searchResults",
        "timeout": 30
    },
    "exa": {
        "type": "neural",
        "depth": "normal",
        "verbosity": "standard",
        # Base URL for the search endpoints (``/search`` and
        # ``/findSimilar`` are appended); operator-overridable.
        "base_url": "https://api.exa.ai"
    },
    "parallel": {
        "api_url": "https://api.parallel.ai/v1/search",
        "extract_url": "https://api.parallel.ai/v1/extract",
        "timeout": 45,
        "extract_timeout": 60,
        "client_model": None,
        "mode": "fast",
        "max_chars_total": 120000,
        "max_chars_per_result": 60000
    },
    "firecrawl": {
        "api_url": "https://api.firecrawl.dev/v2/search",
        "timeout": 30000,
        "sources": ["web"],
        "ignore_invalid_urls": False
    },
    "you": {
        "safesearch": "moderate"
    },
    "serpbase": {
        "api_url": "https://api.serpbase.dev/google/search",
        "device": "mobile",
        "page": 1,
        "timeout": 30,
    },
    "searxng": {
        # ``base_url`` is the canonical v3.1 name. ``instance_url`` remains
        # supported for existing configs and environments.
        "base_url": None,
        "instance_url": None,  # Required - user must set their own instance
        "safesearch": 0,  # 0=off, 1=moderate, 2=strict
        "engines": None,  # Optional list of engines to use
    },
    "keenable": {
        "search_url": "https://api.keenable.ai/v1/search",
        "fetch_url": "https://api.keenable.ai/v1/fetch",
        "timeout": 30,
        "allow_public": False
    }
}


def _deepcopy_default_config() -> Dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_CONFIG))


_ROUTING_PROVIDER_NAMES = set(PROVIDER_SPECS)
# ``set-order`` and the Desktop "Provider order" field read these as "routing by query type".
ORDER_AUTO_WORDS = frozenset({"auto", "automatic", "measured"})
REMOVED_PROVIDER_IDS = frozenset({"perplexity", "kilo-perplexity", "kilo_perplexity"})


def _is_removed_provider_id(provider: str) -> bool:
    return str(provider).strip().lower() in REMOVED_PROVIDER_IDS


def _normalize_routing_provider_config(provider: str) -> str:
    normalized = (provider or "").strip().lower()
    if normalized not in _ROUTING_PROVIDER_NAMES:
        raise ValueError(f"unknown routing provider: {provider}")
    return normalized


def _normalize_routing_provider_list_config(value: Any) -> List[str]:
    if isinstance(value, str):
        raw_values = [item.strip() for item in value.split(",")]
    elif isinstance(value, list):
        raw_values = [str(item).strip() for item in value]
    else:
        raise ValueError("provider list must be a string or list")
    providers = []
    seen = set()
    removed_only = bool(raw_values)
    for raw in raw_values:
        if not raw:
            continue
        if _is_removed_provider_id(raw):
            continue
        removed_only = False
        provider = _normalize_routing_provider_config(raw)
        if provider in seen:
            continue
        seen.add(provider)
        providers.append(provider)
    if not providers:
        if removed_only:
            return []
        raise ValueError("provider list cannot be empty")
    return providers


def _replace_pre_5_default_priority(providers: List[str]) -> List[str]:
    """The current default order for a provider_priority written by a 4.x setup."""
    legacy = list(PRE_5_DEFAULT_PROVIDER_PRIORITY)
    if providers[: len(legacy)] != legacy:
        return providers
    current = list(DEFAULT_CONFIG["auto_routing"].get("provider_priority", []))
    return current + [provider for provider in providers[len(legacy):] if provider not in current]


def _append_missing_default_providers(providers: List[str]) -> List[str]:
    """Preserve user ordering while adding newly introduced default providers.

    Existing config.json files often pin provider_priority from an older plugin
    version. Without this migration, newly added explicit/guarded providers can
    be valid but invisible to fallback/auto-allow configuration until users
    manually reset config.
    """
    seen = set(providers)
    merged = list(providers)
    for provider in DEFAULT_CONFIG["auto_routing"].get("provider_priority", []):
        if provider not in seen:
            seen.add(provider)
            merged.append(provider)
    return merged


def _normalize_extract_provider_list_config(value: Any) -> List[str]:
    if isinstance(value, str):
        raw_values = [item.strip() for item in value.split(",")]
    elif isinstance(value, list):
        raw_values = [str(item).strip() for item in value]
    else:
        raise ValueError("extract provider list must be a string or list")
    providers = []
    seen = set()
    removed_only = bool(raw_values)
    extract_providers = set(EXTRACT_PROVIDER_IDS)
    for raw in raw_values:
        if not raw:
            continue
        if _is_removed_provider_id(raw):
            continue
        removed_only = False
        provider = _normalize_routing_provider_config(raw)
        if provider not in extract_providers:
            raise ValueError(f"provider does not support extraction: {provider}")
        if provider in seen:
            continue
        seen.add(provider)
        providers.append(provider)
    if not providers:
        if removed_only:
            return []
        raise ValueError("extract provider list cannot be empty")
    return providers


def _append_missing_extract_providers(providers: List[str]) -> List[str]:
    seen = set(providers)
    return list(providers) + [provider for provider in EXTRACT_PROVIDER_IDS if provider not in seen]


def is_self_hosted_profile(config: Dict[str, Any]) -> bool:
    """Return whether a runtime config selects the no-paid-key profile."""
    return config.get("profile", "standard") == "self_hosted"


def apply_profile_effects(config: Dict[str, Any]) -> Dict[str, Any]:
    """Derive profile-owned routing settings without persisting duplicate config.

    The selected profile is the only durable setting.  Its effective automatic
    routing policy is reconstructed whenever the config is loaded so later
    default-priority changes do not leave stale copied profile settings behind.
    Explicit provider calls do not use this automatic-routing gate.
    """
    profile = config.get("profile", "standard")
    if profile not in SUPPORTED_PROFILES:
        raise ValueError("profile must be standard or self_hosted")
    config["profile"] = profile
    if profile != "self_hosted":
        return config

    auto = config.get("auto_routing")
    if auto is None:
        # Direct in-process callers may supply only ``profile``. Persisted
        # configs are merged with defaults before this point, but this keeps
        # the one-switch profile usable on the public helper surface too.
        auto = json.loads(json.dumps(DEFAULT_CONFIG["auto_routing"]))
        config["auto_routing"] = auto
    if not isinstance(auto, dict):
        raise ValueError("auto_routing must be an object")
    auto["provider_priority"] = list(SELF_HOSTED_SEARCH_PROVIDER_IDS)
    auto["fallback_provider"] = "keenable"
    auto["extract_provider_priority"] = list(SELF_HOSTED_EXTRACT_PROVIDER_IDS)
    auto["auto_allow"] = {
        provider: provider in SELF_HOSTED_SEARCH_PROVIDER_IDS
        for provider, spec in PROVIDER_SPECS.items()
        if spec.supports_search
    }
    return config


def self_hosted_profile_error(config: Dict[str, Any]) -> Optional[SelfHostedProfileError]:
    """Return a typed readiness error when self-hosted AUTO has no provider.

    Readiness decides: the profile is unavailable only when no SearXNG URL is
    set anywhere this host reads one and Keenable cannot run. A URL that is
    set but blocked or ignored is not this error; the setup guidance names it.
    URL reachability belongs to request execution.
    """
    if not is_self_hosted_profile(config):
        return None
    from .readiness import Readiness, evaluate_provider

    if (
        evaluate_provider("searxng", config).state is not Readiness.NOT_CONFIGURED
        or provider_configured("keenable", config)
    ):
        return None
    return SelfHostedProfileError(
        "self_hosted profile requires searxng.base_url or an enabled Keenable keyless/public endpoint"
    )


def _validate_runtime_config(config: Dict[str, Any]) -> Dict[str, Any]:
    auto = config.get("auto_routing", {})
    if not isinstance(auto, dict):
        raise ValueError("auto_routing must be an object")
    # One reading of the routing switch, here: the engine tests `is False`, so
    # 0 or "false" kept auto routing on while the MCP status showed it off.
    enabled = auto.get("enabled", True)
    if not isinstance(enabled, bool):
        word = str(enabled).strip().lower()
        if word not in {"0", "1", "false", "true", "off", "on", "no", "yes"}:
            raise ValueError("auto_routing.enabled must be true or false")
        auto["enabled"] = word in {"1", "true", "on", "yes"}
    if config.get("default_provider"):
        if _is_removed_provider_id(config["default_provider"]):
            config["default_provider"] = DEFAULT_CONFIG["default_provider"]
        else:
            config["default_provider"] = _normalize_routing_provider_config(str(config["default_provider"]))
    if auto.get("fallback_provider"):
        if _is_removed_provider_id(auto["fallback_provider"]):
            auto["fallback_provider"] = DEFAULT_CONFIG["auto_routing"]["fallback_provider"]
        else:
            auto["fallback_provider"] = _normalize_routing_provider_config(str(auto["fallback_provider"]))
    order_mode = str(auto.get("order") or "measured").strip().lower()
    auto["order"] = order_mode if order_mode in {"measured", "custom"} else "measured"
    if auto.get("provider_priority"):
        priority = _normalize_routing_provider_list_config(auto["provider_priority"])
        if auto["order"] != "custom":
            priority = _replace_pre_5_default_priority(priority)
        if not priority:
            priority = list(DEFAULT_CONFIG["auto_routing"]["provider_priority"])
        auto["provider_priority"] = _append_missing_default_providers(priority) if auto.get("enabled", True) is not False else priority
    if auto.get("extract_provider_priority"):
        extract_priority = _normalize_extract_provider_list_config(auto["extract_provider_priority"])
        auto["extract_provider_priority"] = _append_missing_extract_providers(extract_priority or list(EXTRACT_PROVIDER_IDS))
    else:
        auto["extract_provider_priority"] = list(EXTRACT_PROVIDER_IDS)
    if "disabled_providers" in auto:
        disabled = auto.get("disabled_providers") or []
        if disabled:
            auto["disabled_providers"] = _normalize_routing_provider_list_config(disabled)
        else:
            auto["disabled_providers"] = []
    if "auto_allow" in auto:
        raw_allow = auto.get("auto_allow") or {}
        if not isinstance(raw_allow, dict):
            raise ValueError("auto_allow must be an object mapping provider names to booleans")
        normalized_allow = dict(DEFAULT_CONFIG["auto_routing"].get("auto_allow", {}))
        for raw_provider, allowed in raw_allow.items():
            if _is_removed_provider_id(raw_provider):
                continue
            provider = _normalize_routing_provider_config(str(raw_provider))
            normalized_allow[provider] = bool(allowed)
            # Allowed for automatic search means it joins the order: auto
            # routing only tries provider_priority, so the flag alone left an
            # explicit-only provider (donsetch) out. It goes last.
            priority = auto.get("provider_priority")
            if (normalized_allow[provider] and priority and provider not in priority and auto.get("enabled", True) is not False
                    and PROVIDER_SPECS[provider].supports_search):
                priority.append(provider)
        auto["auto_allow"] = normalized_allow
    else:
        auto["auto_allow"] = dict(DEFAULT_CONFIG["auto_routing"].get("auto_allow", {}))
    if "confidence_threshold" in auto:
        threshold = float(auto["confidence_threshold"])
        if threshold < 0.0 or threshold > 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0")
        auto["confidence_threshold"] = threshold
    if config.get("default_provider") and config["default_provider"] in set(auto.get("disabled_providers", [])):
        raise ValueError("default_provider cannot be disabled")
    routing = config.get("routing", dict(DEFAULT_CONFIG["routing"]))
    if not isinstance(routing, dict):
        raise ValueError("routing must be an object")
    policy_mode = routing.get("policy_mode", "classic")
    if policy_mode not in {"classic", "shadow"}:
        raise ValueError("routing.policy_mode must be classic or shadow")
    # Retired in 5.0. Accept the old value and run Classic.
    routing["policy_mode"] = "classic"
    parallel = config.get("parallel")
    if parallel is None:
        parallel = dict(DEFAULT_CONFIG["parallel"])
        config["parallel"] = parallel
    if not isinstance(parallel, dict):
        raise ValueError("parallel must be an object")
    parallel["mode"] = normalize_parallel_search_mode(parallel.get("mode", "fast")) or "fast"
    serpbase = config.setdefault("serpbase", dict(DEFAULT_CONFIG["serpbase"]))
    if not isinstance(serpbase, dict):
        raise ValueError("serpbase must be an object")
    if serpbase.get("device", "mobile") not in ("mobile", "desktop"):
        raise ValueError("serpbase.device must be mobile or desktop")
    budget_preflight = config.get(
        "budget_preflight", dict(DEFAULT_CONFIG["budget_preflight"])
    )
    if not isinstance(budget_preflight, dict):
        raise ValueError("budget_preflight must be an object")
    if not isinstance(budget_preflight.get("enabled"), bool):
        raise ValueError("budget_preflight.enabled must be a boolean")
    for name in (
        "max_provider_calls_per_request",
        "max_daily_provider_calls",
        "max_timeout_seconds",
        "max_context_chars",
    ):
        value = budget_preflight.get(name)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1
        ):
            raise ValueError(
                f"budget_preflight.{name} must be a positive integer or null"
            )
    if budget_preflight.get("max_context_chars") not in (None,) and (
        budget_preflight["max_context_chars"] < 1000
        or budget_preflight["max_context_chars"] > 200000
    ):
        raise ValueError(
            "budget_preflight.max_context_chars must be between 1000 and 200000"
        )
    if budget_preflight.get("on_exceed") not in {"degrade", "abort"}:
        raise ValueError("budget_preflight.on_exceed must be degrade or abort")
    quality = config.get("quality", dict(DEFAULT_CONFIG["quality"]))
    if not isinstance(quality, dict):
        raise ValueError("quality must be an object")
    diversity = quality.get("diversity", {})
    if not isinstance(diversity, dict):
        raise ValueError("quality.diversity must be an object")
    default_diversity = DEFAULT_CONFIG["quality"]["diversity"]
    diversity = {**default_diversity, **diversity}
    if not isinstance(diversity["rerank"], bool):
        raise ValueError("quality.diversity.rerank must be a boolean")
    threshold = diversity["near_duplicate_threshold"]
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError("quality.diversity.near_duplicate_threshold must be a number")
    threshold = float(threshold)
    if threshold < 0.0 or threshold > 1.0:
        raise ValueError(
            "quality.diversity.near_duplicate_threshold must be between 0.0 and 1.0"
        )
    diversity["near_duplicate_threshold"] = threshold
    quality["diversity"] = diversity
    research_quorum = quality.get("research_quorum", {})
    if not isinstance(research_quorum, dict):
        raise ValueError("quality.research_quorum must be an object")
    default_research_quorum = DEFAULT_CONFIG["quality"]["research_quorum"]
    research_quorum = {**default_research_quorum, **research_quorum}
    if not isinstance(research_quorum["enabled"], bool):
        raise ValueError("quality.research_quorum.enabled must be a boolean")
    quorum_bounds = {
        "min_contributing_providers": (2, 50),
        "result_target_cap": (1, 50),
        "min_unique_domains": (1, 50),
    }
    for name, (minimum, maximum) in quorum_bounds.items():
        value = research_quorum[name]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(
                f"quality.research_quorum.{name} must be an integer between {minimum} and {maximum}"
            )
    quality["research_quorum"] = research_quorum
    bounded = config.get(
        "bounded_context", dict(DEFAULT_CONFIG["bounded_context"])
    )
    if not isinstance(bounded, dict):
        raise ValueError("bounded_context must be an object")
    integer_bounds = {
        "max_urls": (1, 50),
        "max_context_chars": (1000, 200000),
        "full_text_ttl_seconds": (0, None),
        "full_text_max_bytes": (0, None),
    }
    for name, (minimum, maximum) in integer_bounds.items():
        value = bounded.get(name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"bounded_context.{name} must be an integer")
        if value < minimum or (maximum is not None and value > maximum):
            upper = f" and {maximum}" if maximum is not None else ""
            raise ValueError(
                f"bounded_context.{name} must be between {minimum}{upper}"
            )
    cache_root = bounded.get("cache_root")
    if cache_root is not None and (
        not isinstance(cache_root, str) or not cache_root.strip()
    ):
        raise ValueError("bounded_context.cache_root must be a non-empty string")
    jev = config.get("jev", DEFAULT_CONFIG["jev"])
    if not isinstance(jev, dict):
        raise ValueError("jev must be an object")
    # Neither a key nor a key file in config.json is read (keys come from the
    # host or the environment); say so once instead of running Jev without one.
    if str(jev.get("api_key") or "").strip() or str(jev.get("api_key_file") or "").strip():
        _warn_ignored_file_key("jev")
    for flag in ("enabled", "search_type", "extract_quality", "language_fill"):
        if not isinstance(jev.get(flag, False), bool):
            raise ValueError(f"jev.{flag} must be a boolean")
    for name, default in (("min_confidence", 0.85), ("search_type_min_confidence", 0.95)):
        value = jev.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"jev.{name} must be a number")
        if not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"jev.{name} must be between 0.0 and 1.0")
    timeout = jev.get("timeout_s", 8.0)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or float(timeout) < 1.0:
        raise ValueError("jev.timeout_s must be a number >= 1")
    key_file = jev.get("api_key_file")
    if key_file is not None and (not isinstance(key_file, str) or not key_file.strip()):
        raise ValueError("jev.api_key_file must be a non-empty string")
    config["jev"] = {
        "enabled": bool(jev.get("enabled", False)),
        "search_type": bool(jev.get("search_type", False)),
        "extract_quality": bool(jev.get("extract_quality", False)),
        "language_fill": bool(jev.get("language_fill", False)),
        "min_confidence": float(jev.get("min_confidence", 0.85)),
        "search_type_min_confidence": float(jev.get("search_type_min_confidence", 0.95)),
        "timeout_s": float(jev.get("timeout_s", 8.0)),
        **({"api_key_file": key_file.strip()} if isinstance(key_file, str) and key_file.strip() else {}),
    }
    config["auto_routing"] = auto
    config["routing"] = routing
    config["budget_preflight"] = budget_preflight
    config["quality"] = quality
    config["bounded_context"] = bounded
    return apply_profile_effects(config)


def _unique_timestamped_path(path: Path, marker: str) -> Path:
    base = path.with_name(path.name + f".{marker}-{int(time.time())}")
    candidate = base
    suffix = 2
    while candidate.exists():
        candidate = base.with_name(base.name + f"-{suffix}")
        suffix += 1
    return candidate


def _quarantine_runtime_config(config_path: Path, reason: str) -> None:
    broken = _unique_timestamped_path(config_path, "broken")
    try:
        config_path.rename(broken)
        print(json.dumps({
            "warning": f"Invalid config moved to {broken}: {reason}",
            "using": "default configuration",
        }), file=sys.stderr)
    except OSError as exc:
        print(json.dumps({
            "warning": f"Invalid config could not be moved: {exc}; reason: {reason}",
            "using": "default configuration",
        }), file=sys.stderr)


_DESKTOP_SETTING_KEYS = ("country", "language", "max_results", "auto_routing", "provider_order", "searxng_url", "donsetch_bin")


def _coerce_yamlish_scalar(raw: str) -> Any:
    """Match PyYAML for the scalars Desktop can write, plus the usual hand edits.

    Quoted text stays a string. Unquoted null/~ and the YAML 1.1 booleans
    match ``yaml.safe_load`` so the fallback cannot apply a different value.
    """
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1]
    if text in {"", "~"} or text.lower() == "null":
        return None
    lowered = text.lower()
    if lowered in {"true", "yes", "on"}:
        return True
    if lowered in {"false", "no", "off"}:
        return False
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


def _yamlish_key_rest(lines: List[str], key: str) -> Optional[str]:
    """Inline text after ``key:``. ``None`` if the key is absent.

    An empty string means the value is a nested block. A non-empty string is
    the same-line value, including a flow map.
    """
    escaped = re.escape(key)
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(rf"^(\s*){escaped}\s*:\s*(.*)$", line)
        if not match:
            continue
        rest = match.group(2).strip()
        if rest.startswith("#"):
            rest = ""
        return rest
    return None


def _yamlish_flow_map(raw: str) -> Optional[Dict[str, Any]]:
    """Parse one flat ``{key: scalar, ...}`` map. Nested values refuse the map."""
    text = raw.strip()
    if "#" in text:
        head, _, _comment = text.partition("#")
        if head.strip().endswith("}"):
            text = head.strip()
    if len(text) < 2 or text[0] != "{" or text[-1] != "}":
        return None
    inner = text[1:-1].strip()
    if not inner:
        return {}
    parts: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    for char in inner:
        if quote:
            buf.append(char)
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            buf.append(char)
            continue
        if char in "{}[]":
            return None
        if char == ",":
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(char)
    if quote is not None:
        return None
    parts.append("".join(buf))
    parsed: Dict[str, Any] = {}
    for part in parts:
        piece = part.strip()
        if not piece:
            continue
        if ":" not in piece:
            return None
        key, rest = piece.split(":", 1)
        key = key.strip()
        rest = rest.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", key) or rest[:1] in "[{":
            return None
        parsed[key] = _coerce_yamlish_scalar(rest)
    return parsed


def _yamlish_child_lines(lines: List[str], key: str) -> Optional[List[str]]:
    """Return the indented block under ``key``, using the setup-helper walk.

    Same shape as ``_yamlish_nested_list_item``: one indent level is peeled
    off so a later search still sees relative structure. Inline and flow
    values are not blocks. Lists elsewhere in the file are left untouched.
    """
    escaped = re.escape(key)
    for idx, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(rf"^(\s*){escaped}\s*:\s*(.*)$", line)
        if not match:
            continue
        rest = match.group(2).strip()
        if rest.startswith("#"):
            rest = ""
        if rest:
            continue
        parent_indent = len(match.group(1))
        block: List[str] = []
        for child in lines[idx + 1:]:
            if not child.strip() or child.lstrip().startswith("#"):
                block.append("")
                continue
            indent = len(child) - len(child.lstrip(" "))
            if indent <= parent_indent:
                break
            block.append(child[parent_indent + 1:] if len(child) > parent_indent else child)
        return block
    return None


def _yamlish_scalar_map(lines: List[str]) -> Dict[str, Any]:
    """Read one level of scalar keys. Nested and list values are skipped."""
    parsed: Dict[str, Any] = {}
    base: Optional[int] = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if "\t" in line[:indent]:
            return {}
        if base is None:
            base = indent
        if indent != base:
            continue
        body = line.strip()
        if body.startswith("-") or ":" not in body:
            continue
        key, rest = body.split(":", 1)
        key = key.strip()
        rest = rest.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            continue
        if rest == "" or rest[0] in "[{":
            continue
        comment = re.search(r"\s+#", rest)
        if comment and rest[0] not in {'"', "'"}:
            rest = rest[:comment.start()].strip()
        parsed[key] = _coerce_yamlish_scalar(rest)
    return parsed


def _yamlish_block_mapping(text: str) -> Optional[Dict[str, Any]]:
    """Stdlib fallback for the Desktop settings block when PyYAML is absent.

    A real Hermes ``config.yaml`` contains lists. This does not parse the
    whole file. It walks ``plugins.entries.web-search-plus.settings`` and
    returns only that scalar map, wrapped so the caller can use one path.
    A one-line ``settings: {key: scalar}`` map is accepted. Nested flow
    values are refused. Hermes Desktop itself writes block style.
    """
    lines = text.splitlines()
    plugins = _yamlish_child_lines(lines, "plugins")
    entries = _yamlish_child_lines(plugins or [], "entries")
    plugin = _yamlish_child_lines(entries or [], "web-search-plus")
    if plugin is None:
        return {}
    inline = _yamlish_key_rest(plugin, "settings")
    if inline is None:
        return {}
    if inline:
        settings_map = _yamlish_flow_map(inline) or {}
    else:
        settings = _yamlish_child_lines(plugin, "settings")
        settings_map = _yamlish_scalar_map(settings or [])
    return {
        "plugins": {
            "entries": {
                "web-search-plus": {
                    "settings": settings_map,
                }
            }
        }
    }


def _read_yaml_mapping(text: str) -> Optional[Dict[str, Any]]:
    try:
        import yaml
    except ImportError:
        return _yamlish_block_mapping(text)
    try:
        data = yaml.safe_load(text)
    except Exception:
        return None
    if data is None:
        return {}
    return data if isinstance(data, dict) else None


def _desktop_settings(config_path: Path) -> Dict[str, Any]:
    """Read the flat Desktop settings block for this plugin config, or {}.

    Only ``<home>/plugins/config.json`` consults ``<home>/config.yaml``. A
    config path outside that layout, including sterile tests, is ignored.
    Secret and undeclared keys never leave this allowlist.
    """
    try:
        if config_path.name != "config.json" or config_path.parent.name != "plugins":
            return {}
        yaml_path = config_path.parent.parent / "config.yaml"
        if not yaml_path.is_file():
            return {}
        data = _read_yaml_mapping(yaml_path.read_text(encoding="utf-8-sig", errors="replace"))
        if not isinstance(data, dict):
            return {}
        plugins = data.get("plugins")
        entries = plugins.get("entries") if isinstance(plugins, dict) else None
        plugin = entries.get("web-search-plus") if isinstance(entries, dict) else None
        settings = plugin.get("settings") if isinstance(plugin, dict) else None
        if not isinstance(settings, dict):
            return {}
        return {key: settings[key] for key in _DESKTOP_SETTING_KEYS if key in settings}
    except Exception:
        return {}


def _present_desktop_text(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _desktop_provider_order(raw: str) -> List[str]:
    """The list ``setup.py config set-order`` would store for this text, or [].

    set-order exits on a name it does not know. A config loader must not, so
    names that are not providers (including removed ones) are dropped and the
    rest keep their order. Missing default providers are appended, as for
    every stored order.
    """
    names = [part for part in raw.split(",") if part.strip().lower() in _ROUTING_PROVIDER_NAMES]
    if not names:
        return []
    return _append_missing_default_providers(_normalize_routing_provider_list_config(names))


def _apply_desktop_settings(config: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    """Overlay declared Desktop scalars onto config.json. Empty and 0 do not wipe."""
    if not settings:
        return config
    defaults = config.get("defaults")
    if not isinstance(defaults, dict):
        defaults = {}
        config["defaults"] = defaults
    locale = defaults.get("locale")
    if not isinstance(locale, dict):
        locale = {}
        defaults["locale"] = locale
    if "country" in settings:
        country = _present_desktop_text(settings.get("country"))
        if country:
            locale["country"] = country.lower()
    if "language" in settings:
        language = _present_desktop_text(settings.get("language"))
        if language:
            locale["language"] = language.lower()
    if "max_results" in settings:
        raw_results = settings.get("max_results")
        if isinstance(raw_results, str) and raw_results.strip().isdigit():
            raw_results = int(raw_results.strip())
        if isinstance(raw_results, int) and not isinstance(raw_results, bool) and raw_results > 0:
            defaults["max_results"] = raw_results
    if "auto_routing" in settings:
        raw_routing = settings.get("auto_routing")
        enabled: Optional[bool] = None
        if isinstance(raw_routing, bool):
            enabled = raw_routing
        elif isinstance(raw_routing, str) and raw_routing.strip().lower() in {"true", "false"}:
            enabled = raw_routing.strip().lower() == "true"
        if enabled is not None:
            auto = config.get("auto_routing")
            if not isinstance(auto, dict):
                auto = {}
                config["auto_routing"] = auto
            auto["enabled"] = enabled
    if "provider_order" in settings:
        raw_order = _present_desktop_text(settings.get("provider_order"))
        if raw_order:
            auto = config.get("auto_routing")
            if not isinstance(auto, dict):
                auto = {}
                config["auto_routing"] = auto
            if raw_order.strip().lower() in ORDER_AUTO_WORDS:
                auto["order"] = "measured"
            else:
                names = _desktop_provider_order(raw_order)
                if names:
                    auto["order"] = "custom"
                    auto["provider_priority"] = names
    if "searxng_url" in settings:
        url = _present_desktop_text(settings.get("searxng_url"))
        if url:
            searxng = config.get("searxng")
            if not isinstance(searxng, dict):
                searxng = {}
                config["searxng"] = searxng
            searxng["base_url"] = url
    if "donsetch_bin" in settings:
        binary = _present_desktop_text(settings.get("donsetch_bin"))
        if binary:
            donsetch = config.get("donsetch")
            if not isinstance(donsetch, dict):
                donsetch = {}
                config["donsetch"] = donsetch
            donsetch["binary"] = binary
    return config


def load_config() -> Dict[str, Any]:
    """Load configuration from config.json if it exists, with defaults."""
    config = _deepcopy_default_config()
    # Same path as the plugin and status, with "~" resolved once here.
    config_path = Path(os.environ.get("WEB_SEARCH_PLUS_CONFIG") or (HOST_DIR.parent / "config.json")).expanduser()

    if config_path.exists():
        try:
            with open(config_path, encoding="utf-8-sig") as f:
                user_config = json.load(f)
            # Checked once here: any file that is not a valid config object is
            # quarantined, so every caller gets a dict and needs no guard.
            if not isinstance(user_config, dict):
                raise ValueError("config must be a JSON object")
            for key, value in user_config.items():
                if key in REMOVED_PROVIDER_IDS:
                    continue
                if isinstance(value, dict) and isinstance(config.get(key), dict):
                    config[key] = {**config[key], **value}
                else:
                    config[key] = value
            config = _validate_runtime_config(config)
        # A number too large for a float or nesting too deep for the parser is
        # as invalid as a type error; uncaught, it failed every search.
        except (json.JSONDecodeError, IOError, ValueError, TypeError, OverflowError, RecursionError) as e:
            _quarantine_runtime_config(config_path, str(e) or type(e).__name__)
            config = _deepcopy_default_config()

    config = _apply_desktop_settings(config, _desktop_settings(config_path))
    # Defaults need no migration, but applying this here keeps direct/default
    # loads on the same profile-derived path as persisted configurations.
    return apply_profile_effects(config)


_logger = logging.getLogger(__name__)
_IGNORED_FILE_KEY_WARNED: set = set()


def file_api_key(provider: str, config: Optional[Dict[str, Any]]) -> Optional[str]:
    """The ``api_key``/``apiKey`` stored for ``provider`` in config.json, whether or not it may be used."""
    provider_config = (config or {}).get(provider, {})
    if not isinstance(provider_config, dict):
        return None
    key = provider_config.get("api_key") or provider_config.get("apiKey")
    return (_clean_env_value(str(key)) if key is not None else None) or None


def ignored_file_credentials(config: Optional[Dict[str, Any]]) -> List[str]:
    """Providers whose config.json key is present but ignored because a host resolver is installed."""
    if file_credentials_allowed():
        return []
    return [p for p in PROVIDER_SPECS if p != "searxng" and file_api_key(p, config)]


def ignored_file_credential_notice(provider: str) -> str:
    spec = PROVIDER_SPECS.get(provider)
    env_var = spec.env_var if spec else ("TYPESAFE_API_KEY" if provider == "jev" else f"{provider.upper()}_API_KEY")
    return (
        f"config.json contains an API key for {provider}; it is ignored — "
        f"store it with `hermes config set {env_var} …`"
    )


def _warn_ignored_file_key(provider: str) -> None:
    if provider in _IGNORED_FILE_KEY_WARNED:
        return
    _IGNORED_FILE_KEY_WARNED.add(provider)
    _logger.warning("web-search-plus: %s", ignored_file_credential_notice(provider))


def ignored_file_settings(config: Optional[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """``(key, notice)`` for config.json keyless opt-ins and a SearXNG URL ignored under a host resolver.

    Never includes the URL itself: it may carry credentials.
    """
    if file_credentials_allowed():
        return []
    found: List[Tuple[str, str]] = []
    for provider, spec in PROVIDER_SPECS.items():
        section = (config or {}).get(spec.config_section, {})
        if spec.keyless and isinstance(section, dict) and is_truthy(section.get("allow_public")):
            found.append((
                f"{spec.config_section}.allow_public",
                f"config.json sets {spec.config_section}.allow_public; it is ignored — "
                f"enable it with `hermes config set {keyless_public_env_var(provider)} 1`",
            ))
    searxng = (config or {}).get("searxng", {})
    if isinstance(searxng, dict) and (searxng.get("base_url") or searxng.get("instance_url")):
        found.append((
            "searxng.base_url",
            "config.json sets a SearXNG URL (searxng.base_url); it is ignored — "
            "set it with `hermes config set SEARXNG_INSTANCE_URL <url>`",
        ))
    return found


def _warn_ignored_file_settings(config: Optional[Dict[str, Any]]) -> List[str]:
    notices = []
    for key, notice in ignored_file_settings(config):
        notices.append(notice)
        if key not in _IGNORED_FILE_KEY_WARNED:
            _IGNORED_FILE_KEY_WARNED.add(key)
            _logger.warning("web-search-plus: %s", notice)
    return notices


def get_api_key(provider: str, config: Dict[str, Any] = None) -> Optional[str]:
    """Get API key for provider from the host's credential store or config.json.

    With a host secret resolver installed (Hermes) only the resolver is used and a
    key stored in config.json is ignored (warned once). Without one (MCP server,
    OpenClaw skill, standalone CLI) the priority is config.json > environment.

    Note: SearXNG doesn't require an API key, but returns instance_url if configured.
    """
    # Special case: SearXNG uses instance_url instead of API key
    if provider == "searxng":
        return get_searxng_instance_url(config)

    # Check config.json first, unless a host resolver owns the credentials
    if config:
        key = file_api_key(provider, config)
        if key:
            if file_credentials_allowed():
                return key
            _warn_ignored_file_key(provider)

    # Then check environment
    spec = PROVIDER_SPECS.get(provider)
    if spec is None:
        return None
    value = _clean_env_value(get_secret(spec.env_var) or "")
    if not value and provider == "donsetch" and config:
        # A binary path, not a secret: config.json `donsetch.binary` and the
        # Hermes Desktop `donsetch_bin` field count on every host. The adapter
        # always used it; readiness refused it, so the setting never worked.
        section = config.get("donsetch")
        binary = section.get("binary") if isinstance(section, dict) else None
        if isinstance(binary, str) and binary.strip():
            return binary.strip()
    return value


def keyless_public_allowed(provider: str, config: Dict[str, Any] = None) -> bool:
    """Whether a keyless provider may use its unauthenticated public endpoint.

    Off by default; opt in via config.json (``<provider>.allow_public``) or the
    ``<PROVIDER>_ALLOW_PUBLIC`` env var.
    """
    spec = PROVIDER_SPECS.get(provider)
    if not (spec and spec.keyless):
        return False
    section = (config or {}).get(spec.config_section, {})
    if file_credentials_allowed() and isinstance(section, dict) and is_truthy(section.get("allow_public")):
        return True
    return is_truthy(get_secret(keyless_public_env_var(provider)))


def provider_configured(provider: str, config: Dict[str, Any] = None) -> bool:
    """Whether a provider can run: the engine accepts its key, URL, binary or keyless opt-in.

    One answer for every caller, from ``readiness``. A host refusal to read the
    credential is re-raised, so it reaches the tool output instead of reading as
    "no keys configured".
    """
    from .readiness import evaluate_provider

    # Callers pass arbitrary names (config values, removed ids such as "monid").
    return provider in PROVIDER_SPECS and evaluate_provider(provider, config).accepted


def _configured_explicit_only_providers(
    capability: str, candidates: List[str], config: Dict[str, Any]
) -> List[str]:
    """Configured providers for *capability* that automatic routing leaves out (auto_allow off)."""
    from .routing import _provider_auto_allowed

    auto = (config or {}).get("auto_routing") or {}
    found = []
    for name, spec in PROVIDER_SPECS.items():
        if name in candidates or not getattr(spec, f"supports_{capability}", False):
            continue
        try:
            if _provider_auto_allowed(name, auto) or not provider_configured(name, config):
                continue
        except Exception:
            continue
        found.append(name)
    return found


def add_provider_setup_guidance(
    payload: Dict[str, Any], capability: str, providers: List[str], config: Dict[str, Any],
    *, requested_provider: str = "auto",
) -> None:
    """Annotate an existing failure when none of its candidates is configured.

    This is diagnostic only: do not alter routing, admission, retries or receipts.
    Configured keyless endpoints count as available without requiring a key.
    """
    candidates = list(dict.fromkeys(p for p in providers if p in PROVIDER_SPECS))
    if candidates and any(provider_configured(p, config) for p in candidates):
        return
    if not candidates and requested_provider not in ("auto", "") and requested_provider not in PROVIDER_SPECS:
        return
    explicit = requested_provider in PROVIDER_SPECS and (not candidates or requested_provider in candidates)
    if explicit and provider_configured(requested_provider, config):
        return
    if not explicit:
        explicit_only = _configured_explicit_only_providers(capability, candidates, config)
        if explicit_only:
            # Set up, but kept out of automatic routing (auto_allow off): saying
            # "nothing is configured" made users and the model think it was missing.
            first = explicit_only[0]
            names = ", ".join(PROVIDER_SPECS[p].display_name for p in explicit_only)
            allow = f"hermes web-search-plus config set-auto-allow {first} on"
            payload.update({
                "error": (
                    f"No provider for automatic {'extraction' if capability == 'extract' else capability} is configured. {names} is set up but only runs "
                    f"when asked for: call again with provider=\"{first}\", or let it join automatic routing: {allow}"
                ),
                "error_type": "explicit_only_provider_configured",
                "explicit_only_providers": explicit_only,
                "how_to_fix": [f'provider="{first}"', allow],
            })
            return
    # The user set something up that cannot work (a flag Hermes ignores, a
    # placeholder key, a disabled provider): name it and its fix. "Nothing is
    # configured" sent users in a loop between setup and a failing search.
    from .readiness import evaluate, most_relevant_problem

    pool = [requested_provider] if explicit else [
        name for name, spec in PROVIDER_SPECS.items() if getattr(spec, f"supports_{capability}", False)
    ]
    problem = most_relevant_problem(evaluate(config, pool), pool)
    if problem is not None and problem.state.value != "explicit_only":
        command = problem.fix[0] if problem.fix else ""
        payload.update({
            "error": f"{problem.reason}" + (f" To fix: {command}" if command else ""),
            "error_type": "requested_provider_not_configured" if explicit else "provider_setup_required",
            "how_to_fix": list(problem.fix),
            "readiness": [problem.to_public()],
        })
        return
    preset = "self-hosted" if is_self_hosted_profile(config) else ("extract" if capability == "extract" else "starter")
    target = requested_provider if explicit else f"--preset {preset}"
    command = f"hermes web-search-plus setup {target}"
    message = (f"Requested provider '{requested_provider}' is not configured." if explicit
               else f"No configured {capability} provider is available for this request.")
    payload.update({
        "error": f"{message} Run: {command}",
        "error_type": "requested_provider_not_configured" if explicit else "provider_setup_required",
        "env_vars": ([PROVIDER_SPECS[requested_provider].env_var] if explicit
                     else preset_env_vars(preset)),
        "how_to_fix": [
            command,
            "Store API keys through Hermes (`hermes config set <ENV_VAR> <key>` or Hermes Desktop), not inline in config.json. Keyless public endpoints require explicit opt-in.",
        ],
    })


_SEARXNG_HOST_VERDICTS: Dict[Tuple[str, int], str] = {}


def _validate_searxng_url(url: str) -> str:
    """Validate and sanitize SearXNG instance URL to prevent SSRF.

    Enforces http/https scheme and blocks requests to private/internal networks
    including cloud metadata endpoints, loopback, link-local, and RFC1918 ranges.
    """
    import ipaddress
    import socket
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"SearXNG URL must use http or https scheme, got: {parsed.scheme}")
    if not parsed.hostname:
        raise ValueError("SearXNG URL must include a hostname")

    hostname = parsed.hostname

    # Block cloud metadata endpoints by hostname
    BLOCKED_HOSTS = {
        "169.254.169.254",        # AWS/GCP/Azure metadata
        "metadata.google.internal",
        "metadata.internal",
    }
    if hostname in BLOCKED_HOSTS:
        raise ValueError(f"SearXNG URL blocked: {hostname} is a cloud metadata endpoint")

    # Resolve hostname and check for private/internal IPs
    # Operators who intentionally self-host on private networks can opt out
    allow_private = (get_secret("SEARXNG_ALLOW_PRIVATE") or "").strip() == "1"
    if not allow_private:
        # The verdict per host:port is cached for the process, so the eligibility
        # checks on every search do not each cost a DNS lookup. A failed
        # resolution is not cached (it may be transient).
        host_key = (hostname, parsed.port or 80)
        verdict = _SEARXNG_HOST_VERDICTS.get(host_key)
        if verdict is None:
            try:
                resolved_ips = socket.getaddrinfo(hostname, parsed.port or 80, proto=socket.IPPROTO_TCP)
            except socket.gaierror:
                raise ValueError(f"SearXNG URL blocked: cannot resolve hostname {hostname}")
            verdict = ""
            for family, _type, _proto, _canonname, sockaddr in resolved_ips:
                ip = ipaddress.ip_address(sockaddr[0])
                if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved:
                    verdict = (
                        f"SearXNG URL blocked: {hostname} resolves to private/internal IP {ip}. "
                        f"If this is intentional, set SEARXNG_ALLOW_PRIVATE=1 in your environment."
                    )
                    break
            _SEARXNG_HOST_VERDICTS[host_key] = verdict
        if verdict:
            raise ValueError(verdict)

    return url


def get_searxng_instance_url(config: Dict[str, Any] = None) -> Optional[str]:
    """Get SearXNG instance URL from config or environment.

    SearXNG is self-hosted, so no API key needed - just the instance URL.
    Under a host resolver only the profile's SEARXNG_INSTANCE_URL is used.
    Standalone priority: config.json searxng.base_url > legacy instance_url >
    SEARXNG_INSTANCE_URL environment variable.

    Security: the URL is validated to prevent SSRF: http/https only, cloud
    metadata hosts blocked, and hostnames resolving to loopback, private or
    link-local addresses are rejected (ValueError) unless the operator sets
    SEARXNG_ALLOW_PRIVATE=1. ``provider_configured`` treats such a URL as
    "not configured"; an explicit searxng request raises the error.
    """
    # Shared endpoints may contain credentials and must not cross profiles.
    if config and file_credentials_allowed():
        searxng_config = config.get("searxng", {})
        if isinstance(searxng_config, dict):
            url = searxng_config.get("base_url") or searxng_config.get("instance_url")
            if url:
                return _validate_searxng_url(url)

    # Then check environment
    env_url = _clean_env_value(get_secret("SEARXNG_INSTANCE_URL") or "")
    if env_url:
        return _validate_searxng_url(env_url)
    return None


def validate_api_key(provider: str, config: Dict[str, Any] = None) -> Optional[str]:
    """Validate and return the API key (or SearXNG instance URL), with helpful error messages.

    Returns None for a keyless provider whose public endpoint is opted in.
    """
    key = get_api_key(provider, config)

    # Special handling for SearXNG - it needs instance URL, not API key
    if provider == "searxng":
        if not key:
            raise MissingProviderKeyError(provider)

        # Validate URL format
        if not key.startswith(("http://", "https://")):
            raise ProviderConfigError(json.dumps({
                "error": "SearXNG instance URL must start with http:// or https://",
                "provided": key,
                "provider": provider
            }))

        return key

    if not key and keyless_public_allowed(provider, config):
        return None

    if not key:
        raise MissingProviderKeyError(provider)

    if len(key) < 10:
        raise ProviderConfigError(json.dumps({
            "error": f"API key for {provider} appears invalid (too short)",
            "provider": provider
        }))

    return key

