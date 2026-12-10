# Web Search Plus 5.2.0

Ready for Hermes v1.0.0. The native `wsp` web backend declares static capabilities for the Hermes 1.0 Desktop and Webapp Tools UI, tool schemas are strict and half the size, extraction blocks secrets embedded in URLs, onboarding hints stay isolated per Hermes profile, and `hermes web-search-plus doctor` inspects readiness and SQLite circuit state in one place. Capabilities (`provides_tools`, `provides_hooks`, `requires_env`) are unchanged from 5.1.10, so auto-updates apply without re-consent.

## Added

- **Hermes v1.0.0 native backend capabilities.** `WSPWebBackend` declares static `supports_search = True` and `supports_extract = True` so `wsp` is selectable in the Hermes 1.0 Desktop and Webapp Tools UI.
- **Unified `hermes web-search-plus doctor`.** New CLI diagnostic command (`--json` and `--live` for local integrity checks, no live vendor network probes) backed by shared provider readiness, read-only SQLite circuit-breaker state, and local cache health.
- **Secret-in-URL extraction guard.** Extraction refuses URLs carrying API keys, bearer/provider tokens, or active held secrets before contacting any provider, while allowing ordinary public slugs such as `/sk-hynix-...`, `/rfc-9110-...`, and `/fc-bayern-...`.
- **Optional `progress_cb` hook for research mode.** `wsp_core/research.py` and `wsp_core/search.py` accept an optional `progress_cb` callback (default `None`, zero behavior change for existing callers) to keep engine parity with `web-search-plus-mcp`.

## Changed

- **Strict, leaner tool schemas.** Both `web_search_plus` and `web_extract_plus` set `additionalProperties: false` so misspelled or unknown tool arguments fail validation immediately. The `web_search_plus` schema is 50% smaller (3,938 → 1,966 chars) without removing any parameter.

## Fixed

- **Multi-profile onboarding hint isolation.** Onboarding hint state now resolves via `get_hermes_home()` instead of a hardcoded `~/.hermes`, keeping per-profile onboarding state isolated.
- **Unified fallback and `auto_routed` contract.** When no candidate providers are available, routing returns `provider=None` with setup guidance instead of fabricating an unconfigured `serper` fallback. `auto_routed` is now reported consistently across normal search and research mode.

## Checked before release

- Full pytest test suite and `ruff` check (`ruff.toml`): 0 failures, 0 errors.
- Contract v3 schema and provider doc generation checks (`--check`): clean.
- Hermes v1.0.0 `hermes plugins validate` in a throwaway directory: 0 warnings.

Full list: [CHANGELOG](../CHANGELOG.md).
