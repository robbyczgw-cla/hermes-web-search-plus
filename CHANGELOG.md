# Changelog

## [Unreleased]

### Added

- SerpApi source-only web search with `SERPAPI_API_KEY` and `provider="serpapi"`. Automatic routing is unchanged.

## [v6.0.1] — 2026-12-16

- Fix extraction on DonSeTch 5.x by reading the running server’s `web_fetch` schema once per batch. Explicit DonSeTch requests now report invalid fetch arguments without forwarding the URL to another provider. Hermes also names the requested and serving providers after an extraction fallback.

## [v6.0.0] — 2026-12-12

- Pass `detail="links"` to search for titles and URLs without snippets or page excerpts. This changes presentation only.
- Concurrent identical searches in one process can reuse a single cache fill. Filtering, locale and provider endpoint changes now separate cache entries.
- Documentation searches prefer project documentation over a project's blog or a similarly named domain. This also applies when you choose the search provider.
- Short search deadlines leave time for a fallback when the default delay would consume the budget. A second provider may incur a charge. Explicit hedge delays and provider budgets still apply.
- Reduced local CPU time for result processing and cache hits. Provider and network latency still dominate most uncached live searches.

## [v5.2.0] — 2026-12-10

### Added

- Hermes v1.0.0 native backend capabilities: `WSPWebBackend` declares static `supports_search` and `supports_extract` class attributes so `wsp` is selectable in the Hermes 1.0 Desktop and Webapp Tools UI.
- Unified `hermes web-search-plus doctor` CLI command (`--json`, `--live` for local integrity checks without vendor network probes) backed by shared provider readiness, read-only SQLite circuit state, and local cache health.
- Portable Secret-in-URL exfiltration guard on extraction: blocks URLs containing API keys, tokens, or active held secrets before reaching extraction providers while preserving public slugs such as `/sk-hynix-...`, `/rfc-9110-...`, and `/fc-bayern-...`.
- Optional `progress_cb` hook in `wsp_core/research.py` and `wsp_core/search.py` (default `None`) for shared engine parity with `web-search-plus-mcp`.

### Changed

- Strict tool argument validation (`additionalProperties: false`) on `web_search_plus` and `web_extract_plus`, plus a 50% leaner `web_search_plus` schema (3,938 → 1,966 chars).
- Plugin manifest capabilities (`provides_tools`, `provides_hooks`, `requires_env`) remain identical to `5.1.10`.

### Fixed

- Multi-profile onboarding hint isolation: `_get_hermes_home()` uses Hermes' profile-aware `get_hermes_home()` helper so onboarding hint state does not leak across profiles.
- Unified fallback and `auto_routed` contract: an empty candidate pool returns `provider=None` with setup guidance instead of fabricating an unconfigured `serper` fallback, and `auto_routed` is consistent across normal search and research mode.

## [v5.1.10] — 2026-11-25

### Fixed

- Windows: the plugin reads `config.json`, its onboarding state file and the Hermes `config.yaml` as UTF-8, not in the locale encoding (usually cp1252). A valid `config.json` that held a character such as `”` was moved aside as invalid and replaced by the defaults. A UTF-8 byte-order mark is accepted by every reader of these files and of `.env`, including the engine's `load_config()`, and writes name UTF-8 explicitly.
- Windows: `python setup.py config ...` and `python search.py` print UTF-8. On a cp1252 console `setup.py config set-routing off` wrote the config and then failed with `UnicodeEncodeError` on the check mark.
- Tests: every test file read and write, temporary file and text-mode subprocess names UTF-8, so no test fails on a cp1252 locale only because of the file encoding.
- `status` no longer recommends `tools.tool_search.never_defer`. Hermes has no such setting: tool search defers every plugin tool and never its own `web_search`, so following the advice changed nothing. The hint now says what happens without `web.search_backend wsp`: the model sees Hermes' `web_search` directly and `web_search_plus` only through tool search.
- `config show` and the `config set-*` summaries show what searches use. Hermes v0.23.4's `hermes plugins config web-search-plus` (and Hermes Desktop) store some settings in `config.yaml`, which the engine and `status` lay over `config.json`; `config set-routing on` printed "Updated" and "on" while searches kept routing off. They now show the effective values, name the fields that come from the Hermes plugin settings, and say when those settings override what was just saved.
- The `web_search_plus` description the model reads said "Serper for security and shopping"; routing has started both with Brave since 5.1.6. `hermes plugins config` listed keys starting with Serper and SerpBase, and explicit-only keys said "enable in config.json"; Brave, Serper, Exa and Linkup now come first and explicit-only keys name `config set-auto-allow <provider> on`. Onboarding examples no longer use You.com, and the standalone `search.py --help` table names Brave for shopping.

### Added

- `brave.api_url`, `tavily.search_url` and `exa.base_url` in `config.json` point search at a compatible proxy or gateway, like the existing `api_url` and extract endpoint overrides; defaults are unchanged. Same engine change as web-search-plus-mcp (contributed there by @hardworkDAD).

## [v5.1.9] — 2026-11-10

### Fixed

- Self-hosted profile: a SearXNG URL set with `hermes config set SEARXNG_INSTANCE_URL <url>` (or the environment variable standalone) is used. Status said SearXNG was ready, yet every automatic search failed with "self_hosted profile requires searxng.base_url", because that one check read config.json only. It now takes the readiness answer.
- `status` under the self-hosted profile: the two profile checks and `policy_ready` come from the same readiness as the provider rows. With the URL or the Keenable opt-in only in config.json, which a Hermes profile ignores, they said "ok" while the rows above said "ignored".
- Operator console, Auto column: follows `auto_routing.auto_allow` as routing does. It read a setting that does not exist and always showed the defaults; a provider you had allowed read "manual only" and one you had blocked read "allowed".
- Operator console, Cooldown column: shows a provider the engine is holding back (out of credits, authentication failure, rate limit, repeated errors). It read only the standalone command line's cooldown file, which tool and MCP searches never write, so it always said "none".
- Standalone command line: a damaged search-cache file (cut off, overwritten, not text) made the same query fail with a traceback on every run, because the file was read without a check and never removed. It now counts as a miss and is removed.
- `hermes web-search-plus status` names a template placeholder in the profile (`BRAVE_API_KEY=your_brave_key`): `invalid_value`/`placeholder_value` with "Run: hermes config set BRAVE_API_KEY <real value>". It said `not_configured`/`missing_api_key` with "setup brave", because status handed readiness a snapshot with placeholders already removed; searches named the placeholder correctly.
- `hermes web-search-plus status` says when no provider runs automatically. With only Brave and `auto_routing.auto_allow.brave: false` (or Brave disabled), the dashboard said "✓ search" and "Active: Brave Search" and `--plain` "search=yes", while `status --json` had `search_auto_ready: false` and the first search without `provider="brave"` failed. Both now print `! Automatic search: no provider runs without provider="name". Fix: provider="brave" or hermes web-search-plus config set-auto-allow brave on`; the dashboard marks such a capability `~` and lists explicit-only or disabled providers under `Only with provider="name"` instead of `Active`. Exit codes are unchanged.
- `config set-auto-allow <provider> on` is enough. It only wrote the flag, and automatic search tries the providers in `provider_priority`, where DonSeTch, Octen and TinyFish are not: the search still went to the Serper fallback while status said "ready". A provider you allow for automatic search is now added to the end of the order when the config is read; the order by query type stays, and `off` takes it out again.
- `auto_routing.enabled: 0` (or `"false"`, `"off"`) turns automatic routing off. Only the literal `false` did; other "off" values kept it on. Values that are neither on nor off make the config invalid, like any other bad value.
- A `config.json` with a number too large for a float (or nesting too deep) no longer fails every search: it is moved aside and the defaults are used, like any other invalid config.
- `jev.api_key_file` in config.json is named once in the log, like `jev.api_key`: neither is read, and Jev ran without a key without saying why.
- Setup errors from automatic searches (MCP clients reading the v3 response) no longer carry the Serper fallback attempt's provider and `SERPER_API_KEY`; they carry the readiness answer only.
- Docs: the architecture and user guides gave the standalone command line's cooldown steps (1, 5, 25, 60 minutes) for the tools. They now give the windows the tools use and name the file each path keeps.

## [v5.1.8] — 2026-11-08

### Fixed

- A research answer whose third member was still running when the first two formed the quorum was `degraded` with the warning "Execution was limited by its attempt or time budget", although the results were complete; whether that happened depended on milliseconds (MCP clients saw the false warning, and the status was cached with the answer). Every provider attempt now ends for exactly one recorded reason (`answered`, `answered_empty`, `provider_error`, `not_admitted`, `budget_denied`, `deadline`, `superseded_by_winner`, `preempted_after_quorum`, `engine_error`); status, warnings and `fallback_reason` are derived from it alone. A member preempted after the quorum or a hedge loser is `cancelled` with a `cancelled`-class error ("Cancelled: another provider answered first") and `error.details.end_reason`, not "Provider request timed out", and never degrades the response. A member stopped by the research time budget still does. No new wire keys, enum values or schema changes.
- `fallback_reason` was derived in three places and disagreed: when the primary provider was skipped (for example blocked after an authentication failure) and the next one answered, the v3 receipt said `selected_skipped` and the legacy routing block (Hermes JSON) said `selected_failed`. Both now come from one derivation.
- DonSeTch failures say what happened. A hung binary was "Provider execution failed" (`internal`: no retry, no circuit breaker, a 180 s wait on every request); it is now a `timeout` (retried once, then the circuit opens after three failures), and extract rows read "donsetch timed out; try again, or raise its timeout setting". A binary that cannot be started (bare name not on PATH, not executable) is a `config` error with "To fix: hermes config set DONSETCH_BIN /path/to/donsetch" instead of "could not read this page".
- DonSeTch no longer refuses options it cannot apply. A search with `freshness`/`time_range` runs and reports `[Freshness: day | not applied]` as the tool schema promises (it failed with "All providers failed"); `format: html` returns Markdown and says so (`[Format: markdown ...]`, `format_applied`); CLI-only `--images` and unknown search types run as a web search and are listed in `metadata.unsupported_options`.
- `hermes web-search-plus setup --no-jev` now switches an enabled Jev off (it printed "leave Jev disabled" and changed nothing). Without a flag, an enabled Jev is still left alone.
- A failed engine import is retried after 30 seconds instead of staying broken until Hermes restarts, and the tools are not listed while the engine cannot load. The error text says the import is retried and that a restart helps if it persists; the traceback is logged on the first failure only.
- Circuit rows for errors that never block a provider (`internal`, `provider_contract`, `config`) are no longer written; they were never cleared and made the operator console count healthy providers as "open". After one transient failure the receipt says `closed`, as admission does; probe leases carry a token so a stale holder cannot release a newer probe.
- Daily budget reservations record an owner and expire after 600 s; reservations left by a crashed process are reclaimed and counted as used (`orphaned_units`), never refunded, because the provider call may have been billed. After 10 simulated crashes, stuck reservations went from 10 to 0. The state-store migration only adds a table and columns; 5.1.7 databases keep working.
- One answer to "can this provider run?". About thirty places (status, the tools' availability check, setup, the session hint, the engine, the native backend) each had their own rules and disagreed under Hermes. New `wsp_core/readiness.py` gives every provider one state — `ready`, `explicit_only`, `disabled`, `not_configured`, `ignored_source`, `invalid_value` or `scope_error` — with source, reason code, reason and the command that fixes it. It is built on the engine's own credential rules, so status, tool listing and searches cannot disagree any more.
- `setup --keyless-public` and `--preset self-hosted` under Hermes no longer write `keenable.allow_public` into config.json, which Hermes ignores, and no longer print "✓ Enabled". They print `hermes config set KEENABLE_ALLOW_PUBLIC 1`. Before, status said configured, the tools were listed, every search failed with "serper: Missing API key", and running setup again said "Nothing changed". Users who already have the flag in config.json see the problem and the fix at the top of `status`, in the session hint and in tool errors.
- Setup errors name the actual problem: a flag Hermes ignores, a template placeholder key, a private SearXNG URL, a disabled provider. They used to say "setup --preset starter" plus a "serper: Missing API key" line for a provider the user never chose. The v3 response carries the same text, `retryable: false` and `details.how_to_fix`/`readiness`.
- A template placeholder key or a private SearXNG URL no longer counts as configured. The tool stays listed so a call can name the fix; values only in the shared config.json (which may belong to another profile) still keep the tools hidden.
- DonSeTch: config.json `donsetch.binary` and the Hermes Desktop `donsetch_bin` field count as the binary (they were accepted by status and the adapter but refused by the engine). A binary path that does not exist is reported as such instead of "configured".
- Native backend: with only a search key, extract answered "WSP extraction failed for this URL"; it now passes the setup message on.
- `status` keeps every existing JSON key and adds `providers.<p>.state/reason_code/reason/fix/source` and `search_auto_ready`/`extract_auto_ready`.

## [v5.1.7] — 2026-10-30

### Fixed

- Failed extractions say why, per URL: `page not found (HTTP 404)`, `page removed (HTTP 410)`, `the site refused automated access`, `the site could not be reached or timed out`, `<provider> does not support this site`. The reasons are read from Tavily `failed_results`, Exa `statuses`, Parallel `errors`, Linkup `FETCH_TARGET_*` error codes and Firecrawl's page `statusCode`; provider text is matched against known patterns, never copied into the output. A fully failed request used to return `results: []` and "All extraction providers failed". It now returns one row per URL and a summary that names the providers tried and how many were not tried because of the per-request attempt limit.
- A page the site reports as missing (404/410) ends the fallback chain for that URL. Live on 2026-10-30, a 404 cost one Tavily call (0.7 s) instead of three paid calls (Tavily, Exa, Linkup, 2.7 s).
- Extract fallback reaches three providers again: with another provider waiting, each provider gets one try, as in search. The retry of the first provider used to spend one of the three attempt units, so a transient error ended the chain after two providers.
- Firecrawl: a page answering 404 was returned and cached as page content (Firecrawl reports success and sends the site's error page). It is now an error row. Firecrawl's HTTP 403 "we do not support this site" counted as an authentication failure and blocked Firecrawl for five minutes for every URL, with the advice to check the API key. It is now a per-URL failure and Firecrawl stays available.
- Extract titles and URLs are printed on one line. A line break in a page title could make the model see a second, fake result.
- Research lists sources it could not read with the reason and counts only pages actually read in `extracted_url_count`.
- The v3 response of a fully failed extract carries the summary and each URL's reason instead of the generic "Provider returned an invalid response".
- Native backend (`web.extract_backend: wsp`): failed URLs keep the classified reason; search snippets are capped at 1,200 characters like `web_search_plus` (a live Exa snippet had 5,113).

## [v5.1.6] — 2026-10-30

### Fixed

- Search sources no longer expose opaque Google `/goto` links (`google.com/goto?url=…`), which Serper has passed through since Google's mid-2026 change, typically for every result from position 4 on. They are dropped before ranking, deduplication and caching, without contacting Google, so a Serper search usually keeps about three sources. Classic Google `/url` wrappers are decoded locally. JSON metadata reports wrapped/resolved/dropped counts; the Hermes header adds `redirects_dropped=N` when needed. Optional `serper.resolve_redirects=true` tries one GET per wrapped link (one redirect hop, public destinations only, two seconds per link, within the request deadline); in live tests Google redirected only the first wrapped link of a search and served a JavaScript page for the rest, so it is off by default. It sends a request from your machine to Google.

- SerpBase now requests the mobile Google result shape by default (`serpbase.device`, validated as `mobile` or `desktop`), avoiding links reconstructed from truncated desktop breadcrumbs. Canonical `url` overrides `link` when supplied; `source_url` is retained only as provenance. Sanitised mobile/desktop response fixtures and a wire-level WSP User-Agent test cover the integration.
- All search providers drop URLs with control/replacement characters or recognisable mojibake before ranking, observations and caching. Legitimate IRIs and UTF-8 escapes remain supported. `invalid_urls_dropped` metadata survives merges and cache hits; the Hermes header appends one token only when positive.

### Changed

- Automatic security and shopping search now starts with Brave. Serper remains a later fallback: live probes on 2026-10-30 found only about three usable sources after Google `/goto` removal, and its shopping links lead to Google Shopping rather than merchants. Docs and academic searches still start with Exa; custom orders keep their behavior.
- DonSeTch 4.10.3 is now the tested version, following live search and extraction verification; 4.7.0 and newer remain supported. Current status, tests and install examples use 4.10.3.
- Clarified that `MONID_API_KEY` configures `octen`, a search-only, explicit-only provider. `monid` is the access/billing service, not a provider ID; no extra setting is required for explicit Octen search with a key and wallet balance.
- CI now budgets the UTF-8 text returned by the registered Hermes search/extract handlers: 4 KiB for a representative eight-result search, 6 KiB for a 5,000-character page, and 16 KiB per long English extract at the default preview limit (48 KiB for CJK text). Tests retain complete short content and full-text pointers for truncated pages.

## [v5.1.5] — 2026-10-25

### Fixed

- Windows: the DonSeTch stdio MCP session no longer waits on the child's stdout with `select()`. `select()` cannot wait on a pipe on Windows (`WinError 10038`), which failed every donsetch search and extract on Windows with `donsetch: Provider execution failed`. Each session now starts one reader thread when the process starts (mirroring the stderr collector), and JSON-RPC replies are read from that thread's queue, so every call in a batch sees its own response. Thanks to @pompousman for the fix and its regression test (#168).
- DonSeTch handshake: `clientInfo.version` now carries the Web Search Plus version instead of the DonSeTch version it was tested with (#167).
- Tests: `test_engine_result_dict_is_unchanged_by_the_header_facts` no longer fails now and then when two cache hits differ in `cache_age_seconds` by a second.

### Changed

- DonSeTch `TESTED_VERSION` is now 4.10.2 (verified with search and extract; 4.7.0 and newer still work). `docs/DONSETCH.md` explains pointing `DONSETCH_BIN` at the binary rather than a `PATH` wrapper, and how to keep a private DonSeTch install for Web Search Plus so a global `npm i -g donsetch` upgrade does not change it. Thanks to @friday-cp for the WSL2 note (#167).

## [v5.1.4] — 2026-10-20

### Fixed

- The `donsetch` provider works with DonSeTch 4.7.1 and newer again (it failed every search with `donsetch_search_contract_failed` and parked the provider on a cooldown). Since 4.7.1 DonSeTch folds results for unrecognized MCP clients into `content` with a leading `[meta] {json}` line and drops `structuredContent`, which the adapter reads. The adapter now starts DonSeTch with `DONSETCH_MCP__TEXT_ONLY=false` (upstream's documented opt-in; it always wins over a profile value) and, if a folded result arrives anyway, reads the leading `[meta]` JSON object (strict: it must be an object with a boolean `ok`; otherwise the contract error stays). Verified with search and extract against DonSeTch 4.7.0 and 4.10.1. Thanks to @friday-cp for the detailed report and analysis (#164).
- When the only configured provider is explicit-only (for example DonSeTch, which stays out of automatic routing by default), an automatic search or extraction no longer says "No configured search provider is available". It names the provider and both ways to use it: `provider="donsetch"`, or `hermes web-search-plus config set-auto-allow donsetch on`. Before, the model told the user DonSeTch was not set up. New `error_type` `explicit_only_provider_configured`.
- Tests: a leftover pre-5.1 `.env` next to the checkout (for example in a live install) no longer makes 33 unrelated tests fail through the legacy-`.env` detection.

### Changed

- DonSeTch `TESTED_VERSION` is now 4.10.1 (was 4.7.0); 4.7.0 and newer are documented as supported. Real 4.7.0 and 4.10.1 results are stored as test fixtures.

## [v5.1.3] — 2026-10-20

### Fixed

- Upgrading from 5.0 no longer loses the provider key silently. A `.env` in the plugin folder or in `~/.hermes/plugins/` is still not read under Hermes (and is never opened), but `status` and `setup` now say so with the file's folder and the exact `hermes config set <KEY_NAME> <key>` command, `status --json` lists the files in the new field `legacy_env_files`, and the load log warns once. While no key is configured and such a file exists, `web_search_plus` and `web_extract_plus` stay available and answer with these steps instead of disappearing. Without a leftover `.env` nothing changes. The MCP server and standalone CLI still read `.env` files.

### Changed

- The `web_search_plus` tool description no longer tells the model to prefer Hermes' `web_search`; it describes web search through your configured providers and keeps the routing facts.
- `status` and `setup` (and `status --json`, new field `native_backend_hint`) explain how to route Hermes' own `web_search`/`web_extract` through your Web Search Plus keys (`hermes config set web.search_backend wsp`, and `web.extract_backend wsp` only when one of your keys can extract pages) when a provider is configured and the native backend is not selected. With search-only keys (e.g. Brave) it also tells you to keep extraction with Hermes (`hermes config set web.extract_backend exa`), because with search on `wsp` and no extract backend set, Hermes picks `wsp` for extraction too and every `web_extract` fails. `status` warns about that setup and about `web.extract_backend wsp` without an extraction provider (every extract fails and Hermes' keyless rescue sends the URL to anonymous services). `status --json` adds `hermes_native.extract_backend_set`. After the keys are moved into the profile, the old-`.env` notice says the file can be deleted. Nothing is written to your Hermes config.

## [v5.1.2] — 2026-10-18

### Fixed

- Search output: lines of a multi-line snippet or source summary are now indented like the URL line, and empty lines inside them are dropped, so page text such as `2. Install the build` no longer looks like the next result (or lets a page fake one). Line breaks inside a title or URL become spaces. Single-line snippets are unchanged. A golden test now freezes the search and extract text layout.

- Extraction answers every requested URL: URLs past the per-call limit (`bounded_context.max_urls`, default 10) now get their own `not tried: limit of 10 URLs per call reached` row instead of disappearing from the tool, RPC and native output.

- Batch extraction no longer throws away pages it already fetched when the provider hits a rate limit, runs out of credits or rejects the key partway through (seen with Firecrawl's free plan; Linkup, Serper and Keenable work the same way). WSP keeps those pages and stops calling that provider for the rest of the batch. The URL that hit the error and the URLs not yet tried get an error that names the cause, e.g. `not tried: provider rate limit reached`. Only those URLs go to the next provider. The attempt is reported as `partial`, keeps the error in its receipt and opens the circuit, so automatic routing backs off. Partial results are not cached. If the error comes on the first URL, the attempt fails as before. Serper and Keenable now report these errors to the circuit breaker; before, a 429 turned into a per-URL error on every URL. When the DonSeTch session fails partway through a batch, pages already fetched are kept.

- `status` and `status --json` (new field `ignored_file_settings`) now say when `config.json` sets `<provider>.allow_public` (e.g. `keenable.allow_public`) or a SearXNG URL under Hermes, where both are ignored, and name the profile setting to use instead (`KEENABLE_ALLOW_PUBLIC`, `SEARXNG_INSTANCE_URL`). The URL itself is never printed. The user guide explains this too.

### Added

- The search header now ends with machine-readable `key=value` bits for apps that parse the text: `results=N` (results shown, also `results=0` on an empty call), `elapsed_ms=N` (time of this call; a cache hit reports its own time) and `fallback_from=a,b` (providers tried before the serving one, only when a fallback happened). Research mode adds `providers=a,b,c` and `pages=N`. Existing bits keep their wording and order; values are single tokens. The JSON, RPC and native outputs are unchanged.
- A cache hit keeps how the entry was routed: `[Provider: keenable | cached 7s ago | auto-routed | low confidence | intent_general | results=5 | elapsed_ms=3]`. Entries cached before this version show no routing bits.

## [v5.1.1] — 2026-10-15

### Security

- Under Hermes, `api_key`/`apiKey` in `config.json` is ignored; provider keys come only from the active Hermes profile (`hermes config set <PROVIDER>_API_KEY …`). A warning is logged once, and `hermes web-search-plus status` and `setup` name the affected provider without showing the value. DonSeTch no longer runs a `config.json` `api_key` as its binary path under Hermes (`donsetch.binary` and `DONSETCH_BIN` still work), and its child process gets `DONSETCH_*` values from the active profile. MCP, OpenClaw and the standalone CLI are unchanged.
- `status --json`, `config show --json`, `config … --dry-run` and the status routing block show secret fields only as `set` or `not set`, on every host. This now covers whole sub-objects under a secret name, hyphenated names (`api-key`, `x-api-key`) and `key`, `*_key`, `api_keys`, `auth`. A SearXNG URL shows without user, password and query. Dry-run prints only the settings it would change.
- The native `wsp` backend marks URLs it refused on purpose (private or internal addresses, blocked names, unresolvable hosts, non-HTTP schemes such as `file:`, `ftp:`, `gopher:`, URLs without a host) with Hermes' `blocked_by_policy`, so Hermes' keyless rescue does not forward them to third-party services. The mark holds when the other URLs of the batch fail, time out or come back unmatched, and for upper-case schemes and surrounding spaces. `hermes web-search-plus status` and `setup.py fastpath` show whether the native backend is selected and whether Hermes' `web.keyless_rescue` is on, with the command to turn it off. `docs/NATIVE_BACKEND.md` explains the rescue, including that failed searches are always eligible for it.
- The search cache is keyed by the credentials that produced a result. On a multi-profile gateway a profile no longer gets cached results from a provider key or SearXNG instance it does not have.
- The active profile's `SEARXNG_INSTANCE_URL` and `KEENABLE_ALLOW_PUBLIC` take precedence over the shared `config.json`.
- The circuit state in `state.sqlite3`, SearXNG error messages, `provider_health.json` and result metadata keep only the SearXNG origin (scheme, host, port), never user, password, path or query. Existing state files are not rewritten.
- If Hermes' `agent.secret_scope` exists but fails to import, the plugin logs a warning and keeps file keys blocked instead of falling back to `config.json` and the process environment. Only a Hermes build without the module counts as an older Hermes.

### Fixed

- No provider request starts after the request deadline. Batch extraction (Firecrawl, Linkup, Serper, Keenable, DonSeTch) keeps pages it already fetched and marks the rest `not tried: request ran out of time`; a DonSeTch fetch that runs past the deadline no longer drops the pages fetched before it. Socket timeouts shrink to the time left. Octen, TinyFish and DonSeTch respect the per-attempt timeout cap. Research passes its deadline to every member and to its source extraction, and keeps a short grace (5 % of the budget, at least 0.5 s) to collect pages that extraction already returned.
- A request that runs out of its own time no longer counts against the provider: it opens no circuit, records no latency sample and, when no request was sent, uses no budget unit. A retry starts only with at least 1 s left; the Brave pacer does not wait past the deadline; You.com and SearXNG report a deadline stop as such instead of "timed out after 30s"; a batch where every URL was not tried reports a timeout instead of an invalid provider response.
- Brave's per-second 429 retry moved from the adapter to the attempt engine, so it respects the deadline and shows as its own try in receipts. With automatic routing and another candidate left, a Brave 429 falls back to the next provider instead of waiting; as the only candidate, the engine waits and retries once.
- The per-request provider-attempt budget is enforced even when the SQLite state store is unavailable; a configured daily provider-call limit fails closed when the ledger cannot be read. The state store re-probes SQLite 30 s after an I/O error instead of staying disabled.
- A budget-blocked call returns its half-open probe lease; a half-open retry no longer blocks itself; a retry stopped after a paid try keeps that try in the receipt as failed; the last-resort probe keeps the circuit's failure history until the probe succeeds. A probe that ends without a verdict on the provider (invalid request, internal or contract error, secret-scope refusal) releases its lease at once instead of blocking the provider for 60 s, and Ctrl-C/`SystemExit` are re-raised after accounting.
- Extract returns exactly one result per requested URL, in request order, also in the v3 response when several providers served the batch. URLs that share a canonical form (`?ref=1` / `?ref=2`) are no longer collapsed, a result that cannot be matched to a requested URL is no longer assigned to the first open one (the URL stays open for fallback), and the native backend matches rewritten URLs (trailing slash, IDN, redirect with `sourceURL`) instead of reporting "no matching result".
- Extract keeps content the provider returned under a rewritten URL (`http` → `https`, other percent-encoding, redirect to another host) as 5.1.0 did, instead of discarding it and paying a second provider. URL-wise adapters report the requested URL on redirected items. A provider whose items match no requested URL is listed in `fallback_errors`, and `unmatched_results` is kept in the error payload.
- When a fallback provider serves the pages, the header, `routing.provider`, `fallback_used`, the receipt and the cache name that provider, not an earlier one that returned only unrelated items.
- A `jev.api_key` in `config.json` is ignored with a warning instead of discarding every routing setting in the file.
- `hermes web-search-plus status` reads `web.keyless_rescue` from the active profile and gives the same answer with and without PyYAML (`0`, empty, `'false'`, flow style).
- `web_extract_plus` accepts provider names in any letter case; unknown or search-only names return a clean error.
- The native backend reads Hermes' web settings through the public `hermes_cli.config` API, so `hermes plugins validate` no longer warns about a private import.
- The test suite runs from any checkout directory name.

### Changed

- Provider SDK: `RequestDeadlineExceeded`, `deadline_passed()`, `dispatch_timeout(timeout)` and `remaining_seconds()` are public, for providers with their own transport (see `docs/PROVIDER_SDK.md`).
- `status --json` adds `ignored_file_keys` and `hermes_native`. A partial extraction warning carries `details.unmatched_count`, and extract payloads carry `unmatched_results` for items that answered no requested URL. Research files its source extraction under the child budget scope `{scope}:extract`.

## [v5.1.0] — 2026-10-12

### Breaking changes

- **Provider keys come through Hermes only** (Hermes plugin catalog rule 11). Under Hermes, Web Search Plus reads provider keys and per-profile settings (`*_API_KEY`, `SEARXNG_INSTANCE_URL`, `SEARXNG_ALLOW_PRIVATE`, `KEENABLE_ALLOW_PUBLIC`, `DONSETCH_BIN`, `TYPESAFE_API_KEY`) with Hermes' profile-scoped `get_secret` and no longer loads `.env` files itself. Keys kept only in the plugin directory's `.env` or `~/.hermes/plugins/.env` are no longer seen: store them in your profile with `hermes config set NAME <key>` or in Hermes Desktop (Settings > Plugins > Web Search Plus). A new or changed key applies from the next message on the gateway; in the interactive CLI run `/reload` first. To switch a provider off, set its key to an empty value: a removed line (`hermes config unset`) of a key Hermes does not know by name stays active until Hermes restarts.
- **Setup runs inside Hermes.** `hermes web-search-plus status|setup` show which keys the active profile sees. Setup no longer asks for keys or writes `.env` files; it prints `hermes config set <NAME> <key>` for each missing provider and still writes routing preferences, keyless opt-ins and the Jev switch to `plugins/config.json`. `python3 setup.py status|setup|bench` now exit with a pointer to the Hermes command; `setup.py list|fastpath|config …|new-provider` are unchanged.
- **Jev reads `TYPESAFE_API_KEY` only.** `TYPESAFE_API_KEY_FILE`, `--jev-key-file` and `jev.api_key_file` are ignored (old configs still load).
- The standalone `python search.py` no longer reads `.env` files; export the variables first (for example `set -a; . ~/.hermes/.env; set +a`).

### Changed

- On a multiplexing Hermes gateway each profile sees only its own keys, including in fallback and research worker threads. A read without a profile scope is reported as Hermes' own error instead of "no provider configured".
- Hermes Desktop settings gain a TypeSafe key field and a DonSeTch binary path field.
- Hermes builds without `agent.secret_scope` fall back to the process environment.

### Fixed

- Key hints in `status`, `setup` and provider errors say when a new key applies (next gateway message, `/reload` in the CLI) instead of `/reset`, which does not reload keys.
- Research mode names why a provider was skipped, for example "Out of credits or quota at its last call", instead of "Provider attempt did not return a payload".
- Brave queries are shortened only past Brave's documented limit of 600 characters and 75 words. 5.0.1 used 400 characters and 50 words and cut queries Brave would have accepted.

## [v5.0.1] — 2026-10-10

### Fixed

- Searches containing words such as "synthesizer", "photosynthesize" or "verify the claim" no longer fail with Exa, Tavily or Linkup. The source-only filter now checks only what Web Search Plus itself sends (answer fields, Tavily `include_answer`, Linkup `outputType`, Exa deep types), not your query text. Docs queries that should go to Exa no longer fall through to another provider.
- One bad URL no longer sinks an extraction batch. A blocked, unresolvable or failing URL gets its own error line and the other URLs are still extracted; error messages no longer reveal internal IP addresses. URLs that fail or come back empty are retried on the next extraction provider, pages already fetched are kept and results stay in the requested order. Firecrawl and Linkup no longer throw away pages they already fetched when one URL in the batch fails, and Exa reports URLs it could not fetch instead of dropping them.
- Empty or blank pages no longer count as a successful extraction and are no longer cached for an hour. Only results that cover every requested URL are cached.
- The extract footer no longer says "original 60000 chars … Full cleaned text stored" for long pages. It reports the page's real length and points `read_file` at the file that really holds the full cleaned text, with correct offsets; if no full text was stored, it says only the shown part is available. Research source summaries report the real page length, and the Hermes native extract marks cut pages (`truncated`, `original_content_length`, `full_text_path`). Stored full-text files with Windows line endings pass the integrity check.
- A successful search with no hits now says so ("No results found for this query. Do not invent sources or facts; …") instead of returning only the provider line.
- A rate-limit answer with a long `Retry-After` (for example 3600 s) no longer makes a call wait for it: waits are capped at 30 s, and a longer one skips the retry and leaves the provider rate-limited. Retries without `Retry-After` pause briefly (1 s, then 3 s) instead of firing at once. Values such as `inf` or `1e999` no longer crash the attempt, and a `Retry-After` keeps a provider blocked for at most one hour.
- The tool's time limit now reaches the engine as the request deadline, so no provider attempt or retry starts after the tool has given up. The deadline does not change cache keys.
- Long queries no longer fail at Brave, which accepts at most 400 characters and 50 words including the `site:` operators that domain filters add. Web Search Plus shortens the free text at a word boundary, keeps the operators and says so in the output (`[Query shortened for brave: …]`, `metadata.query_truncated`). The 2,000-character cap now applies in the engine, so the Hermes native backend is capped too. A provider answering 422, 413 or 414 (or 400 at Brave) reads "Query rejected … it may be too long" instead of "Provider execution failed".
- Turning off automatic routing (for example in Hermes Desktop) without a default provider no longer makes every search fail with provider "None"; the configured provider order is used until you set `default_provider`.
- A SearXNG URL on a private or LAN address without `SEARXNG_ALLOW_PRIVATE=1` no longer breaks every automatic search. SearXNG is skipped, other providers keep working, and `provider="searxng"` still explains how to allow it. The address is checked once per process instead of on every search.
- Hermes no longer hides `web_search_plus` and `web_extract_plus` when the only keys are in config.json or the SearXNG URL comes from config.json or Hermes Desktop; the availability check reads the same configuration as the tools. `/web-search-plus-setup` reports those keys too.

### Changed

- The tool descriptions start with a short first sentence, which is what Hermes Tool Search shows in its catalog. The `web_extract_plus` description lists the real default order (Tavily, Exa, Linkup, Parallel, Firecrawl, You.com, Keenable, Serper).

## [v5.0.0] — 2026-10-09

### Breaking changes

- **Automatic routing picks providers by query type.** Brave goes first for general, news, local and community queries, Exa for docs and academic, Serper for security and shopping. In a 294-query test mix with every provider configured, Brave answered 62 % of automatic searches (4.3.5: 14 %), Exa 23 %, Serper 15 % (4.3.5: 27 %); You.com, Firecrawl, Tavily and Parallel are no longer picked first. With a Brave key, expect noticeably more Brave usage. To keep your own order instead, run `setup.py config set-order <providers>` or choose it in `setup.py setup`. `provider_priority` still orders the fallback chain; a config that still holds the 4.x default list gets the new order, unless you chose it as your own order (`order: custom`).
- **Engine modules moved into `wsp_core/`.** Code that did `import search` or `import routing` imports from `wsp_core` instead. The tools, `setup.py`, config.json, `.env` and `python search.py` are unchanged. The Operator Console starts with `python3 -m wsp_core.ui` instead of `python3 ui.py`.
- **Without a configured language, a clearly detected query language is sent to the provider.** A German query is searched in German with a German-speaking country, a French one in French. Queries without a clear language still go out as English. Set `defaults.locale.language` to keep one language for every query.
- **`setup.py setup` asks for the starter providers only** (Brave, Serper, Exa, Linkup). Use `--preset all` for the old walk through every provider. The `starter` and `lean` presets now start with Brave instead of You.com.
- **Removed:** the heuristic router and its settings (`adaptive_routing` and `confidence_threshold` are accepted and ignored), shadow routing, the subprocess fallback (`WSP_FORCE_SUBPROCESS`), reading the pre-v3 JSON search cache from the tools, and Perplexity. Details under Removed.

### Changed

- Community queries (forums, Reddit, reviews) go to Brave first (4.3.5 sent most of them to Firecrawl or Serper). On 36 live community queries Brave and Serper both found the expected source equally often; Brave answered in 640 ms instead of 1,067 ms (median) and 733 ms instead of 1,686 ms (p90).
- A search fetches up to five extra results (at most 20). Spam removal and the two-results-per-domain cap run on the larger list, then it is cut back to the requested count. Before, the cap only reordered the five results it had, and 56 of 294 live answers still held three or more results from one domain; now 44 do. The extra results only fill freed slots and never move ahead of the provider's own top results.
- The site of the vendor or project a query names ranks first in docs, security and news results: nginx.org for "nginx proxy_pass", ivanti.com for an Ivanti advisory, react.dev for "React useEffect". It ranks ahead of generic hosts such as github.com and readthedocs.io, may fill more than two slots, and one extra result from it may take the last slot when the provider returned none. Only the registrable name counts, so `typescript.website` or `injection.readthedocs.io` do not.
- In docs, security, academic and news results, an extra result replaces Facebook, Instagram, LinkedIn, TikTok, Pinterest and Threads pages. Local results keep them. In the 294 live queries, non-local answers with such a page drop from 12 to 2.
- Security queries rank CISA, BSI, CERT-FR, NCSC, MSRC, OWASP and FIRST as authorities; `security.stackexchange.com` counts as a forum.
- Copies of the Python documentation (`pythonlang.de`, `pythonlang.net`, `domainunion.de`) are filtered as spam.
- When `setup.py setup` ends without a search key and runs in a terminal, it asks whether to start with Keenable's keyless public tier (default no) and says that queries and fetched URLs then go to an unauthenticated public service; keys added later take over automatically. A non-interactive run only prints the `--keyless-public` hint, and search keys in the shell environment count as configured. The status dashboard points to `--keyless-public` and to DonSeTch as the local keyless option.
- DonSeTch 4.7.0 is the tested version (was 4.2.9); it stays optional, separately installed and explicit-only. A failed DonSeTch fetch keeps its error code, kind and next action (for example `guard.ssrf` with "pass a public http(s) URL") instead of a bare `donsetch_fetch_failed`.
- **Your own search order.** `auto_routing.order: "custom"` makes `provider_priority` the order for every query, without the per-intent table. Set it with `setup.py config set-order exa,serper,brave` (`set-order auto` switches back), in `setup.py setup` when two or more search providers have keys, or with the Hermes Desktop field "Provider order". `setup.py status` shows the order in effect, including one set in Hermes Desktop, and names the settings that came from there. Default stays `measured`.
- An empty provider account is reported as such. A 402, or a 400, 403 or 429 whose body says the account has no funds (Linkup's `INSUFFICIENT_FUNDS_CREDITS`, Serper's "Not enough credits", also gzip-encoded), is classified as quota, not as a short rate limit; the provider's real status stays in `http_status`. A 429 with `Retry-After` or a rate-limit reset header is always a rate limit, and "quota exceeded" alone does not count as an empty account. The search error text now lists each failed provider with its reason instead of only "All providers failed"; an empty account reads "Out of credits: the provider account has no funds left; top it up or remove its key", and while the provider stays blocked (up to an hour) later searches say so in words instead of `quota_blocked`.
- Setup warns when the SearXNG URL is local or private and points to `SEARXNG_ALLOW_PRIVATE=1`.
- `setup.py status` names the query types whose first provider has no key, for example `academic, docs would use Exa (EXA_API_KEY missing)`.
- Brave calls are spaced to the per-second limit Brave reports in its rate-limit headers (at most 2 s wait), and a 429 is retried once. Plans without a per-second limit are not slowed down.
- Brave results carry one extra snippet per result instead of two, which shortens Brave answers.
- `include_domains` and `exclude_domains` now work on Brave, Serper, SerpBase and You.com, which have no domain-filter field and ignored them (also in 4.3.5). They are added to the query as `site:` operators joined with OR and as `-site:` operators, at most 10 each. Each list may be a list or one string separated by commas or spaces. A URL is reduced to its host (port and path dropped), `www.` and a trailing dot are removed, international names become punycode, and `.gov` or `*.ac.uk` filter by suffix; anything else is skipped. If `include_domains` has no usable entry, the search fails with an error instead of running unrestricted. A host in both lists is excluded. A query that already contains a `site:` operator keeps its own include filter (`-site:` does not count). Firecrawl, which already took the filters as operators, uses the same validation and now also joins several include domains with OR (it used AND, which found nothing). Tavily gets the same validation for its own domain fields. It cannot filter by a public suffix (`.gov`, `*.ac.uk`; `*.example.com` works), so an explicit Tavily search with one fails with an error that names the providers that can, and automatic search skips Tavily for such a filter.
- Transient errors and timeouts block a provider only after three failures in a row instead of one (a successful call resets the count); auth, quota and rate-limit errors still block at once. When open circuits exclude every candidate, the first one still gets one probe.
- Operator receipts are appended to the journal instead of rewriting the whole file on every search; the full compaction still runs when a retention limit would be crossed. An append cut short (disk full) is rolled back, and a torn last line from an earlier interruption is dropped instead of leaving the journal unwritable.
- **Automatic routing is rebuilt on measurements.** A query's intent (`wsp_core/intents.py`: academic, community, docs, general, local, news, security, shopping) picks the first provider: Exa for academic and docs queries, Serper for security and shopping, Brave for everything else, each falling back through Brave, Serper, Exa, Tavily and then `provider_priority` when not configured. On the 60 recorded queries nDCG@5 rises from 0.672 to 0.703 and latency p50/p95 drops from 1519/3313 ms to 1186/1870 ms; finer per-intent tables did not hold up under leave-one-out. Most automatic searches now go to Brave instead of Serper, Tavily or You.com, which changes which API quota is used. `provider_priority` orders the fallback chain as before; its default now starts with Brave, Serper, Exa, Tavily, and a config that still holds the 4.x default list gets the new order. Routing metadata: `analysis_summary.routing_class` is now the intent name, `reason` is `intent_<name>`, `no_signals_matched` or (with `order: custom`) `custom_order`, `scores` is empty, `routing_policy` is `routing-v3`; `--explain-routing` shows the intent, its signals and the candidate order. Intent-based extras follow the intents: authority reranking for docs and security queries, and a 300 s cache cap for news and security queries.
- The tool output shows at most the first 1,200 characters of a result snippet, cut at a word boundary when that keeps at least 600 characters and otherwise at 1,200 (CJK text, long URLs), and marked `[TRUNCATED: showing first N of M characters]`; a snippet only slightly over the limit is shown whole; the payload keeps the whole snippet. Exa highlights and Tavily content often ran to several thousand characters per result. On the recorded queries output tokens drop from 1056 to 800 per normal search (p95 3328 -> 1487) and from 2441 to 1405 per research answer; a judge rated the cut snippets useful in all 60 sampled cases (mean grade 2.70 vs 2.92 for the full text).
- One query-language detector (`detect_query_language`) replaces two; routing decisions are unchanged (compared on about 6,300 queries). It also recognises Japanese (kana), Russian and Arabic script. `language: "auto"` works per call (tool parameter, `--language auto`) as well as in `defaults.locale.language`: a confidently detected query language is sent to the provider, otherwise no language parameter at all. Before, a per-call `auto` reached providers literally (`hl=auto`), and the config value sent `en` when unsure. Without `auto` and without a configured language, see Breaking changes.
- Search cache keys ignore letter case, repeated whitespace and the Unicode form of the query, in the v3 response cache and the CLI's cache, so `Best  NAS 2026` and `best nas 2026` share one entry; the answer still shows the caller's own query. Extraction keys are unchanged. After upgrading, queries with capitals or extra spaces miss the cache once. Queries the router labels news or security are cached for at most 300 s; the recency and freshness caps still apply, and the label only ever lowers the TTL.
- Search results show their publication date on the title line as `[published YYYY-MM-DD]` (UTC). It is read from whichever field the provider uses (`date`, `age`, `page_age`, `published_date`, `publish_date`, `publishedDate`, `published_at`) and parsed from ISO, RFC 2822, `Jan 5, 2026` or relative forms such as `3 days ago`; dates before 1990 or more than a day in the future are not shown. Brave's `page_age` and Tavily's `published_date` are no longer dropped. The date is shown on cache hits too. In v3 observations, `published_at.raw` now also reads `publish_date`, `publishedDate`, `page_age` and `age`, so Parallel and Brave results carry a `published_at` object where it was null.
- Research mode fuses the provider result lists with reciprocal rank fusion (k = 60) instead of listing the first provider's results and appending the rest. A page found by several providers ranks higher and is shown once, from the provider that ranked it best; the result lists those providers in a new `providers` field. Each extracted source gets up to two query-ranked passages of at most 300 characters (`source_summaries[].passages`, with `text`, `start` and `end` offsets into the content), shown on one line in the tool output instead of one 500-character excerpt. On the 26 recorded research queries: nDCG@5 0.678 -> 0.694, providers in the top 5 1.0 -> 2.0, about 2400 instead of 1900 output tokens. A judge rated the two passages more useful than the old excerpt on 53 sources (75% vs 60% rated useful).
- One URL normalisation (`wsp_core/urls.py`) replaces six: result dedup, research merging, diversity scoring and the v3 observation value `url.canonical` now treat `www.`, `m.` and `amp.` hosts, AMP paths and markers, `srsltid` and the other tracking parameters, default ports, fragments, a trailing slash and `http`/`https` the same way. Parameters that identify a page (`watch?v=`) still count. On the recorded evaluation results this finds 8 more duplicate pages among 941 (all Google `srsltid` shopping links). v3 consumers: `url.canonical` values are more normalised than before (the field is unchanged).
- Automatic search falls back faster and on empty answers. The next provider starts when the current one fails, answers with no results, or is slower than its usual (p75) latency, at least 2.5 s; the first non-empty answer wins. A fallback that wins this way is a normal answer (`status: ok`); the provider it beat is listed as `cancelled` in `provider_attempts`. While a fallback exists, a provider gets one try with a 10 s socket timeout instead of two tries with 30 s. Replayed on the recorded evaluation set: with the first-choice provider hanging, p95 latency drops from 31.8 s to 3.6 s; with it answering empty, empty answers drop from 27 of 60 to 0 (nDCG@5 0.373 -> 0.688); without faults, results and p95 are unchanged and the slowest answer drops from 6.5 s to 3.9 s. Configurable via `v3.hedge_min_delay_seconds` and `v3.attempt_timeout_seconds`.
- Less work in the v3 state store per search. The schema is set up once per process and database file instead of on every search (again if the file is deleted or replaced); circuit admission reads the five circuit buckets with one query instead of five; the per-request attempt budget is kept in memory for the request instead of adding a row to `state.sqlite3` on every search. The daily provider-call budget (`budget_preflight.max_daily_provider_calls`) stays in SQLite as before. WSP's own cost per search with zero-latency providers: normal p50 15.5 -> 5.1 ms (p95 23.3 -> 6.2 ms), research p50 17-18 -> 10.5-13.5 ms.
- The plugin calls the engine directly. Search options come from `default_search_args(config)` instead of building and running the 66-option CLI parser on every call (twice per normal search, up to five times in research mode). The subprocess fallback is gone: `WSP_FORCE_SUBPROCESS` no longer has an effect, and if the engine cannot be imported the tools return an error instead of starting `search.py`. The `bench`, `extract-bench` and `state-migrate` modules load only when those commands run. WSP's own cost per search with zero-latency providers: p50 16.5-17.8 ms -> 15.3-15.4 ms; engine import 62-72 ms -> 42-45 ms.
- The engine moved into the package `wsp_core/` and its modules import each other relatively, so Hermes loads it as `hermes_plugins.<slug>.wsp_core`. The plugin no longer edits `sys.path` or swaps 15 top-level module names in and out of `sys.modules` while it imports; after loading, none of the engine modules exist as top-level names (4.3.5 left 26 behind, such as `contract_v3` and `cache_v3`). Code that did `import search` or `import routing` imports from `wsp_core` instead. Unchanged: the `web_search_plus` and `web_extract_plus` tools, the `wsp` backend, `wsp_sdk` and `providers.d`, the `setup.py` commands, config.json and `.env`, and `python search.py`. Default file locations (cache, state, config.json, `.env`) did not move.

### Removed

- The heuristic router (about 900 lines: `QueryAnalyzer`, 20 routing classes, per-class and per-language provider boosts, the tie-breaker and adaptive performance adjustments), including the terms tuned to single test queries (`graz`, `sturm`, `lask`, `hifi team`) and hard-coded years. `auto_routing.adaptive_routing` is still accepted and has no effect. Recency detection counts the current and next year instead of a fixed list.
- A v3 search no longer reads the pre-v3 JSON search cache. Repeated `web_search_plus` calls are answered from the v3 response cache only, so entries written by 2.x or by `python search.py` are not served to the tools; `python search.py` still reads and writes its own entries. The files stay on disk until `--clear-cache`. `CapabilityAdapter.legacy_cache_lookup` and `peek_legacy_search` are gone, and responses no longer report `cache_status.source_contract_version: "2.x"` (the schema still allows the value).
- The compatibility shims in `wsp_core/search.py` (about 310 lines): the 22 provider wrappers, the `_sync_*` functions that copied monkeypatched names into the providers, routing and extract modules before every call, the re-exported helpers and `get_compatibility_shim_policy()`. Provider dispatch now resolves `search_<provider>`/`extract_<provider>` on `wsp_core.providers`. Code or tests that patched `search.search_serper` or `search.make_request` patch `wsp_core.providers`; extract orchestration lives in `wsp_core.extract`, routing key lookups in `wsp_core.routing`. The Provider SDK adapter signature is unchanged.
- Routing: the unused direct-answer signal table (17 patterns evaluated on every query, never scored), the no-op URL override branch, the `shopping_at` boost no rule could emit, and the `below_threshold` flag in routing metadata, which nothing read. Routing decisions are unchanged (behaviour lock). `auto_routing.confidence_threshold` is still accepted in config.json and by `setup.py`, but has no effect.
- The unused source-independence estimator module is gone. The wire warning `wsp.independence.method_degraded` stays in the published contract.
- Shadow routing is gone. `routing_receipt.shadow_observation` stays on every response and is always null. `routing.policy_mode: "shadow"` in config is accepted and treated as classic. `WSP_ROUTING_CLASSIC_ONLY` is still accepted and does nothing.
- Perplexity and Kilo-Perplexity: the two rejection records, `search_perplexity` and their config sections. They had no working endpoint since 4.0. Configs that still mention them load unchanged: the IDs are dropped silently, and a default or fallback provider set to one of them uses the normal default.

### Fixed

- Brave only gets language codes from its own list: `pt` becomes `pt-br` (country BR) or `pt-pt`, `zh` becomes `zh-hans` or `zh-hant`, and other unknown codes are left out. Before, such a code made Brave reject the request.
- `python search.py --clear-cache` and `--cache-stats` now include the v3 response cache (`v3_response_cleared`, `v3_response`), which is the cache the tools answer repeats from. Before, both only covered the legacy cache, so the tools' cache could not be cleared from the CLI.
- Automatic search runs the intent reranker (authority rules for official docs, security advisories, vendor releases, policy PDFs and earnings) with the routing class it planned. The v3 engine runs each provider attempt as a fixed-provider search, so the reranker always saw the class `general`, which has no rules, and changed nothing. On the 60 recorded normal-mode queries it now reorders 2 result lists; nDCG@5 stays 0.672 (one list better, one slightly worse).
- The quality report (`quality_report: true`) of an automatic search shows the routing decision. It showed `unknown confidence`, no routing class and no authority signals for every auto-routed search, while the provider line above it said `low confidence`.
- Missing-key guidance in v3 errors is rebuilt from the provider registry for WSP's own missing-key error only. Before, any configuration error whose text had the same JSON shape could place its own setup steps in the response, and a message ending in a newline passed the shape check.
- Template values in `.env` (`your-key-here`, `<api-key>`, `xxxx`, `changeme`, `TODO` and similar) are treated as unset, so a copied example file no longer makes a provider look configured.
- The search tool clamps `count` to 1..20 (0, negative or unparsable values reached the provider as a billed call that returned nothing), accepts provider names in any letter case, and answers an unknown provider with an error naming the valid ones instead of "All providers failed". Queries longer than 2,000 characters are cut before the search.
- A search that every provider answered with no results is no longer cached. The empty answer was served for the whole cache lifetime (an hour by default), so repeats never reached a provider.
- Perplexity and Kilo Code API keys no longer make search appear configured in tool availability checks or setup status.

### Tests

- Tests run without provider keys: a conftest fixture removes every provider key and keyless opt-in variable, so a test that misses a fake cannot reach a real provider with the developer's own keys.
- Behaviour lock: routing decisions for 294 queries and tool output for 90 search, research and extract cases are frozen from v4.3.5 (`tests/test_behaviour_lock.py`). Refactors must reproduce them; deliberate behaviour changes regenerate the lock so the diff is reviewed.
- The behaviour lock runs the same behind an HTTP proxy (the worker drops proxy variables), and every lock case has a unique id.

## [v4.3.5] — 2026-10-08

### Fixed

- Result dedup keeps query parameters that identify a page (`youtube.com/watch?v=…`, `news.ycombinator.com/item?id=…`) and removes only tracking parameters (`utm_*`, `fbclid`, `gclid`, `ref` and the other names in `TRACKING_PARAMETER_NAMES`). Different videos or threads were merged into one result.
- Missing-key guidance survives the v3 error classification. `ErrorV3` for a missing key or SearXNG URL now carries `Missing API key for <provider>` and `details.env_var` / `details.how_to_fix` / `details.setup_required` instead of the generic `Provider configuration is invalid`. Only WSP's own guidance in its exact shape is passed through; other configuration error text stays redacted.
- Engine-owned extract without a key raises the same setup guidance as search instead of a bare `missing API key` error.

## [v4.3.4] — 2026-10-07

### Fixed

- First run without keys: `setup.py status` no longer reports `ready` when no search provider is configured. The profile check moves to `policy_ready`.
- Status counts keys and keyless opt-ins stored in the plugin config, not only `.env`.
- Search and extract with no configured provider fail with `error_type: provider_setup_required`, the setup command for the matching preset, and that preset's env vars.
- An explicitly requested provider without a key fails with `requested_provider_not_configured` and `setup.py setup <provider>`, even when other providers are configured.
- Missing-key hints point to `setup.py setup <provider>` and the profile `.env` instead of inline keys in `config.json`.
- `search.py --extract-urls` exits 1 and writes to stderr when no URL returned content.
- The status dashboard shows `--preset starter` and the reload hint only when they apply; commands use `python3`.
- Setup presets are defined once in `provider_registry.py` and shared by the wizard and error guidance.
- DonSeTch: closing a session lets the stderr reader finish before the pipe is closed, so the sanitized stderr excerpt is no longer lost and the reader thread no longer raises `ValueError`.

## [v4.3.3] — 2026-10-01

### Fixed

- Extract converts internationalized hostnames (`müller.de`, `straße.de`, `例え.jp`) to punycode and validates and fetches the converted URL, instead of rejecting them as 4.3.2 did. Labels that mix scripts, use compatibility characters (fullwidth forms, dot variants) or are invalid IDNA are still rejected.
- Documentation: the same-origin redirect rule applies to the HTTP client that calls provider APIs. It does not affect the pages you extract.

## [v4.3.2] — 2026-10-01

### Security

- Extract rejects URLs that parse differently across URL parsers (backslash, userinfo, percent-escaped or non-ASCII hosts, ambiguous IPv4) and checks literal IPs and DNS answers, including IPv6 embedded-IPv4 forms.
- The HTTP client follows only same-origin redirects, so credentials are not forwarded to another origin; the urllib path is http(s)-only.
- Option-like values behind variadic CLI flags are rejected before a subprocess starts.
- Responses are limited to 16 MiB on the wire and after decoding.
- Provider-supplied error text is no longer passed to the model.
- Results carry an untrusted-web-data notice; DonSeTch runs with an allowlisted environment.
- Lock creation for receipts retries a transient ENOENT; `fast-uri` 3.1.8.

### Changed

- Redirects across host, port or scheme now fail, and error messages carry a fixed text plus the status code.

## [v4.3.1] — 2026-09-23

### Changed

- Provider HTTP calls reuse keep-alive connections per host, so repeated searches skip TCP and TLS setup. Live medians dropped 6–17 % per provider (Serper −0.14 s, Tavily −0.30 s). Proxies, non-HTTP(S) URLs, and `WSP_HTTP_KEEPALIVE=0` keep the old `urlopen` path. A stale pooled connection is retried once on a fresh socket; the pool is dropped after `fork()`. Error mapping, redirects, gzip, and timeouts are unchanged.

## [v4.3.0] — 2026-09-23

### Added

- Hermes Desktop can edit a flat settings form for country, language, max results, auto-routing, SearXNG URL, and every provider API key from `optional_env`. Values in `plugins.entries.web-search-plus.settings` overlay `config.json` one way. Secrets stay in `.env` and never overlay. `DONSETCH_BIN` and a second SearXNG env field stay out. Priority, budgets, and other nested settings stay in `config.json`. The PyYAML-free fallback reads a one-line `settings: {key: scalar}` map, ignores nested flow values, and matches PyYAML for unquoted null, `~`, and `yes`/`no`/`on`/`off`.

### Fixed

- The `web_search_plus` tool now uses `defaults.max_results` when the agent omits `count`. Before, the tool always asked for 5, so `max_results` in `config.json` and the new Desktop "Max results" field only affected the CLI. An explicit `count` still wins, and the value is clamped to the tool range 1–20.
- Adaptive routing learns again. Since the v3 attempt engine (3.0), engine-owned search calls skipped `record_provider_outcome`, so `provider_stats.json` stopped growing, `performance_adjustments()` returned nothing after the 7-day window, and the Operator Console provider-health view showed old data. Every real v3 provider call, including research members and each retry, now records latency, result count, and error. Cache hits, config errors, and bench runs still record nothing. The engine keeps sole ownership of retries and circuit state.
- `provider_stats.json` writes now take a file lock (POSIX). Before, two processes recording at once, such as the gateway and a CLI run, overwrote each other and lost up to half of the samples.

## [v4.2.1] — 2026-09-21

### Added

- `web_search_plus` now exposes `no_cache` and `cache_ttl`, matching the CLI. Recency queries and freshness filters cap the search-cache TTL (`live`/`hour` 60s, `latest`/`day` 300s, `week` 1800s). Cached hits show age, and recency queries are labeled. Research source summaries keep 500 characters but prefer a query-ranked span over the page prefix.
- Pin the optional DonSeTch adapter `TESTED_VERSION` to **4.2.9**. Status reports `tested` for 4.2.9 and `compatible_unverified` for any other parsed version, including 3.x. A different major is not treated as broken. DonSeTch stays separately installed and is not bundled. Attribution: [dondai44423/donsetch](https://github.com/dondai44423/donsetch), AGPL-3.0-only.

### Fixed

- Search-cache TTL follows `time_range` when both `time_range` and `freshness` are set, matching the provider filter precedence.
- `setup.py status` now reports optional Jev from the on-disk `jev` block instead of always printing `off`. Reported by [@prismatic7](https://github.com/prismatic7) in [#133](https://github.com/robbyczgw-cla/hermes-web-search-plus/issues/133).

## [v4.2.0] — 2026-09-18

### Added

- Optional **Jev**, default off. Three gated decisions: search-type overlay, extract quality, and language fill. Enable with `setup --jev --jev-key-file PATH`. The key is never written to `config.json`.
- Search-type overlay: keyword heuristics propose `news`; Jev confirms only at confidence ≥ 0.95; otherwise the request stays `search`. Explicit `--search-type news` is unchanged. Shopping/local labels are not new search types.

### Fixed

- Import the plugin on Windows when `fcntl` is missing. POSIX lock and journal paths still fail closed. Contributed by [@gzwahoo](https://github.com/gzwahoo) in [#129](https://github.com/robbyczgw-cla/hermes-web-search-plus/pull/129).

## [v4.1.1] — 2026-09-09

### Fixed

- Prefer Exa `highlights` over the leading page text when both are present, so query-relevant passages survive the search snippet.
- Send Parallel Search `max_results` and domain include/exclude through `advanced_settings` instead of stuffing `site:` operators into the query.
- Apply the unified `freshness` filter on Tavily Search as native `time_range`. `--time-range` wins if both are set, and result metadata reports the value that was actually sent.
- Compute Exa publication-date bounds once for the request and reuse them in freshness receipts, including Research Mode. `--time-range hour` is a one-hour window.

## [v4.1.0] — 2026-09-05

- Add the opt-in `wsp` native Hermes backend for `web_search` and `web_extract`, using the existing in-process WSP engine. Search and extraction can be selected independently.
- Keep the Plus tools and existing routing defaults. Native calls return an error rather than starting the CLI fallback when the in-process engine is unavailable.
- Make the Fastpath doctor aware of native backend selection and profile-specific `HERMES_HOME`.
- Thanks to [LugMuad](https://github.com/LugMuad) for the native-backend proposal and follow-up testing in [#125](https://github.com/robbyczgw-cla/hermes-web-search-plus/issues/125).

- Support DonSeTch 3.6.1 compact MCP evidence and namespaced diagnostics; retain older structured responses.
- Preserve rank/URL binding and force stdio only for the DonSeTch child process.

## [v4.0.4] — 2026-09-04

### Fixed

- Preserve queries beginning with `-` through structured search requests and subprocess adapters. Treat `spans_query` as data even when it resembles a CLI flag.
- Reject malformed section shapes in the shared budget-preflight helper.
- Update the schema-test dependency `fast-uri` to 3.1.7 to remove its URI parsing advisories.

### Changed

- Share daily-budget settings and adapter-signature validation without removing either enforcement boundary.
- Replace prose-only compatibility assertions with export and defensive-copy checks; remove the nonexistent `search_provider` from the compatibility inventory.
- Remove empty section headers and the pass-through contract-error factory.

## [v4.0.3] — 2026-08-25

### Changed
- Bump the tested DonSeTch version to 3.2.1. Live stdio Search and Fetch still
  work; 2.x binaries now report `incompatible_major`.
- Correct Architecture `auto_allow` examples so Brave and Parallel match the
  live registry defaults.

## [v4.0.2] — 2026-08-22

### Added
- Parallel Search accepts `parallel.mode` (`turbo`, `fast`, `basic`, `advanced`). The default is `fast`; set `advanced` or use research mode for deeper work.
- Parallel now joins the default auto-routing pool when a key is configured. Operators can still set `auto_allow.parallel=false`.

## [v4.0.1] — 2026-08-17

### Fixed
- DonSeTch multi-URL extraction now reuses one initialized stdio MCP session per `web_extract_plus` request instead of starting a new process for every URL.
- DonSeTch subprocesses are reaped on timeout, initialize failure, tool errors, malformed MCP output, and broken pipes.
- `setup.py status` reports DonSeTch binary readiness (missing / not executable / version / compatibility) instead of treating `DONSETCH_BIN` as an API key.

### Changed
- Bump the tested DonSeTch version to 2.3.1 (live-tested for stdio Search and multi-URL Fetch).
- DonSeTch captures a bounded, sanitized stderr excerpt for diagnostics. Successful Search/Extract payloads do not include raw stderr.

## [v4.0.0] — 2026-08-16

### Removed
- Removed the optional Hound provider and `HOUND_MCP_URL` integration.

### Added
- Added the separately installed DonSeTch 2.1.0 stdio provider via `DONSETCH_BIN`.
- Kept DonSeTch explicit-only by default; browser retrieval remains environment-dependent.
- Added migration and attribution guidance in `docs/DONSETCH.md` and `docs/RELEASE_NOTES_V400.md`.

## [v3.4.2] — 2026-08-07

### 🐛 Fixed
- Research source summaries in the public formatter now mark 500-character previews with the exact original length instead of silently truncating them.

## [v3.4.1] — 2026-07-30

### ✨ Added
- Exa now applies the unified `freshness` filter (`day`, `week`, `month`, `year`) by translating it into absolute UTC `startPublishedDate`/`endPublishedDate` bounds on `/search` and `/findSimilar`. Result metadata reports the applied date range instead of the unified token. Contributed by [@kesku](https://github.com/kesku) in [#111](https://github.com/robbyczgw-cla/hermes-web-search-plus/pull/111).
- Added TinyFish as a bundled source-only Search provider. The adapter supports native news, freshness, locale, and domain filters and remains explicit-only by default (`auto_allow=false`).

### 🐛 Fixed
- Exa freshness metadata now reflects explicit `start_date` and `end_date` overrides instead of reporting generated bounds that were not sent upstream.

### 🔒 Security and privacy
- TinyFish requests are restricted to its fixed HTTPS Search API origin, reject redirects, cap response bodies at 2 MiB, and never use the optional `purpose`, `fetch`, Agent, or Browser paths.
- Document TinyFish's standard-Terms training/fine-tuning allowance in the provider metadata and README instead of presenting explicit-only routing as a privacy control.
- Link the repository to the maintained provider-by-provider Privacy & Terms guide on websearchplus.xyz.

### Credits and release inventory
- [#111](https://github.com/robbyczgw-cla/hermes-web-search-plus/pull/111) by [@kesku](https://github.com/kesku) — Exa unified freshness support via absolute UTC publication-date bounds.
- [#115](https://github.com/robbyczgw-cla/hermes-web-search-plus/pull/115) — TinyFish explicit-only, BYOK-only source search with fail-closed input and response bounds.

## [v3.4.0] — 2026-07-28

### ✨ Added
- Added Octen via Monid as a bundled, source-only Search provider through the public Provider SDK. The adapter supports native freshness plus include/exclude-domain filters and remains explicit-only by default (`auto_allow=false`).

### 🔒 Security and cost controls
- Send credentials only to Monid's fixed HTTPS API origin, reject redirects, cap response bodies at 8 MiB, sanitize upstream failures, and keep Monid lifecycle errors separate from Octen provider HTTP errors.
- Keep Octen's answer, Broad Search, image/video, and full-content modes outside this integration. Search highlights are enabled for source snippets while billable full content is explicitly disabled.

### 🐛 Fixed
- Honor `ProviderSpec.supports_freshness` for discovered SDK Search providers so a successfully applied canonical freshness filter is no longer reported as unsupported.

### 📚 Docs
- Added a repository-specific contribution guide covering local setup, the source-only provider contract, SDK-based provider intake, CI and generated-artifact gates, changelog hygiene, security reporting, and maintainer-only release boundaries.
- Rewrote the README introduction in plain product language and added dedicated 3.4 release notes covering Octen-via-Monid behavior, access and billing, security boundaries, and compatibility.

### Release inventory
- #110 — plain-language README introduction.
- #112 — repository contribution guide.
- #113 — explicit Octen source search via Monid.

## [v3.3.0] — 2026-07-24

### ✨ Added
- Bounded heading-aware semantic spans: a query-relevant ATX Markdown heading now retains its own section, including deeper subheadings and query-free body text, through the next same-or-shallower heading. Selection remains deterministic and offset-safe, with a two-section cap and a hard 1,200-codepoint cap per heading section.
- Research Mode now harvests provider completions as they arrive and can stop waiting once a conservative, configurable quality quorum has been reached. Public result and diagnostic order remain deterministic, while preempted providers are reported explicitly as `preempted_after_quorum` rather than disappearing.

### ✨ v3.1 result enrichment
- Added additive, provenance-safe cross-provider snippet aggregation for canonical-URL clusters. Every retained snippet fragment names its `observation_id` and `source_field`; the wire validator reconstructs aggregate text from the validated fragments and explicit separator. Identical/contained fragments are deterministically deduplicated and aggregate previews stop at 600 characters without losing fragment attribution.
- Added provider-neutral heuristic `source_type` (`value`, `method`, `method_version`, `confidence`) plus explainable per-result `fetch_priority` tiers with closed reason codes derived from cluster consensus, rank, and source-type authority. These fields are structured hints, not truth or quality claims.
- Aligned Hound search with extraction by preserving Hound's `source_type` signal for WSP's normalized heuristic projection; `fetch_relevance` and `engines_consensus` remain available as adapter evidence.

### 🐛 Fixed
- Explicit `--research-providers` now bypass the automatic-routing allowlist, matching explicit single-provider semantics while still honoring disabled, unconfigured, and cooldown safety gates. Cooldown omissions remain visible in both routing and quality receipts instead of silently disappearing.
- Research quorum evidence now scans all unique candidates from completed providers instead of stopping after the first provider fills the public result target. Later providers can therefore satisfy the provider-diversity requirement while the returned result page remains capped normally.

### Credits
- The independently implemented heading-aware interaction is inspired by [Hound/Master-Fetch v11.2.0](https://github.com/dondai1234/master-fetch), the independent MIT project by [Bishesh Bhandari (`dondai1234`)](https://github.com/dondai1234). This recognizes respectful upstream collaboration; WSP does not import, fork, or copy Hound/Master-Fetch code.
- Hound/Master-Fetch is an independent MIT project by Bishesh Bhandari ([`dondai1234`](https://github.com/dondai1234)), https://github.com/dondai1234/master-fetch. WSP ports and adapts the integration idea through its own adapter; this is not Robby's Hound code and does not bundle, fork, or claim ownership of Hound.
- The completion-order and quality-quorum design adapts ideas from [Hound/Master-Fetch v11.2.0](https://github.com/dondai1234/master-fetch/releases/tag/v11.2.0), the independent MIT-licensed project by [Bishesh Bhandari (`dondai1234`)](https://github.com/dondai1234). The WSP implementation was reworked for its own provider, budget, provenance, and receipt contracts.

## [v3.2.0] — 2026-07-22

### ✨ Added
- Added Hound as an optional local MCP provider for both source search and URL extraction. Hound remains explicit-only by default, and WSP connects to a separately installed loopback sidecar instead of bundling or importing Hound internals.
- Added a dedicated Hound operator guide covering separate installation, loopback-only service configuration, explicit Search/Extract verification, keyless trade-offs, privacy boundaries, caching ownership, and deliberate auto-routing opt-in.

### 🔒 Security and reliability
- Restricted Hound endpoints to uncredentialed HTTP on `127.0.0.1` or `::1`; remote hosts, hostnames, URL userinfo, query strings, fragments, redirects, proxy-environment routing, and oversized MCP responses fail closed.
- Project Hound transport, timeout, MCP, and malformed-payload failures into typed provider errors while preserving requested extraction cardinality and never promoting missing upstream content to success.
- Disabled Hound's per-request cache through the adapter so WSP remains the authoritative routing, freshness, evidence-cache, and receipt layer.
- Applied `auto_allow=false` consistently to search and extraction fallback, keeping Hound out of automatic traffic unless an operator opts in.
- Aligned provider-benchmark eligibility with the same auto-allow gate, preventing configured explicit-only providers from being recommended for automatic priority before operator opt-in.

### Credits
- Hound is an independent MIT-licensed project created and maintained by [Bishesh Bhandari (`dondai1234`)](https://github.com/dondai1234). WSP 3.2 ships only its own MCP client adapter; Hound is installed and operated separately.
- Thanks to the Hound project for the open MCP interface and constructive upstream collaboration around domain validation, canonical URL normalization, and content classification. See [3.2 Release Notes](docs/RELEASE_NOTES_V32.md) for the linked upstream work.

## [v3.1.2] — 2026-07-21

### 🐛 Fixed
- Extraction requests served by discovered Provider-SDK extraction providers no longer fail closed inside the cache identity. SDK providers now contribute a deterministic identity derived from their spec and the non-secret scalar settings of their config section (credential-shaped keys are excluded, because the identity is persisted with cached evidence). Unknown, unregistered providers still fail closed.
- The `providers.d` non-production gate now acts before module execution: modules declaring a literal `production=False` are skipped without being imported unless `WSP_SDK_ALLOW_NON_PRODUCTION` is set. Previously such modules were excluded from the registry but their module-level code still ran. The post-import gate remains as the authoritative backstop for dynamically computed flags.

## [v3.1.1] — 2026-07-20

### 🐛 Fixed
- Refresh Operator Privacy provider provenance from the validated live registry so providers registered after the privacy module was imported can emit receipts without weakening the fail-closed rejection of unregistered provider IDs.
- Isolate the opt-in Provider SDK fixture probe in a temporary cache root, preventing test receipts and cache entries from touching an operator's active WSP state.
- Bring the contract schema generator back into parity with the 3.1 budget-preflight schema, so the generated-artifact CI gate no longer treats the published response schema as stale.
- Stabilize receipt-journal concurrency tests with the journal's injected clock, removing wall-clock expiry from thread and cross-process retention assertions.

## [v3.1.0] — 2026-07-20

### ✨ Added
- Added the `self_hosted` no-paid-key operating profile. Its runtime-derived auto pools use SearXNG and keyless Keenable, preserve explicit keyed overrides with visible result metadata, and expose offline profile prerequisites through `setup.py status`.
- Added the additive-only WSP 3.x public Provider SDK (`wsp_sdk`) with automatic `providers.d` discovery, typed startup diagnostics, fail-closed duplicate IDs, shared provider conformance checks, and `setup.py new-provider` scaffolding. New provider modules supply their own formal adapters without core registry or dispatch edits; discovered providers remain explicit-only unless they explicitly opt into the existing auto-routing gate.
- Added persisted, deterministic Shadow quality-policy observations for auto-routed searches. Classic Routing v2 remains authoritative; the new local Operator Console aggregate reports agreement and provider divergences without storing query text.
- Added opt-in v3 budget preflight. Provider fan-out, daily ledger quota, request deadline, and extraction context are checked before provider execution, with typed receipt evidence for deterministic degradation or zero-attempt budget failures.
- Added deterministic Diversity Score diagnostics for quality reports: registrable-domain coverage, canonical-URL duplication, near-duplicate snippets, and research-provider mix. Research-result reranking remains explicitly opt-in.
- Added the versioned v3 extraction-cache identity contract: request-exact URL, budget, bounded-context, extraction-control, provider-endpoint, URL-policy and retained-storage variation; lossless extraction provenance/legacy alias round-trips; and fail-closed identity-version and corrupt-entry quarantine handling.
- Added opt-in semantic span extraction on `web_extract_plus` (`spans`/`spans_query`): deterministic query-conditioned passage selection over the NFC-normalized cleaned text with a mechanical offset contract — Unicode codepoint indices, half-open `[start,end)`, slicing invariant, and `within_preview` flags valid against the retained full text (docs/V3_SPAN_CONTRACT.md).
- Added the read-only Operator Console endpoint `/api/v3/provider-health`: per-provider daily trend buckets (samples, errors, error rate, result counts, median latency) aggregated from persisted adaptive samples, without provider calls or stored query text.

### ⚠️ Deprecated
- The legacy pre-v3 execution modules (`cache.py` search-response caching and the non-v3 projection paths they serve) are deprecated. All public tools already execute through the native v3 orchestrator; the legacy modules remain only as compatibility shims and are planned for removal no earlier than 3.2. Operators do not need to change anything — this is an advance notice, not a behavior change.

## [v3.0.2] — 2026-07-14

### Credits
- #104 by @robbyczgw-cla — repaired and hardened the native v3 Research, Extract cache, bounded-context, retained full-text, and operator-receipt integration paths.

### 🐛 Fixed
- Restored true multi-provider Research Mode in the native v3/Hermes path. Research providers now execute as separate authoritative attempts, and source observations retain the provider-attempt provenance of each contributing backend.
- Restored the complete public Research envelope and its single post-merge quality pass, bypassed the legacy lossy cache, classified started deadline overruns as cancelled attempts, degraded provider/extraction budget limits truthfully, and marked total fan-out failure as a failed response.
- Preserved extracted page content, safe `raw_content` aliases, and per-result provider attribution on v3 cache hits instead of projecting extraction evidence as search-only snippets.
- Keyed extraction cache entries on the complete requested URL list, attempt budget, effective context limits, and current URL/storage policy, while still enforcing the provider fan-out cap before execution. Lossy partial-error, raw-HTML, image, and provider-specific payloads now bypass cache writes.
- Made retained full-text references content-versioned and revalidated them on cache hits, preventing a refresh of the same URL from silently changing older cached evidence.
- Applied the global extraction context budget before v3 cache writes, operator receipts, and legacy Hermes projection, so cache misses and hits share the same deterministic fair-share output without writing requested URLs into operator receipts.

### 📚 Docs
- Removed stale Perplexity/Kilo credential and freshness claims from active plugin metadata and replaced obsolete provider-toggle examples.

## [v3.0.1] — 2026-07-13

### 🐛 Fixed
- Fixed in-process engine loading when Hermes' host package root precedes an already-registered plugin path. The lazy loader now temporarily prioritizes Web Search Plus sibling modules and restores the exact original `sys.path`, preventing collisions with Hermes' `providers` package and avoiding a permanent subprocess fallback.

## [v3.0.0] — 2026-07-13

### 🚀 WSP 3.0 — Source-only evidence engine
- Added the native source-only v3 evidence spine: frozen request/response contracts, lossless provider observations, complete attempt receipts, policy actions, cache-origin evidence, bounded context, typed errors, and marker-owned operational storage.
- Added the local read-only Operator Console with loopback-only binding, startup-token authentication, privacy-filtered overview/receipt/benchmark APIs, and a runnable `python3 ui.py --port 8765` entrypoint.
- Added dry-run-first legacy-state migration for `provider_health.json` plus `provider_stats.json`, with verified backups, transactional import, idempotent apply, and digest-checked rollback.
- Added a formal provider-adapter protocol that fails closed on registry/signature drift, provider identity mismatch, malformed result envelopes, and non-source answer payloads.
- Added direct extraction benchmarking with privacy-safe aggregate Console history and independent extraction-priority recommendations.
- Added a two-level Classic-routing kill switch: `routing.policy_mode` plus the higher-priority `WSP_ROUTING_CLASSIC_ONLY=1` environment override.

### 💥 Changed in 3.0
- WSP is now mechanically source-only. Native Perplexity and Kilo Perplexity answer endpoints are no longer registered because they do not expose a verified source-only mode; the public surface is 12 search providers and 8 extraction providers.
- Classic Routing v2 remains authoritative in 3.0. Full persisted shadow-observer evaluation and the self-hosted/no-paid-key profile are explicitly deferred to 3.1.
- The Operator Console default state path now matches the engine's `v3/state.sqlite3` layout.
- Brave Search is promoted to the default Routing v2 auto-pool for independent-index source diversity; its free-tier quota and rate limits use the same existing provider cooldown and fallback handling as the other free-tier auto providers.

### 🎯 What 3.0 improves in practice
- Every result is easier to audit: typed provenance connects it to the underlying source observation, while provider attempts, retries, skips, and cache origin remain visible.
- Long pages no longer need to flood agent context: extraction returns a bounded preview and keeps the full cleaned text available on demand.
- Provider failures become legible: missing credentials, rate limits, timeouts, empty results, and unapplied filters are represented explicitly instead of disappearing into silent gaps.
- Upgrades are safer to try: state migration starts with a dry run, backs up existing state before writing, and supports digest-verified rollback.
- Routing gains independent-index diversity without a surprise policy switch: Classic Routing v2 remains authoritative while Brave joins the default auto-pool.
- Operators gain local, read-only visibility into routing receipts, provider readiness, cache state, and applied limits without triggering provider calls or configuration writes.

### ✨ Added before 3.0, carried forward
- Added independent `auto_routing.extract_provider_priority` configuration for `web_extract_plus(provider="auto")`, with `setup.py config set-extract-priority ...`. The existing Tavily-first registry order remains the public default; partial lists append missing extract-capable providers, and search `provider_priority` remains independent.

### 📚 Docs
- Added 3.0 migration, compatibility, backup/restore, Operator Console, benchmark, and release-note guides.

## [v2.9.1] — 2026-07-10

### Credits
- #82 by @robbyczgw-cla — synchronized the last stale v2.9.0 User-Agent version surface.
- #83 by @robbyczgw-cla — added the atomic release-version preparation helper and regression tests.
- #84 by @robbyczgw-cla — aligned Serper extraction documentation and streamlined the README.
- #86 by @robbyczgw-cla — raised Parallel extraction content budgets for fair long-page handling.
- v2.9.1 maintenance by @robbyczgw-cla — protected shared provider/usage state from cache stats and clear operations.

### 🔧 Improved
- Raised Parallel extraction's default `full_content` budget to 60k characters per result / 120k total so long pages are evaluated fairly against other extraction providers instead of being silently capped at 6k. Operators that need smaller Parallel payloads can set `parallel.max_chars_per_result` and `parallel.max_chars_total` in `config.json`. (#86)
- Added `scripts/prepare_release.py`: bumps every release-version surface in one step (plugin.yaml, `__version__`, header docstrings, User-Agent, the test gate, and the CHANGELOG section) with a dry-run default and loud failure on surface drift. The hardcoded release gate now lives in exactly one place (`tests/test_release_metadata.py`), while package-import and HTTP-client tests read the expected version dynamically from `plugin.yaml`. (#83)

### 🐛 Fixed
- Synchronized the default HTTP User-Agent with v2.9.0, closing the last stale release-version surface left after that tag. (#82)
- Cache statistics and clearing now recognize only complete WSP search-cache envelopes. Shared state such as `provider_stats.json`, `provider_health.json`, host-written `usage_events.json`, unrelated JSON, and corrupt foreign files is ignored and preserved byte-for-byte instead of being counted, deleted, or crashing cache stats.

### 📚 Docs
- Marked Serper extraction consistently across the README, architecture, and user guide, and slimmed the README into a clearer product landing page. (#84)

## [v2.9.0] — 2026-07-03

### Credits
- #75 by @robbyczgw-cla — cwd-independent plugin import fix for Hermes standalone discovery.
- #77 by @robbyczgw-cla — golden snapshot recorder and expanded snapshot suite.
- #79 by @robbyczgw-cla — registry-driven provider dispatch (separates routing from provider execution).
- #80 by @robbyczgw-cla — Serper news endpoint and webpage scraper extraction.
- #81 by @robbyczgw-cla — configurable search locale defaults with lightweight query language detection.

### ✨ Added
- Golden snapshot evaluation recorder and expanded snapshot suite: record golden snapshots for regression testing, with expanded query coverage across providers. See `scripts/golden_eval.py`. (#77)
- Added a unified `search_type` parameter to `web_search_plus` (`search` or `news`). Serper serves the news vertical natively via `google.serper.dev/news` (the unified `freshness` filter keeps working there); all other providers run their normal search and report `search_type.applied=false` in result metadata, mirroring the `freshness` contract. CLI: `--search-type`.
- Serper is now an extraction provider: `web_extract_plus(provider="serper")` scrapes pages via Serper's webpage scraper (`https://scrape.serper.dev`, markdown preferred, per-URL error items). It joins the auto-extraction fallback chain in last position — Tavily-first ordering is unchanged. The endpoint is operator-overridable via config `serper.scrape_url` (with `serper.extract_timeout`).
- Configurable search locale defaults with lightweight query language detection. A new `defaults.locale` config section (`country`: ISO 3166-1 alpha-2, `language`: ISO 639-1 or `"auto"`) replaces the hardcoded us/en provider defaults for Serper, Brave, You.com, SerpBase, Querit, Firecrawl, and SearXNG. Resolution is config-first for the region and query-aware for the language: CLI/tool flags > explicit provider config > explicit location hint in the query (curated city/country table, e.g. "mejores restaurantes Madrid" → `es`) > `defaults.locale` > us/en fallback. With `language: "auto"`, a conservative stdlib stopword/character heuristic infers `de`, `es`, `fr`, `it`, `pt`, `nl`, or `en` (at least two distinct signals with a single unambiguous winner; terse technical queries like "PostgreSQL 17 release notes" keep the default). Query language never implies the country — a German query may come from Austria or Switzerland, so only explicit location hints move the region. Result metadata reports the resolved locale and per-value source (`config|hint|cli|fallback` / `config|inferred|cli|fallback`). Without `defaults.locale` and flags, behavior stays exactly us/en.

### 🔧 Improved
- Registry-driven provider dispatch: separates routing from provider execution. Provider-specific search/extract logic lives in `provider_dispatch.py` instead of being scattered through `routing.py`. (#79)

### 🐛 Fixed
- Plugin discovery no longer depends on the current working directory when Hermes loads the flat plugin from outside the plugin directory. (#75)
- `serper.type = "news"` (and the new `search_type="news"`) no longer returns silently empty results: Serper `/news` answers carry results under `news` instead of `organic`, and the parser now reads the right field, including `date`, `source`, thumbnail, and position metadata.

## [v2.8.1] — 2026-07-02

### Credits
- #75 by @robbyczgw-cla — cwd-independent plugin import fix for Hermes standalone discovery.

### 🐛 Fixed
- Web Search Plus plugin discovery no longer depends on the current working directory when Hermes loads the flat plugin from outside the plugin directory. The plugin root is added as a fallback import path so sibling modules such as `provider_registry` resolve under Hermes Agent v0.18 standalone discovery without shadowing host modules.

## [v2.8.0] — 2026-07-02

### Credits
- #65 by @robbyczgw-cla — truncate-and-store handling for large `web_extract_plus` pages.
- #66 by @robbyczgw-cla — provider/decode/read-timeout error classification.
- #67 by @robbyczgw-cla — `.env` and cache permission hardening plus tighter CI workflow defaults.
- #68 by @robbyczgw-cla — look-alike domain boost hardening.
- #69 by @robbyczgw-cla — generated provider reference and drift check.
- #70 by @robbyczgw-cla — generated Routing v2 reference and drift check.
- #71 by @robbyczgw-cla — unified `freshness` parameter for `web_search_plus`.
- #72 by @robbyczgw-cla — provider bench and `provider_priority` recommendation command.

### ✨ Added
- `web_extract_plus` now uses truncate-and-store output handling for large extracted pages: short pages are returned in full, while long pages return a head/tail window plus a page-on-demand footer pointing to the full cleaned text stored under `cache/web`. Configure the inline budget with `web.extract_char_limit` (default `15000`). (#65)
- Added a unified `freshness` parameter to `web_search_plus` (`day`, `week`, `month`, `year`). Providers with native date filters receive the mapped value; providers without support transparently report that freshness was not applied instead of pretending recency was enforced. (#71)
- Added a provider bakeoff command — `python3 search.py --bench` (or `search.py bench` / `setup.py bench`) — that runs a small fixed query suite (docs, vendor release, community, non-English) against every configured search provider in-process and reports success rate, median latency, result volume, and quality signals (duplicate-free URLs, snippet coverage). It prints a ranked `auto_routing.provider_priority` recommendation with the exact `config set-priority` command to apply it; config is never written automatically, and bench traffic never triggers provider cooldowns or feeds adaptive routing stats. (#72)
- Added generated Provider and Routing v2 reference docs, plus drift checks so the public docs stay aligned with the provider registry and routing configuration. (#69, #70)

### 🛡️ Security
- Domain boost matching now avoids granting authority boosts to look-alike domains that merely contain a trusted domain string (for example `example.com.evil.test`). (#68)
- Setup-created `.env` files are written with `0600` permissions, cache directories are created with `0700`, and the CI workflow uses tighter token permissions/concurrency defaults. (#67)

### 🔧 Improved
- Inline base64 image data in extracted Markdown is replaced with `[IMAGE: alt]` placeholders before measuring/storing content, preventing data-URI token bombs while preserving normal `http(s)` image links. (#65)
- Provider decode failures and Python 3.8/3.9 read-timeout behavior are classified as provider errors, improving retry/fallback behavior and error clarity. (#66)

## [v2.7.0] — 2026-06-30

### Credits
- #60 by @IlyaGusev — keyless public-tier setup flow for keyless providers.
- #61 by @robbyczgw-cla — private/internal extraction target URL guard.
- #62 by @robbyczgw-cla — public-Hermes fast-path advisory doctor.
- #63 by @robbyczgw-cla — prevent provider config errors from marking provider health cooldowns.
- #59 by @robbyczgw-cla — README hero refresh and Querit signup URL correction carried forward from the v2.6.1 post-release range.

### ✨ Added
- Added `setup.py fastpath`, a dependency-free advisory doctor that checks whether Web Search Plus is installed for direct Hermes tool registration and whether current public-Hermes config (`agent.disabled_toolsets: [web]`) is present for lower-latency routing without requiring Hermes core patches. (#62)
- The setup wizard now offers the keyless public tier for keyless providers (currently Keenable): skip the key prompt and it asks whether to enable the no-key public endpoint, writing `<provider>.allow_public: true` to `config.json`. Add `--keyless-public` to skip that confirmation prompt and opt in directly. The mechanism is driven by the registry's keyless flag, so it covers future keyless providers automatically. (#60)

### 🛡️ Security
- `web_extract_plus` now rejects private/internal extraction target URLs by default before provider dispatch, blocking loopback, RFC1918, CGNAT/shared-address ranges, IPv6 ULA/link-local/mapped-private addresses, multicast, cloud metadata, and hostnames that resolve to private IPs. Operator-configured provider endpoints (for example a local Firecrawl-compatible backend) remain allowed; trusted intranet extraction can be opted into with `extract.allow_private_urls: true` in `config.json`. (#61)

### 🐛 Fixed
- A routing-config rewrite (e.g. `config set-priority`, `config reset`) no longer drops non-routing provider sections from `config.json` (e.g. `keenable.allow_public`, `keenable.search_url`, `searxng.instance_url`); the writer now merges routing keys onto the existing file instead of rebuilding it from routing defaults. (#60)
- Provider configuration errors such as missing API keys no longer mark providers unhealthy or put them into cooldown. Cooldown now stays reserved for real provider/network failures. (#63)
- Corrected the Querit provider `signup_url` from the dead `querit.com` to `querit.ai`. (#59)

### 📚 Docs
- Documented the current public-Hermes fast-path config and the new `setup.py fastpath` checker for users who want lower perceived latency without local Hermes core patches. (#62)
- Refreshed the README hero graphic for v2.7.0 with the current 14 search / 7 extraction provider taxonomy. (#59)

## [v2.6.1] — 2026-06-26

### Credits
- #57 by @robbyczgw-cla — GroktoCrawl / local Firecrawl-compatible backend documentation and endpoint override tests.

### 📚 Docs
- Documented using Firecrawl-v2-compatible local backends such as GroktoCrawl by overriding the existing Firecrawl search and scrape URLs in `config.json`.
- Corrected the v2.6.0 changelog history to include #55 and #56 attribution after the GitHub Release notes were also fixed.

### 🧪 Tests
- Added Firecrawl provider tests covering custom search and scrape endpoint overrides so local-compatible backends stay on the same wire path as Firecrawl cloud.

## [v2.6.0] — 2026-06-26

### Credits
- #55 by @maksym-mishchenko — in-process loader fix for `sys.modules` name collisions with host packages.
- #56 by @IlyaGusev — Keenable search and extraction provider with keyed endpoints plus an opt-in keyless public tier.

### 🐛 Fixed
- Fixed in-process loading when the host runtime already has top-level modules such as `providers` in `sys.modules`, preventing host/package name collisions from forcing the plugin onto the subprocess fallback path. (#55)

### ✨ Added
- Added Keenable as a search and extraction provider, using Keenable's independent web index. Setting `KEENABLE_API_KEY` (or `keenable.api_key` in `config.json`) uses the authenticated endpoints (with an `X-API-Key` header). It can also run keyless against the `/v1/search/public` and `/v1/fetch/public` endpoints, but this is **opt-in and off by default** — enable it with `keenable.allow_public: true` in `config.json` or `KEENABLE_ALLOW_PUBLIC=1`, since the public tier routes queries and fetched URLs to an unauthenticated service (~1000 req/hour, 10 req/sec per-IP limits, no SLA) and emits a one-time warning when first used. Once configured (keyed or opted-in), Keenable is available via `provider="keenable"` and as the lowest-priority auto-routing/extraction fallback, so it never displaces a configured keyed provider. Key status stays truthful — keyless providers report `key=no` with a distinct keyless badge in `doctor`. (#56)

## [v2.5.1] — 2026-06-16

### 🐛 Fixed
- `extract_plus` now respects `disabled_providers` from `config.json`. Previously only search routing honored the disabled-provider list; extraction used a hardcoded provider order, causing disabled providers to still be called during URL extraction. Explicit provider selection still tries the requested provider first, matching search semantics.

### 🔧 Improved
- Added tests covering auto-mode extraction skip and explicit-provider fallback behavior when providers are disabled in config.

## [v2.5.0] — 2026-06-16

### Credits
- #51 by @robbyczgw-cla — research/extraction budget enforcement, bounded daemonized provider work, 429 handling, and cooldown decay.
- #53 by @robbyczgw-cla — adaptive routing performance memory plus spam/mirror result filtering; rebased continuation of #52 after the stacked base landed.

### ✨ Added
- Added provider performance memory so auto-routing can learn from recent provider latency/success behavior without polluting live operator state during tests. (#53)
- Added spam/mirror result filtering and domain diversity safeguards for cleaner search results. (#53)

### 🐛 Fixed
- Research mode and concurrent extraction now enforce remaining time budgets around submitted futures, preserving partial completed results instead of waiting behind slow providers. (#51)
- Provider HTTP handling now treats `429 Retry-After` separately from generic transient failures and caps inline waiting so rate limits become cooldown metadata rather than user-visible hangs. (#51)
- Provider cooldown escalation now decays stale failure history instead of punishing isolated old failures forever. (#51)

### 🔧 Improved
- Result filtering now matches blocked domains only by exact domain or true subdomain, avoiding lookalike false positives such as `blocked.example.evil.test`. (#53)
- Explicit domain intent (`site:` queries and `include_domains`) now bypasses default diversity/spam reranking so user constraints win. (#53)

### 🧪 Tests
- Added process-exit, daemon task, budget timeout, rate-limit, provider health decay, provider stats, and result-quality filter regression coverage. (#51, #53)

## [v2.4.0] — 2026-06-08

### Credits
- #50 by @robbyczgw-cla — in-process `web_search_plus`/`web_extract_plus` execution and parallel research mode.
- #46 by @robbyczgw-cla — Hermes profile `.env` loading for provider keys.
- #49 by @wysie — plugin update instructions in the README.

### ⚡ Performance
- The Hermes plugin now runs `web_search_plus` and `web_extract_plus` in-process by default instead of spawning a `search.py` subprocess per call, removing interpreter-startup, module re-import, and JSON round-trip overhead on every tool invocation. The legacy subprocess path remains as an automatic fallback (used if the in-process import fails) and can be forced with `WSP_FORCE_SUBPROCESS=1`. A thread watchdog preserves the previous hard wall-clock timeout. (#50)
- Research mode now queries its providers concurrently instead of sequentially, so wall-clock cost tracks the slowest provider rather than the sum of all of them. Result ordering stays deterministic (preserved by submission order) and the time budget still gates which providers launch and whether extraction runs. (#50)

### 🐛 Fixed
- Standalone `search.py`, config helpers, and `setup.py status` now load provider keys from the active Hermes profile `.env` in addition to plugin-local legacy `.env` files, preventing false `missing_api_key` fallbacks when keys live in `~/.hermes/.env`. (#46)

### 📚 Docs
- Added README instructions for updating an installed plugin plus reload/reset notes. (#49, thanks @wysie)

### 🔧 Improved
- Provider retry backoff now adds bounded random jitter (`RETRY_JITTER_FRACTION`) so concurrent or repeated retries against a recovering provider no longer synchronize into bursts. (#50)
- Provider health read-modify-write is now guarded by a lock so concurrent in-process provider calls (parallel research mode) cannot lose cooldown updates. (#50)

### 🧱 Internal
- Split `search.py`'s monolithic `main()` into `build_parser()`, the pure `execute_search_request()` pipeline (returns `(payload, exit_code)` without printing or `sys.exit`), and in-process `run_search_request()`/`run_extract_request()` entry points. CLI behaviour and output are unchanged. (#50)

### 🧪 Tests
- Added in-process search coverage (provider config resolution, auto-routing, explicit-provider error dicts, empty-query guard), research-mode out-of-order completion ordering, retry jitter bounds, and subprocess-fallback behaviour. (#46, #50)

## [v2.3.1] — 2026-05-31

### 🐛 Fixed
- Fixed Hermes plugin loading by using package-relative provider registry imports with direct-import fallback compatibility.

## [v2.3.0] — 2026-05-29

### ✨ Added
- Added the ProviderSpec registry as the central source of truth for provider metadata across setup, config, routing, extraction, doctor diagnostics, and CLI choices.

### 🔧 Improved
- Quality reports now expose transparent authority signals for canonical-source routing classes, including canonical domain hits, demoted domain hits, and whether the top result is a primary source.

### 📚 Docs
- Documented the `search.py` compatibility-shim policy and removal path for the monolith-to-module split.

### 🧪 Tests
- Added offline golden snapshot quality checks for canonical source presence, blocked mirror domains, duplicate counts, and extracted-content substance without live provider calls.
- Added registry drift coverage so provider metadata stays synchronized across public surfaces.

## [v2.2.1] — 2026-05-25

### 🔧 Changed
- Split the large `search.py` implementation into focused cache, config, HTTP client, provider-health, provider, quality, research, routing, and extraction modules while keeping the public Hermes tool surface backward-compatible.
- Routed provider search/extraction calls through the new module boundaries without changing configured provider behavior.

### 🧪 Tests
- Added provider/extract contract tests plus HTTP client module coverage to lock the refactor down.
- Verified the full plugin test suite after syncing the refactor stack.

## [v2.2.0] — 2026-05-19

### ✨ Added
- Added Parallel as the 13th search provider and 6th extraction provider using `PARALLEL_API_KEY`. Parallel is available for explicit calls and remains guarded from auto-routing by default via `auto_allow=false`.

### 🔧 Changed
- `web_extract_plus(provider="auto")` now uses the benchmark-backed extraction fallback order Tavily → Exa → Linkup → Parallel → Firecrawl → You.com. Tavily becomes the fast reliable default head; Parallel provides a fast excerpt-rich docs fallback; Firecrawl remains the robust scraper safety net rather than the first call.
- Updated provider onboarding metadata and setup priority examples to include Parallel.

### 🧪 Tests
- Added regression coverage for Parallel search normalization, extraction normalization, explicit-only routing, onboarding metadata, and extraction fallback behavior.

## [v2.1.0] — 2026-05-16

### 🔥 Removed
- Removed `web_answer_plus` from the registered Hermes tool surface and plugin manifest. The plugin now keeps one job: search plus extraction, without a separate answer-synthesis layer.
- Removed runtime answer-mode metadata (`answer_mode_recommended`) and onboarding answer capability reporting.

### 📚 Docs
- Updated README, User Guide, FAQ, Architecture, and plugin manifest to describe the two-tool surface: `web_search_plus` and `web_extract_plus`.

## [v2.0.0] — 2026-05-15

### 🚀 Major: Routing v2
- Replaced naive provider-priority auto-routing with benchmarked, class-aware Routing v2 based on the 25-query provider matrix and qualitative provider review.
- You.com, Serper, Exa, Firecrawl, Tavily, and Linkup now form the conservative default search pool.
- Brave, SerpBase, Querit, Parallel, native Perplexity, and Kilo Perplexity default to explicit/guarded use via `auto_allow=false`; existing configs inherit these guarded defaults unless users explicitly opt providers back in.
- Added class-aware routing boosts for multilingual current queries, AT/local shopping, GitHub/docs, package/API docs, arXiv/academic queries, Reddit/community searches, CVE/security advisories, official/regulatory queries, finance/IR, weather/local factual lookups, OSS discovery, and answer/synthesis prompts.
- Search auto-routing now flags answer/synthesis prompts with `answer_mode_recommended` instead of selecting slow answer-only providers such as Kilo Perplexity.
- Routing diagnostics now expose `language_hint`, `routing_class`, and `routing_policy`.

### 📚 Docs
- Updated README, User Guide, FAQ, and Architecture docs for Routing v2 defaults, guarded providers, setup presets, and migration behavior.

### 🧪 Tests
- Added Routing v2 regression coverage for default auto-allow gates, legacy auto-allow migration, multilingual Japanese/Arabic routing to You.com, arXiv routing to Exa, Reddit/site queries away from Exa, Reddit-company finance queries, CVE/security routing away from Firecrawl, answer-mode recommendations, and sports-table false positives.

## [v1.10.0] — 2026-05-15

### ✨ Added
- Added SerpBase as a search provider using `SERPBASE_API_KEY`, available via `provider="serpbase"`.
- Added onboarding/config support for `auto_allow`, including `setup.py config set-auto-allow <provider> on|off` so experimental or fallback providers can remain explicit-only.

### 🔧 Changed
- SerpBase defaults to `auto_allow=false`: configured keys unlock explicit calls, but auto-routing/fallback will not select it unless users opt in. See [Architecture: Auto-allow gate](docs/ARCHITECTURE.md#auto-allow-gate).
- README provider, API-key, and routing docs now cover SerpBase activation and auto-allow behavior.
- Added detailed user documentation, FAQ, and architecture/trust-boundary docs under `docs/`.

### 🧪 Tests
- Added regression coverage for SerpBase response normalization, explicit provider calls, missing-key handling, onboarding metadata, and auto-routing exclusion.

## [v1.9.3] — 2026-05-14

### 🐛 Fixed
- `perplexity` now uses the native Perplexity API endpoint (`https://api.perplexity.ai/chat/completions`), `PERPLEXITY_API_KEY`, and `sonar-pro` model instead of the Kilo gateway defaults.
- `kilo-perplexity` is preserved as a distinct routing provider using `KILOCODE_API_KEY`, the Kilo gateway endpoint, and `perplexity/sonar-pro`.

### 🧪 Tests
- Added regression coverage for native Perplexity defaults, distinct Kilo Perplexity routing, separate environment keys, and onboarding/runtime config normalization.

## [v1.9.2] — 2026-05-10

### 🔧 Changed
- `web_extract_plus(provider="auto")` now documents and tests the intended extraction fallback order: Firecrawl → Linkup → Exa → Tavily → You.com. Firecrawl remains the robust default scraper, Linkup stays the cheap/citation-friendly fallback, and Exa is tried before Tavily for research-style pages.

### 🧪 Tests
- Added regression coverage for the direct extraction provider priority and Exa-before-Tavily fallback behavior.

## [v1.9.1] — 2026-05-09

### 🐛 Fixed
- Accept both `kilo-perplexity` and `kilo_perplexity` as routing aliases for the Perplexity/Kilo bridge in setup and runtime config loading.
- Prevent same-second config quarantine/backup filename collisions from overwriting earlier broken-config artifacts.

### 🧪 Tests
- Added regression coverage for underscore Kilo/Perplexity aliases and repeated same-second runtime config quarantines.
- Verified the full onboarding/config surface with isolated CLI smoke tests and runtime semantic checks.

### 🙏 Contributors
- @robbyczgw-cla

## [v1.9.0] — 2026-05-09

### ✨ Added
- Added provider-behavior onboarding commands under `setup.py config` so users can choose fixed-provider mode, re-enable auto-routing, set routing priority, set fallback provider, disable/enable providers, tune confidence threshold, and reset config with backup.
- Added JSON status output that reports configured provider capabilities plus routing preferences without printing secrets.
- Added `--config-path` and `WEB_SEARCH_PLUS_CONFIG` support for isolated tests and non-default behavior config locations.
- Added setup-time routing flags (`--routing`, `--default-provider`, `--provider-priority`, `--disable-providers`, `--fallback-provider`, `--confidence-threshold`) so first-run onboarding can configure keys and preferences together.

### 🔧 Improved
- `--provider auto` now respects persisted fixed-provider mode when auto-routing is disabled.
- Corrupt behavior config files are moved aside safely and replaced with defaults instead of crashing onboarding.
- Routing config writes are atomic; reset creates timestamped backups.

### 🧪 Tests
- Expanded onboarding coverage to 40 tests, including config commands, dry-runs, corrupt config recovery in both setup and runtime paths, no-secret leak checks, fixed-provider routing behavior, and Kilo/Perplexity alias normalization.

## [v1.8.1] — 2026-05-09

### 🔧 Changed
- Reframed `web_answer_plus` as an **optional beta answer-synthesis layer**, not a default replacement for `web_search_plus`.
- Tightened the registered tool description so agents prefer `web_search_plus` for current events, sports lineups, schedules, scores, standings, prices, weather, and raw source discovery.
- Changed the default `web_answer_plus` freshness behavior from `auto` to `none`. Set `freshness="auto"`, `day`, `week`, `month`, or `year` explicitly when recency should shape source selection.

### 📚 Docs
- Added clear “use `web_search_plus` first” guidance for fast/current/source-discovery queries.
- Added `web_answer_plus` beta guidance, pros/cons, and a dogfooded failure case around Austrian football lineup/current-query drift.
- Updated README examples to show answer synthesis as opt-in and freshness as explicit.

### 🧪 Tests
- Added regression coverage proving default `web_answer_plus` calls do **not** apply a freshness filter.
- Test suite: 82/82 unit tests passing locally.

## [v1.8.0] — 2026-05-09

### ✨ Added
- **`web_answer_plus`** — a new answer-first Hermes tool. It searches the web, selects useful sources, extracts the best pages when possible, and returns a concise answer with citations, warnings, freshness, confidence, and bounded-cost metadata.
- **Standalone provider setup** — `setup.py` now gives users a secret-safe way to inspect and configure provider keys without waiting for Hermes core plugin-CLI support.
- **Provider setup presets** — default setup walks through every supported provider; optional presets keep quick starts short (`starter`, `lean`, `search`, `extract`, `all`).
- **One-shot onboarding hint** — users with no configured provider keys get a single helpful setup hint instead of a dead tool surface.
- **README hero and release docs** — refreshed public documentation around the three main jobs: search, answer, and extract.

### 🔧 Improved
- Provider keys are now explained by capability, not as one fake “required key” list:
  - search-capable keys unlock `web_search_plus` and snippet-backed `web_answer_plus`;
  - extraction-capable keys unlock `web_extract_plus` and fuller cited answers.
- `web_answer_plus` keeps defaults cheap and predictable: quick mode uses 3 sources and up to 2 extracts; deep mode broadens search but still caps extraction at 5 URLs.
- Linkup is preferred for answer extraction, but it is not a hard dependency. If another extraction provider is configured, the normal extraction fallback path can still be used.
- If no extraction provider exists, `web_answer_plus` returns snippet-backed answers with an explicit warning instead of pretending it has full source text.
- Setup now respects `--env-path` consistently for both the dashboard and writes, preserving existing `.env` entries and never printing entered secret values.

### 🧪 Tests
- Added regression coverage for answer defaults, freshness detection, citation normalization, locale hints, output shapes, quick/deep mode selection, fallback extractor cost metadata, extraction status, cost guards, provider catalog, full-provider default setup, optional presets, target-env dashboard behavior, dry-run setup behavior, empty-key tool gating, and onboarding hints.
- Test suite: 81/81 unit tests passing locally.

## [v1.7.1] — 2026-05-06

### 🐛 Fixed
- Brave Search no longer fails on gzip-compressed API responses returned by `urllib.request.urlopen()`.
- Shared HTTP response parsing now handles `gzip`/`x-gzip`, gzip magic bytes, and `deflate` bodies for both GET and POST provider requests, including HTTP error bodies.

### 🧪 Tests
- Added regression coverage for gzip/deflate response decoding and Brave GET parsing through the shared urllib client.

## [v1.7.0] — 2026-05-03

### ✨ Added
- **Quality reports** for `web_search_plus` — optional diagnostics covering routing decisions, provider behavior, result counts, and quality metadata.
- **Research mode** — opt-in `mode="research"` path for multi-provider discovery plus selected URL extraction.
- **Golden query evaluator** — repeatable evaluation script and tests for tracking provider/research behavior over representative queries.

### 🔧 Improved
- Research mode now has a best-effort `research_time_budget` defaulting to 55 seconds, exposed through the Hermes tool schema and CLI as `--research-time-budget`.
- Extraction failures no longer fail the entire research response; partial search results are preserved and errors are reported in routing metadata.
- Budget exhaustion now skips remaining provider/extraction work instead of hanging or spending API calls blindly.
- Plugin metadata now matches the shipped tool surface: search, extraction, quality reports, and research mode.

### 🧰 Maintenance
- Added `requirements.txt` with bounded runtime dependencies.
- Added GitHub Actions CI for Ruff, pytest, and Python compile checks.
- Synchronized README, manifest, module headers, and CLI docs for the v1.7.0 release.

### 🧪 Tests
- Added regression coverage for research-mode extraction failures and time-budget exhaustion.
- Test suite: 47/47 unit tests passing.

### 🙏 Contributors
- Robby / **@robbyczgw-cla**

## [v1.6.1] — 2026-04-29

### 🔧 Improved
- **Shared retry path for provider execution** — extraction now uses the same transient-error retry behavior as search, reducing duplicated logic and making retry handling more predictable across providers.
- **Cooldown-aware extraction fallback** — `web_extract_plus` now skips providers already in cooldown and records those skips in routing metadata for clearer diagnostics.
- **Provider health reset on successful fallback** — successful extraction fallbacks now clear health state for the provider that ultimately succeeds.

### 🐛 Fixed
- Extraction fallback now records provider failure cooldown metadata when a provider exhausts retries and fails.
- Transient extraction failures (for example HTTP 503 / temporary upstream outages) now retry before failing over to the next provider.

### 🧪 Tests
- Added extraction tests for transient retry behavior, cooldown skipping, and provider health reset after fallback success.
- Test suite remains green: 35/35 unit tests passing.

### 🙏 Contributors
- Thanks **@Wysie** for the implementation behind this release (`refactor extract plus resilience reuse`, PR #7).

## [v1.6.0] — 2026-04-25

### ✨ Added
- **web_extract_plus** — companion tool to web_search_plus for URL content extraction via Firecrawl, Linkup, Tavily, Exa, and You.com. Unified result shape, per-URL error handling, automatic provider fallback. Use cases: clean markdown from a page, structured content for downstream LLM processing, multi-provider redundancy.
- New CLI flags: --extract-urls, --format html|markdown, --extract-images, --include-raw-html, --render-js
- Image extraction support — Firecrawl, Linkup, and Tavily can return image metadata via include_images=True

### 🔧 Improved
- Auto-fallback now triggers when primary provider returns all-URL errors (previously stopped at first non-empty results array)
- Response includes requested_provider field for transparency when fallback kicks in
- web_extract_plus only registers when an extraction-capable provider is configured (Firecrawl/Linkup/Tavily/Exa/You) — no more dead tool with search-only keys

### 🐛 Fixed
- Firecrawl include_images was a silent no-op; now parses markdown image syntax + ogImage metadata
- Invalid URLs (no http/https scheme) returned through the entire fallback chain unnecessarily; now return clean validation error
- Empty --extract-urls crashed argparse; now returns clean JSON error

### 🧪 Tests
- 9 → 15 unit tests; full coverage of new behavior (fallback cascade, check_fn scoping, image parsing, error paths)

### 🙏 Contributors
Thanks @Wysieie for the implementation.

## [1.5.0] - 2026-04-24

### Added
- **Linkup provider** — source-grounded search with citations and fact-check signals. New regex dict `LINKUP_SOURCE_SIGNALS` (6 groups), bearer auth, parses both sourced-answer and standard search results.
- **Firecrawl provider** — web search with scrape-ready structured content. Scoring: `discovery_score + research_score * 0.35 + recency_score * 0.25`.
- Helper `load-env-file` supports plugin-local and legacy parent `.env` paths.

### Changed
- Provider priority order: tavily → linkup → querit → exa → firecrawl → perplexity → brave → serper → you → searxng.

### Credits
- Thanks @wysiecla for the contribution!

All notable changes to the Hermes web-search-plus plugin are documented here.

---

## [1.4.0] — 2026-04-23

### Added
- **Brave Search provider** — new independent search index with generous free tier (2000 queries/month). Huge thanks to **@Wysie** for the full implementation (#4). Reduces reliance on Serper/Tavily and adds a strong fallback when Google-backed providers rate-limit.
- `BRAVE_API_KEY` env support + `.env.template` entry + README provider matrix update (also @Wysie)
- `tests/test_tie_breaker.py` — unit coverage for the SHA-256 deterministic tie-breaker (`_choose_tie_winner`): single-winner passthrough, same-query stability, distribution fairness across 200 queries, fallback without priority list

### Fixed
- Hermes `main` branch compatibility: plugin now survives the updated toolset resolution in Hermes core (thanks again **@Wysie**, #4)

### Contributors
- **@Wysie** — Brave provider + Hermes main compat (PR #4). Second merged PR from Wysie after the virtualenv docs fix in 1.3.1. Top external contributor 🏆

---

## [1.3.1] — 2026-04-23

### Fixed
- Plugin `.env` file now loads on module import, ensuring API keys are available at tool registration time (thanks @josh-clarke, #1)
- `plugin.yaml` metadata: corrected `requires_env` schema and Hermes repo link

### Added
- MIT license file
- README: Quick Start section, routing transparency, adaptive fallback explanation
- Docs: Hermes virtualenv setup clarification to prevent dependency-install-in-wrong-env footgun (thanks @Wysie, #3)

---

## [1.3.0] — 2026-03-17

### Added
- `time_range` parameter: filter results by recency (`day`, `week`, `month`, `year`)
- `include_domains` parameter: whitelist specific domains (e.g. `["arxiv.org"]`)
- `exclude_domains` parameter: blacklist specific domains (e.g. `["reddit.com"]`)
- `you` added to provider enum (was missing from schema)
- Feature parity table in README

### Changed
- Timeout increased from 65s to **75s** (aligned with OpenClaw plugin)
- README: install guide, full parameter table, examples, architecture, feature parity table

### Notes
- Now fully feature-parity with [OpenClaw web-search-plus-plugin](https://github.com/robbyczgw-cla/web-search-plus-plugin) main branch

---

## [1.2.0] — 2026-03-17

### Added
- `depth` parameter for Exa deep research modes:
  - `deep`: multi-source synthesis (4-12s latency)
  - `deep-reasoning`: cross-document reasoning and analysis (12-50s latency)
- Timeout increased from 30s to 65s to support long-running deep-reasoning queries
- Full README with routing table, parameter docs, examples, architecture section
- CHANGELOG

### Fixed
- Handler now correctly unpacks input dict passed by Hermes registry
  (was causing "expected str, bytes or os.PathLike object, not dict" on all tool calls)
- `depth` parameter name aligned with OpenClaw plugin (was `exa_depth` in initial port)

### Notes
- Synced with [OpenClaw@908b145](https://github.com/robbyczgw-cla/web-search-plus-plugin/commit/908b14529230b1b300e44c6dd2cc8171833c1abb)

---

## [1.1.0] — 2026-03-17

### Fixed
- Plugin handler dict-unpacking bug: Hermes registry passes full input dict as first
  positional argument, not keyword args. Added `isinstance(args_or_query, dict)` check.

---

## [1.0.0] — 2026-03-17

### Added
- Initial Hermes plugin port of web-search-plus from OpenClaw TypeScript plugin
- Auto-routing across Serper, Tavily, Exa, Querit, Perplexity, SearXNG
- `provider` parameter to force a specific provider
- `count` parameter for result count (1-20)
- Hermes plugin registration via `register(ctx)` in `__init__.py`
