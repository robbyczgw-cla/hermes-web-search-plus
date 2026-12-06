# Provider reference

<!-- Generated file. Do not edit by hand. -->

This reference is generated from `wsp_core/provider_registry.py`, discovered `providers.d` modules,
and the plugin provider catalog; regenerate it with `python scripts/gen_provider_docs.py` after changing provider metadata.

## Provider matrix

| Provider | Search | Extract | Env var | Keyless | Auto routing | Free tier | Signup |
|---|---:|---:|---|---|---|---|---|
| Serper | ✅ | ✅ | `SERPER_API_KEY` | — | yes (priority 2) | 2,500 one-time credits | https://serper.dev/api-key |
| SerpBase | ✅ | — | `SERPBASE_API_KEY` | — | explicit-only (`auto_allow=false`) | 100 free searches, paid packs available | https://www.serpbase.dev |
| Brave Search | ✅ | — | `BRAVE_API_KEY` | — | yes (priority 1) | $5 free monthly credits | https://api.search.brave.com/app/keys |
| Tavily | ✅ | ✅ | `TAVILY_API_KEY` | — | yes (priority 4) | 1,000 free searches/month | https://tavily.com |
| Querit | ✅ | — | `QUERIT_API_KEY` | — | explicit-only (`auto_allow=false`) | 1,000 free searches/month | https://www.querit.ai |
| Linkup | ✅ | ✅ | `LINKUP_API_KEY` | — | yes (priority 7) | €5 free monthly credits (~5,000 standard extracts) | https://www.linkup.so |
| Exa | ✅ | ✅ | `EXA_API_KEY` | — | yes (priority 3) | 1,000 free searches/month | https://dashboard.exa.ai/api-keys |
| Firecrawl | ✅ | ✅ | `FIRECRAWL_API_KEY` | — | yes (priority 6) | 500 one-time credits | https://www.firecrawl.dev/app/api-keys |
| Parallel | ✅ | ✅ | `PARALLEL_API_KEY` | — | yes (priority 8) | API key required | https://platform.parallel.ai |
| You.com | ✅ | ✅ | `YOU_API_KEY` | — | yes (priority 5) | Limited/API key required | https://api.you.com |
| SearXNG | ✅ | — | `SEARXNG_INSTANCE_URL` | — | yes (priority 11) | Free if self-hosted | https://docs.searxng.org/admin/installation.html |
| Keenable | ✅ | ✅ | `KEENABLE_API_KEY` | yes (`KEENABLE_ALLOW_PUBLIC` opt-in) | yes (priority 12) | Keyless public tier; optional key for higher limits | https://keenable.ai |
| Autom | ✅ | — | `AUTOM_API_KEY` | — | explicit-only (`auto_allow=false`) | 1,000 free requests, no credit card; 1 credit per search | https://app.autom.dev |
| DonSeTch (local MCP) | ✅ | ✅ | `DONSETCH_BIN` | — | explicit-only (`auto_allow=false`) | Free local binary; no API key | https://github.com/dondai44423/donsetch |
| Octen via Monid | ✅ | — | `MONID_API_KEY` | — | explicit-only (`auto_allow=false`) | No free-tier claim; Monid API key and wallet balance required | https://app.monid.ai/access/api-keys |
| TinyFish Search | ✅ | — | `TINYFISH_API_KEY` | — | explicit-only (`auto_allow=false`) | Search does not consume credits; API access required (30 rpm Free/PAYG) | https://agent.tinyfish.ai/api-keys |

`priority N` is the provider's position in the default routing priority list.
Providers marked explicit-only stay out of `provider="auto"` routing and fallback
until opted in with `setup.py config set-auto-allow <provider> on`.

## Automatic search routing

| Intent | First eligible provider |
|---|---|
| academic | `exa` |
| community | `brave` |
| docs | `exa` |
| general | `brave` |
| local | `brave` |
| news | `brave` |
| security | `brave` |
| shopping | `brave` |

Serper remains in the fallback candidates. Security and shopping now start with Brave:
live probes on 2026-10-30 found roughly three usable Serper sources after Google
`/goto` removal, and shopping links leading to Google Shopping instead of merchants.
Custom provider orders take precedence; see [Routing](ROUTING.md).

## Provider notes

### Serper

*Recommended starter provider.*

Google-like SERP results for facts, shopping, local and news queries, plus webpage scraping.

Google `/goto` source redirects (usually every Serper result from position 4 on) are dropped before deduplication and caching, without contacting Google, so a Serper search typically keeps about three sources. Classic `/url?q=` and `/url?url=` links are decoded locally.

Set `serper.resolve_redirects=true` in `config.json` to try one GET per wrapped link from your machine to Google (up to five concurrent requests, two seconds per link, bounded by the request deadline; Google sees your IP address and the token). In tests only the first wrapped link per search resolved, so this usually adds about one source and roughly 0.75 s. The setting applies to wrappers from any provider. Cache hits reuse cleaned URLs. Result metadata reports `redirects_wrapped`, `redirects_resolved`, and `redirects_dropped`; Hermes appends `redirects_dropped=N` only when N is positive. Native v3 JSON carries the counts in `wsp.search.redirects` warning details.

### SerpBase

Cheap Google-like SERP fallback; WSP exposes search only, explicit/fallback-only by default.

`serpbase.device` defaults to `mobile` to avoid links reconstructed from truncated desktop breadcrumbs; only `mobile` and `desktop` are accepted. Canonical `url` takes precedence over organic `link` when supplied. `source_url` is provenance only. Requests use WSP's User-Agent because the default urllib agent is blocked by SerpBase's Cloudflare layer.

### Brave Search

*Recommended starter provider.*

Independent general web index; first provider for most automatic searches.

### Tavily

Research/tutorial provider in the default fallback chain.

### Querit

Multilingual and real-time search candidate.

### Linkup

*Recommended starter provider.*

Best starter for cheap clean extraction and citation-grounded retrieval.

### Exa

*Recommended starter provider.*

Semantic discovery, alternatives, docs, academic and long-form discovery.

### Firecrawl

Robust scraping/extraction fallback, especially for JS-heavy pages.

### Parallel

LLM-ready web search and fast URL extraction with long source excerpts.

### You.com

Fast provider for current, multilingual, and LLM-ready search.

### SearXNG

Self-hosted/privacy-preserving metasearch instance URL.

### Keenable

Independent web index for search and extraction; works keyless, optional key raises rate limits.

### Autom

Explicit-only Autom SERP API: live organic results from Google (default), Bing, Brave, DuckDuckGo or Yahoo (autom.engine), and Google News for news searches. Freshness applies to Google web search only.

### DonSeTch (local MCP)

Local DonSeTch (4.7.0 and newer) stdio MCP provider for metasearch, direct extraction, PDF/OCR-aware fetching, and optional browser escalation.

### Octen via Monid

Explicit-only Octen source-result web search through Monid, with native recency and domain filtering.

`MONID_API_KEY` configures `octen` for search only. Monid is the access and billing service, not a provider ID: `provider_configured("monid")` is false by design. Use `provider="octen"` with a Monid key and wallet balance; no extra setting is needed for explicit search. Automatic routing requires opting in with `auto_allow`.

### TinyFish Search

Direct source-only TinyFish web/news search using your own account/API key. WSP does not provide, pool, proxy, or share TinyFish credentials. Domain filters and result hosts are accepted only as ASCII/Punycode hostnames. Privacy warning: TinyFish's standard Terms permit Customer Data to be used for model training and fine-tuning; review https://www.tinyfish.ai/terms and https://www.tinyfish.ai/privacy-policy before use. Explicit-only by default.
