# Web Search Plus — Hermes Plugin

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-22d3ee.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-34d399.svg">
  <img alt="Hermes Plugin" src="https://img.shields.io/badge/Hermes-plugin-a78bfa.svg">
</p>

## Why use it

**Give your Hermes agent better web search and clean page reading.** Use `web_search_plus` to find sources and `web_extract_plus` to read a URL. Start with one provider. Add another if you want automatic fallback.

[Setup](#quick-start) · [Tool examples](#the-two-tools) · [Native Hermes backend](docs/NATIVE_BACKEND.md) · [MCP for other apps](https://github.com/robbyczgw-cla/web-search-plus-mcp)

Current release: **v6.0.1**. [Release notes](docs/RELEASE_NOTES_V601.md) · [Changelog](CHANGELOG.md)

## Quick Start

Install the plugin and check which provider keys your active Hermes profile can see.

```bash
hermes plugins install robbyczgw-cla/hermes-web-search-plus --enable
hermes web-search-plus setup
```

In Hermes Desktop, open **Settings → Plugins → Web Search Plus** and save a provider key. Brave supports search. Exa and Tavily support both search and page reading. For CLI setup, follow the command printed by `setup` and replace `<key>` with your key. Keep keys out of shared terminal history.

```bash
hermes web-search-plus status
```

Check that your provider is ready. Restart the CLI or send `/restart` to the gateway once after installation. Try asking Hermes to **use web_search_plus to find the Python asyncio documentation and return the official link**.

### Provider settings

- **Change a key.** The gateway picks it up on your next message. In the interactive CLI, run `/reload`. To switch a provider off immediately, set an empty value with `hermes config set BRAVE_API_KEY ""` and reload. After `hermes config unset`, an unrecognized key can stay active until Hermes restarts.
- **Choose a provider.** Run `hermes web-search-plus setup --preset all` for all 15 search and 9 extraction providers. Automatic routing tries Brave first for most searches, including security and shopping, and Exa first for documentation and academic queries. Serper can cover fallback.
- **Check routing.** Run `hermes web-search-plus status` to see which queries need a fallback. Keys belong in the active Hermes profile. Keep them out of source control.

Optional Jev stays off unless you pass `--jev`:

```bash
hermes config set TYPESAFE_API_KEY <key>
hermes web-search-plus setup --preset lean --jev
```

Provider privacy is not uniform. Before sending sensitive queries or URLs, review the maintained [Provider Privacy & Terms guide](https://websearchplus.xyz/providers.html#privacy-terms), which distinguishes standard self-serve terms from enterprise-only ZDR or no-training options.

### Self-hosted / no-paid-key profile

For a privacy- and budget-oriented setup with no commercial API key, use the self-hosted wizard preset:

```bash
hermes web-search-plus setup --preset self-hosted
hermes web-search-plus status
```

It selects the derived `self_hosted` profile: automatic search uses only your SearXNG instance and keyless Keenable, while automatic extraction runs through Keenable's public fetch tier (SearXNG does not extract; the public tier is rate-limited and has no SLA). Configure SearXNG with `searxng.base_url` (the older `instance_url` still works); an instance on localhost or your LAN also needs `hermes config set SEARXNG_ALLOW_PRIVATE 1`; the preset enables Keenable's existing public tier without writing a key. See the [Self-hosted profile guide](docs/USER_GUIDE.md#self-hosted-automatic-routing-profile) for prerequisites and explicit-provider behavior.

### Optional Octen source search via Monid

Set `MONID_API_KEY` from [Monid](https://app.monid.ai/access/api-keys) to use [Octen](https://octen.ai) as an explicit source-search provider:

```python
web_search_plus(query="recent vector database research", provider="octen", freshness="month")
```

`octen` is the provider ID; Monid supplies authentication and billing, so `provider="monid"` is not valid. `MONID_API_KEY` configures Octen for search only; it does not enable extraction.

The adapter executes Octen's `/search` endpoint through Monid's documented HTTP API for ranked links and highlights. It supports freshness and domain filters, explicitly disables full-content retrieval, and does not call Octen's answer or Broad Search APIs. Access and billing use Monid's prepaid wallet; see Monid for current pricing and terms. Octen stays outside automatic routing and fallback unless you deliberately enable `auto_allow`.

### Optional SerpApi source search

Set `SERPAPI_API_KEY` from your [SerpApi account](https://serpapi.com/manage-api-key) to get Google results explicitly:

```python
web_search_plus(query="recent vector database research", provider="serpapi")
```

It returns ranked links and snippets. Freshness, news, locale, and domain filters are not supported. SerpApi stays outside automatic routing and fallback unless you opt in with `auto_allow`.

### Optional TinyFish source search

Set `TINYFISH_API_KEY` from your own [TinyFish account](https://agent.tinyfish.ai/api-keys) to use its direct Search API explicitly. Web Search Plus does not provide, pool, proxy, or share TinyFish credentials.

```python
web_search_plus(query="recent agent framework releases", provider="tinyfish", freshness="week")
```

The adapter calls only TinyFish's fixed source-search endpoint and returns ranked links and snippets. It never sends the optional `purpose` or `fetch` parameters and does not call TinyFish Agent or Browser APIs. Domain filters and result hosts are accepted only as ASCII/Punycode hostnames; raw Unicode hostnames are rejected fail-closed. TinyFish remains outside automatic routing and fallback: its [standard Terms](https://www.tinyfish.ai/terms) permit Customer Data to be used for model training and fine-tuning, and its [Privacy Policy](https://www.tinyfish.ai/privacy-policy) does not provide a fixed deletion period. Treat the integration as high risk unless your contract supplies stronger terms; see the [provider/privacy matrix](https://websearchplus.xyz/providers.html#privacy-terms).

### Local DonSeTch provider

[DonSeTch](https://github.com/dondai44423/donsetch) is an independent AGPL-3.0-only local MCP program for source search, fetching, crawling, and PDF-oriented retrieval. Web Search Plus connects to a separately installed DonSeTch executable through stdio; it does not bundle or redistribute DonSeTch. DonSeTch is explicit-only by default, so installing it does not change automatic routing or fallback.

Set `DONSETCH_BIN` to the absolute executable path and see the [DonSeTch provider guide](docs/DONSETCH.md) for installation, migration, security boundaries, verification, and limitations.

Update later with:

```bash
hermes plugins update web-search-plus
```

Python 3.10+ is required for the core plugin. The optional DonSeTch bridge uses the separately installed executable and does not add DonSeTch or its AGPL-3.0-only dependencies to the plugin package.

---

## The two tools

### `web_search_plus`

Use it for current information, source discovery, or opt-in multi-provider research.

```python
web_search_plus(query="Hermes Agent latest release")
web_search_plus(query="Python asyncio TaskGroup official documentation", count=3, detail="links")
web_search_plus(query="compare recent open-source agent frameworks", mode="research", quality_report=True)
```

`detail="links"` keeps titles, URLs, available dates and the search header. It omits snippets and page excerpts. Omit `detail` for the usual output. Both views can use the same cached search. Research mode still performs its usual work even when excerpts are hidden.

### `web_extract_plus`

Use it when you already have URLs and want clean page content.

```python
web_extract_plus(urls=["https://example.com"])
web_extract_plus(urls=["https://docs.example.com"], provider="linkup", render_js=False)
```

Full parameters, freshness and locale behavior, provider selection, extraction controls, and cache management live in the [User Guide](docs/USER_GUIDE.md).

---

## Documentation

**Where to go next:**

- **Installing or configuring providers** → [User Guide](docs/USER_GUIDE.md) · [DonSeTch local provider](docs/DONSETCH.md)
- **Comparing provider privacy and terms** → [Provider Privacy & Terms](https://websearchplus.xyz/providers.html#privacy-terms)
- **Upgrading** → [Breaking changes in 5.1](CHANGELOG.md#breaking-changes) · [Breaking changes in 5.0](CHANGELOG.md#breaking-changes-1) · [DonSeTch migration from 4.0](docs/DONSETCH.md#migration-from-hound)
- **What changed** → [Changelog](CHANGELOG.md)
- **Troubleshooting** → [FAQ](docs/FAQ.md) · [Operator Console](docs/V3_OPERATOR_CONSOLE.md)
- **Contributing or building a provider** → [Contributing](CONTRIBUTING.md) · [Provider SDK](docs/PROVIDER_SDK.md) · [Architecture](docs/ARCHITECTURE.md)

The full reference, including the normative v3 contracts for implementers and reviewers:

### Start & upgrade

- [User Guide](docs/USER_GUIDE.md) — installation, first-run checks, tool usage, and troubleshooting
- [Changelog](CHANGELOG.md) — every release; older release notes are linked from there
- [DonSeTch local provider](docs/DONSETCH.md) — separate installation, stdio configuration, migration, and operating boundaries
- [Provider SDK](docs/PROVIDER_SDK.md) — add a provider with one `providers.d` module

### Configure & operate

- [Provider Reference](docs/PROVIDERS.md) — generated capabilities, environment variables, defaults, and signup links
- [Provider Privacy & Terms](https://websearchplus.xyz/providers.html#privacy-terms) — provider-specific training, retention, ZDR, and contract caveats
- [Routing Reference](docs/ROUTING.md) — generated: how the first provider is chosen per query type
- [Operator Console](docs/V3_OPERATOR_CONSOLE.md) — local read-only visibility and troubleshooting
- [Native Hermes backend](docs/NATIVE_BACKEND.md) — opt-in `wsp` backend for Hermes' own `web_search`/`web_extract`, and Hermes' keyless rescue
- [Provider Benchmarks](docs/V3_BENCHMARKS.md) — search and extraction comparison with privacy and quota guidance
- [FAQ](docs/FAQ.md) — provider selection, cache, cost, and common setup problems

### Deep reference

- [Architecture](docs/ARCHITECTURE.md) — plugin boundaries, routing, cache/state flow, and provider extensions
- [3.0 Wire Contract](docs/V3_WIRE_CONTRACT.md) — normative request and response surface
- [Source Evidence](docs/V3_SOURCE_EVIDENCE_CONTRACT.md), [Bounded Context](docs/V3_BOUNDED_CONTEXT_CONTRACT.md), and [Search Parity](docs/V3_SEARCH_PARITY_CONTRACT.md) — detailed v3 contract amendments

---

## Development

```bash
cd ~/.hermes/plugins/web-search-plus
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m compileall -q __init__.py search.py setup.py scripts tests
```

Generated provider and routing references are checked in CI. Start with [Contributing](CONTRIBUTING.md); development architecture and extension notes are in [Architecture](docs/ARCHITECTURE.md).

---

## License

MIT — see [LICENSE](LICENSE).

<details>
<summary>Release highlights and upgrade notes</summary>

### What's new in 6.0

- **6.0.1** restores DonSeTch 5.x extraction. If an extraction falls back after you choose a provider, the result names both providers. [Hotfix notes](docs/RELEASE_NOTES_V601.md)

- Request `detail="links"` to collect citations without snippets. Normal searches can reuse a concurrent cache fill. Documentation searches give more weight to the named project's reference pages. [Upgrade from 5.2.0](docs/RELEASE_NOTES_V600.md#upgrading-from-520)

### What's new in 5.2

- **5.2.0:** ready for Hermes v1.0.0: native `wsp` backend declares static capabilities for the Desktop/Webapp Tools UI, strict and 50% leaner tool schemas (`additionalProperties: false`), Secret-in-URL extraction guard, multi-profile onboarding hint isolation, unified `hermes web-search-plus doctor`, and a consistent fallback/`auto_routed` contract. See the [5.2.0 release notes](docs/RELEASE_NOTES_V520.md).

### What's new in 5.1

- **5.1.10:** ready for Hermes v0.23: settings with non-ASCII text survive any locale (thanks to @pompousman), `status` no longer recommends a tool-search setting Hermes does not have, and `config show` agrees with `hermes plugins config`. See the [5.1.10 release notes](docs/RELEASE_NOTES_V5110.md).
- **5.1.9:** settings mean what they say: `set-auto-allow` alone adds a provider to automatic search, `status` names placeholder keys and says when nothing runs automatically, and the self-hosted profile picks up a SearXNG URL set with `hermes config set`. See the [5.1.9 release notes](docs/RELEASE_NOTES_V519.md).
- **5.1.8:** status, setup, the tools and the engine agree on whether a provider can run, and say why not with the command that fixes it. Under Hermes, keyless setup no longer reports success for a setting Hermes ignores. See the [5.1.8 release notes](docs/RELEASE_NOTES_V518.md).
- **5.1.7:** failed page extractions say why (page not found, site refused, unreachable, provider does not support the site), a missing page no longer triggers paid fallbacks, and Firecrawl is no longer blocked after a site it does not support. See the [5.1.7 release notes](docs/RELEASE_NOTES_V517.md).
- **5.1.6:** better sources. Google `goto` redirect links (Serper passes them through for most results since Google's mid-2026 change) are dropped instead of shown, SerpBase returns working links, broken URLs are filtered out, and security and shopping searches start with Brave. See the [5.1.6 release notes](docs/RELEASE_NOTES_V516.md).
- **5.1.5:** the DonSeTch provider works on Windows (thanks to @pompousman) and is tested with DonSeTch 4.10.2. See the [5.1.5 release notes](docs/RELEASE_NOTES_V515.md).
- **5.1.4:** the DonSeTch provider works with DonSeTch 4.7.1 and newer again (tested 4.10.1). Thanks to @friday-cp for the report. See the [5.1.4 release notes](docs/RELEASE_NOTES_V514.md).
- **5.1.3:** upgrading from 5.0 no longer loses your key silently (`status` and the tools say where the old `.env` is and what to run), and `status` explains how to make Hermes' own `web_search` use your keys (`hermes config set web.search_backend wsp`). See the [5.1.3 release notes](docs/RELEASE_NOTES_V513.md).
- **5.1.2:** batch extraction keeps the pages it already fetched when a provider hits a rate limit mid-batch, every requested URL gets an answer, multi-line snippets can no longer pass for the next result, and the search header ends with machine-readable `results=`, `elapsed_ms=` and `fallback_from=` bits. See the [5.1.2 release notes](docs/RELEASE_NOTES_V512.md).
- **5.1.1:** refused URLs stay out of Hermes' keyless rescue, provider keys stay in the active profile, and extraction returns one result per requested URL. See the [5.1.1 release notes](docs/RELEASE_NOTES_V511.md).
- **Keys come through Hermes.** Web Search Plus reads provider keys from your active Hermes profile and no longer reads `.env` files itself. Store keys with `hermes config set BRAVE_API_KEY <key>` or in Hermes Desktop (Settings > Plugins > Web Search Plus). Keys kept only in the plugin folder's `.env` or `~/.hermes/plugins/.env` must move: see [Breaking changes in 5.1](CHANGELOG.md#breaking-changes). `hermes web-search-plus status` now points at such a leftover `.env`. To let Hermes' own `web_search` use your keys, run `hermes config set web.search_backend wsp` (see [Native Hermes backend](docs/NATIVE_BACKEND.md)).
- **Setup runs inside Hermes.** `hermes web-search-plus status` and `hermes web-search-plus setup` show which keys the active profile sees and print the `hermes config set` command for each missing one.
- **Research mode says why a provider was skipped**, for example "Out of credits", instead of "did not return a payload".

### What's new in 5.0

- **Faster.** Measured on 294 live queries, the median search takes 565 ms instead of 930 ms, and the slowest one 2.1 s instead of 22 s. When a provider fails or answers empty, the next one starts at once; when it hangs, the next one starts after its usual (p75) latency, at least 2.5 s and at most 10 s.
- **Better results.** Two blind judges compared 4.3.5 and 5.0 answer by answer and preferred 5.0 in about two thirds of the queries, in all eight query types.
- **Shorter answers.** Results are about 35 % shorter for the agent; the source a query asks for is found as often as before.
- **Searches in the query's language.** A clearly German or French query is searched in German or French, unless you set a language yourself.
- **Simpler setup.** Setup starts with the four providers automatic routing uses most: Brave, Serper, Exa and Linkup. Without a key, it asks (in a terminal, default no) whether to start on Keenable's free public tier so search works right away.

5.0 changes how automatic routing chooses providers: with a Brave key, most searches now go to Brave. Code that imports engine modules directly has to change its imports. Prefer your own order? `hermes web-search-plus config set-order exa,serper,brave` uses it for every query. Details: [Breaking changes in 5.0](CHANGELOG.md#breaking-changes-1).

</details>

## Related

Ported from [web-search-plus-plugin](https://github.com/robbyczgw-cla/web-search-plus-plugin) for the [Hermes Agent](https://github.com/NousResearch/hermes-agent) plugin API.

- [HUI+ · Hermes UI+](https://hermesui.xyz) — phone, web and desktop app for your own Hermes: approve commands from your phone and act on answers (checklists, choices, forms) instead of reading them
- [web-search-plus-plugin](https://github.com/robbyczgw-cla/web-search-plus-plugin) — TypeScript/OpenClaw version
- [Hermes Agent](https://github.com/NousResearch/hermes-agent) — the agent runtime this plugin extends
- [DonSeTch](https://github.com/dondai44423/donsetch) — independent AGPL-3.0-only local web-research MCP program; WSP integrates through a separate stdio process
