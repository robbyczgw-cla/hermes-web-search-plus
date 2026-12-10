"""Unified diagnostics (`doctor`) built on readiness and SQLite circuit state.

Shared by both ``hermes web-search-plus doctor`` and standalone ``search.py doctor``
so every CLI surface agrees with ``status`` and the v3 engine on:
- provider readiness (keys, keyless opt-in, disabled, auto_allow, invalid_value,
  ignored_source, scope_error),
- active SQLite circuit-breaker state (plus legacy cooldown diagnostics), and
- honest local-only check reporting (``--live`` never fabricates a live vendor probe).
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from . import cache as _cache
from . import readiness as _readiness
from .config import ProviderConfigError, apply_profile_effects
from .credentials import is_secret_scope_error
from .provider_health import provider_in_cooldown
from .provider_registry import PROVIDER_SPECS, PROVIDER_STARTUP_DIAGNOSTICS, doctor_catalog
from .routing import _provider_auto_allowed
from .state_store_v3 import SQLiteStateStore


def _doctor_error(error_type: str) -> Dict[str, str]:
    """Return a deliberately sanitized doctor error.

    Doctor output is often pasted into issues/support chats. Keep it useful without
    echoing private URLs, filesystem paths, tokens, or corrupt raw cache values.
    """
    safe_messages = {
        "config": "Provider configuration is invalid; inspect local config/env for this provider.",
        "cooldown": "Provider health cache has an invalid cooldown entry; reset provider health cache if it persists.",
        "scope": "Host refused to read credentials for this provider in the active profile.",
    }
    return {"type": error_type, "message": safe_messages.get(error_type, "Provider diagnostic failed.")}


def _doctor_provider_has_error_type(provider_report: Mapping[str, Any], error_type: str) -> bool:
    error = provider_report.get("error")
    if isinstance(error, dict):
        return error.get("type") == error_type
    if isinstance(error, list):
        return any(isinstance(item, dict) and item.get("type") == error_type for item in error)
    return False


def _evaluate_provider_readiness(
    provider: str,
    config: Mapping[str, Any],
) -> Tuple[_readiness.ProviderReadiness, Optional[Dict[str, str]]]:
    """Evaluate readiness for one provider without crashing on scope or config errors."""
    try:
        item = _readiness.evaluate_provider(provider, config)
    except Exception as exc:  # noqa: BLE001
        if is_secret_scope_error(exc):
            spec = PROVIDER_SPECS[provider]
            return (
                _readiness.ProviderReadiness(
                    provider,
                    _readiness.Readiness.SCOPE_ERROR,
                    "credential_scope_refused",
                    f"Hermes refused to read the credential for {spec.display_name} in this profile.",
                    ("hermes config show", "check the active Hermes profile"),
                ),
                _doctor_error("scope"),
            )
        if isinstance(exc, (ProviderConfigError, ValueError)):
            spec = PROVIDER_SPECS[provider]
            return (
                _readiness.ProviderReadiness(
                    provider,
                    _readiness.Readiness.INVALID_VALUE,
                    "invalid_provider_config",
                    f"Configuration for {spec.display_name} is invalid.",
                ),
                _doctor_error("config"),
            )
        raise

    if item.state is _readiness.Readiness.INVALID_VALUE:
        return item, _doctor_error("config")
    if item.state is _readiness.Readiness.SCOPE_ERROR:
        return item, _doctor_error("scope")
    return item, None


def _inspect_sqlite_circuits(
    state_path: Path,
    *,
    now: Optional[int] = None,
    run_integrity_check: bool = False,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """Read active SQLite circuit rows without creating or modifying state."""
    exists = state_path.exists()
    info: Dict[str, Any] = {
        "path": str(state_path),
        "exists": exists,
        "available": False,
        "active_circuits": 0,
    }
    if not exists:
        if run_integrity_check:
            info["integrity"] = "not_created"
        return {}, info

    store = SQLiteStateStore.open_readonly(state_path)
    if not store.available:
        info["error"] = "SQLite state store exists but is unreadable."
        if run_integrity_check:
            info["integrity"] = "unavailable"
        return {}, info

    rows = store.active_circuits(now=now)
    if not store.available:
        info["error"] = "SQLite state store query failed."
        if run_integrity_check:
            info["integrity"] = "error"
        return {}, info

    by_provider: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        provider = str(row["provider"])
        by_provider.setdefault(provider, []).append(row)

    info["available"] = True
    info["active_circuits"] = len(by_provider)
    if run_integrity_check:
        _ok, verdict = store.quick_check()
        info["integrity"] = verdict
    return by_provider, info


def run_doctor(
    config: Mapping[str, Any],
    *,
    live: bool = False,
    cache_dir: Optional[Path] = None,
    cooldown_fn: Optional[Callable[[str], Tuple[bool, int]]] = None,
    now: Optional[int] = None,
) -> Dict[str, Any]:
    """Run local diagnostics over readiness, SQLite circuits, and cache state.

    ``live=True`` enables additional safe local integrity checks (such as a
    read-only SQLite ``PRAGMA quick_check``) and explicitly reports that no live
    vendor network probes were executed.
    """
    effective_config = apply_profile_effects(copy.deepcopy(dict(config or {})))
    auto_config = effective_config.get("auto_routing") or {}
    if not isinstance(auto_config, dict):
        auto_config = {}
    disabled = set(auto_config.get("disabled_providers", []) or [])

    resolved_cache_dir = Path(cache_dir) if cache_dir is not None else _cache.CACHE_DIR
    v3_config = effective_config.get("v3") or {}
    state_path = Path(
        v3_config.get("state_path")
        if isinstance(v3_config, Mapping) and v3_config.get("state_path")
        else resolved_cache_dir / "v3" / "state.sqlite3"
    )
    circuits_by_provider, state_store_info = _inspect_sqlite_circuits(
        state_path,
        now=now,
        run_integrity_check=bool(live),
    )
    store_unreadable = bool(state_store_info["exists"] and not state_store_info["available"])

    check_cooldown = cooldown_fn or provider_in_cooldown
    catalog = doctor_catalog()
    providers: List[Dict[str, Any]] = []

    for provider, spec in catalog.items():
        errors: List[Dict[str, str]] = []
        try:
            legacy_in_cooldown, legacy_remaining = check_cooldown(provider)
            legacy_cooldown = {
                "active": bool(legacy_in_cooldown),
                "remaining_seconds": max(0, int(legacy_remaining)),
            }
        except (TypeError, ValueError):
            legacy_cooldown = {"active": False, "remaining_seconds": 0}
            errors.append(_doctor_error("cooldown"))

        readiness_item, readiness_error = _evaluate_provider_readiness(provider, effective_config)
        if readiness_error is not None:
            errors.append(readiness_error)

        provider_circuits = circuits_by_provider.get(provider, [])
        sqlite_active = bool(provider_circuits)
        primary_circuit = provider_circuits[0] if provider_circuits else None
        sqlite_remaining = (
            max(
                (
                    int(entry["remaining_seconds"])
                    for entry in provider_circuits
                    if isinstance(entry.get("remaining_seconds"), int)
                ),
                default=0,
            )
            if sqlite_active
            else 0
        )
        circuit_report: Dict[str, Any] = {
            "state": (
                str(primary_circuit["state"])
                if primary_circuit is not None
                else ("unknown" if store_unreadable else "closed")
            ),
            "active": sqlite_active,
            "remaining_seconds": sqlite_remaining,
            "error_class": (
                str(primary_circuit["error_class"]) if primary_circuit is not None else None
            ),
            "capabilities": sorted({str(entry["capability"]) for entry in provider_circuits}),
            "failure_count": (
                int(primary_circuit["failure_count"]) if primary_circuit is not None else 0
            ),
        }

        cooldown_active = bool(sqlite_active or legacy_cooldown["active"])
        cooldown_remaining = (
            max(sqlite_remaining, legacy_cooldown["remaining_seconds"])
            if cooldown_active
            else 0
        )
        cooldown = {"active": cooldown_active, "remaining_seconds": cooldown_remaining}

        spec_obj = PROVIDER_SPECS.get(provider)
        keyless = bool(spec_obj and spec_obj.keyless)
        key_present = bool(readiness_item.credential)
        keyless_enabled = bool(keyless and readiness_item.accepted and not key_present)

        public_readiness = readiness_item.to_public()
        provider_report: Dict[str, Any] = {
            "provider": provider,
            "env_var": spec["env_var"],
            "search_capable": bool(spec["search_capable"]),
            "extract_capable": bool(spec["extract_capable"]),
            "configured": readiness_item.accepted,
            "state": public_readiness["state"],
            "reason_code": public_readiness["reason_code"],
            "reason": public_readiness["reason"],
            "key_present": key_present,
            "keyless": keyless,
            "keyless_public_enabled": keyless_enabled,
            "auto_allowed": _provider_auto_allowed(provider, auto_config),
            "disabled": provider in disabled,
            "cooldown": cooldown,
            "circuit": circuit_report,
        }
        if "source" in public_readiness:
            provider_report["source"] = public_readiness["source"]
        if "fix" in public_readiness:
            provider_report["fix"] = public_readiness["fix"]
        if errors:
            provider_report["error"] = errors[0] if len(errors) == 1 else errors
        providers.append(provider_report)

    usable = [p for p in providers if p["configured"] and not p["disabled"]]
    config_errors = [
        p
        for p in providers
        if p["state"] in ("invalid_value", "scope_error")
        or _doctor_provider_has_error_type(p, "config")
    ]
    integrity_failed = bool(
        live
        and state_store_info["exists"]
        and state_store_info.get("integrity") not in ("ok", "not_created")
    )

    checks_performed = ["readiness", "config", "circuit_state", "cache"]
    if live:
        checks_performed.append("sqlite_integrity")

    summary = {
        "configured_count": sum(1 for p in providers if p["configured"]),
        "ready_count": sum(1 for p in providers if p["state"] == _readiness.Readiness.READY.value),
        "search_configured": any(p["configured"] and p["search_capable"] for p in providers),
        "extract_configured": any(p["configured"] and p["extract_capable"] for p in providers),
        "search_auto_ready": any(
            p["state"] == _readiness.Readiness.READY.value and p["search_capable"]
            for p in providers
        ),
        "extract_auto_ready": any(
            p["state"] == _readiness.Readiness.READY.value and p["extract_capable"]
            for p in providers
        ),
        "open_circuits": [p["provider"] for p in providers if p["circuit"]["active"]],
        "problems": [
            p["provider"]
            for p in providers
            if p["state"] in ("ignored_source", "invalid_value", "scope_error")
        ],
    }

    return {
        "ok": bool(usable) and not config_errors and not integrity_failed,
        "mode": "offline",
        "checks_performed": checks_performed,
        "live_probes": {
            "requested": bool(live),
            "executed": False,
            "reason": "local_only_no_network_probes" if live else "offline_default",
        },
        "summary": summary,
        "config": {
            "profile": effective_config.get("profile", "standard"),
            "auto_routing_enabled": auto_config.get("enabled", True),
            "default_provider": effective_config.get("default_provider"),
            "fallback_provider": auto_config.get("fallback_provider"),
            "disabled_providers": sorted(disabled),
        },
        "state_store": state_store_info,
        "cache": {
            "dir": str(resolved_cache_dir),
            "exists": resolved_cache_dir.exists(),
            "writable": os.access(
                resolved_cache_dir if resolved_cache_dir.exists() else resolved_cache_dir.parent,
                os.W_OK,
            ),
            "provider_health_file": str(resolved_cache_dir / "provider_health.json"),
            "state_store_file": str(state_path),
        },
        "providers": providers,
        "startup_diagnostics": [
            {"module": diagnostic.module, "code": diagnostic.code}
            for diagnostic in PROVIDER_STARTUP_DIAGNOSTICS
        ],
    }


def format_doctor_text(report: Mapping[str, Any]) -> str:
    """Render a concise, secret-safe plain-text summary of a doctor report."""
    live_probes = report.get("live_probes") or {}
    mode_label = str(report.get("mode") or "offline")
    if live_probes.get("requested") and not live_probes.get("executed"):
        mode_line = f"Mode: {mode_label} (local checks only; live vendor probes not executed)"
    else:
        mode_line = f"Mode: {mode_label}"

    checks = report.get("checks_performed") or []
    lines = [
        "Web Search Plus Doctor",
        mode_line,
        f"OK: {report.get('ok')}",
    ]
    if checks:
        lines.append(f"Checks: {', '.join(str(item) for item in checks)}")
    lines.extend(["", "Providers:"])

    for provider in report.get("providers") or []:
        capabilities = []
        if provider.get("search_capable"):
            capabilities.append("search")
        if provider.get("extract_capable"):
            capabilities.append("extract")

        circuit = provider.get("circuit") or {}
        cooldown = provider.get("cooldown") or {}
        if circuit.get("active"):
            err_cls = circuit.get("error_class") or "error"
            rem = circuit.get("remaining_seconds")
            rem_part = f", {rem}s" if isinstance(rem, int) and rem > 0 else ""
            health_text = f"circuit={circuit.get('state')}({err_cls}{rem_part})"
        elif cooldown.get("active"):
            health_text = f"cooldown {cooldown.get('remaining_seconds', 0)}s"
        elif circuit.get("state") == "unknown":
            health_text = "circuit=unknown"
        else:
            health_text = "circuit=closed"

        keyless_text = ""
        if provider.get("keyless"):
            keyless_text = f"keyless={'on' if provider.get('keyless_public_enabled') else 'off'} "

        reason_text = ""
        if provider.get("state") in ("ignored_source", "invalid_value", "scope_error"):
            reason_text = f" reason={provider.get('reason_code')}"

        lines.append(
            f"- {provider['provider']}: state={provider.get('state', 'unknown')} "
            f"env={provider['env_var']} "
            f"key={'yes' if provider.get('key_present') else 'no'} "
            f"{keyless_text}"
            f"capabilities={','.join(capabilities)} "
            f"auto_allowed={'yes' if provider.get('auto_allowed') else 'no'} "
            f"disabled={'yes' if provider.get('disabled') else 'no'} "
            f"{health_text}{reason_text}"
        )

    state_store = report.get("state_store") or {}
    if state_store:
        integrity_part = (
            f", integrity={state_store['integrity']}" if "integrity" in state_store else ""
        )
        lines.extend(
            [
                "",
                f"State store: {state_store.get('path')} "
                f"(exists={state_store.get('exists')}, "
                f"available={state_store.get('available')}, "
                f"open_circuits={state_store.get('active_circuits', 0)}{integrity_part})",
            ]
        )

    cache = report.get("cache") or {}
    lines.append(f"Cache: {cache.get('dir')} (writable={cache.get('writable')})")
    return "\n".join(lines)
