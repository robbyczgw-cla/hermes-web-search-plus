# Web Search Plus for Hermes 6.0.1

This patch restores page extraction with DonSeTch 5.x and preserves support for 4.x. In 6.0.0, a successful search could hide a failed fetch. DonSeTch rejected obsolete arguments and another provider could supply the page.

- The adapter now reads the running server's `web_fetch` schema once per batch. It sends `media` and `tier` only when supported and translates browser settings to `tier2` where available.
- If you choose DonSeTch explicitly, a missing fetch schema or `fetch.invalid` stops the affected URL and reports the error. Automatic routing can still use fallback. Other failures such as timeouts can still cause a provider switch.
- Explicit DonSeTch requests skip old cache entries that could contain a fallback provider's page. Existing keys and settings still work.

We verified page extraction from `https://example.com` on Linux x64 with DonSeTch 4.10.5, 5.7.13, 5.7.14 and 5.7.15. These checks cover standard page retrieval. Browser rendering depends on your local installation.

[Issue #184](https://github.com/robbyczgw-cla/hermes-web-search-plus/issues/184)

## Upgrade

Once your installation channel provides 6.0.1, run `hermes plugins update web-search-plus` and check `hermes web-search-plus status`. The catalog pin can lag behind the GitHub release. The declared tools, hooks and environment requirements are unchanged.

To verify a configured DonSeTch installation, call `web_extract_plus(urls=["https://example.com"], provider="donsetch")`. Check for `[Provider: donsetch]` and the page text. When another provider supplies a fallback after an explicit selection, Hermes now names both providers.
